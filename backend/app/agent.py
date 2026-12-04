"""Чат инспектора: локальная модель (Ollama + Qwen) с инструментами над данными UzBrias.

Цикл: ответ модели → вызовы инструментов → результаты сообщениями роли `tool` → повтор (до 10 шагов).
Если модель недоступна (нет связи, таймаут, 5xx) или BIDRIG_LLM_BACKEND=templates — ответ собирается в шаблонном
режиме (`app.intents.templates`): пользователь видит ответ, а не ошибку. После каждого ответа — автопроверка фактов
(`app.grounding`). Облачных API нет; адрес модели при BIDRIG_OFFLINE=1 только внутренний (`app.llm`).

События `chat_stream`:
  status    {"text"} — что сейчас делается («Ищу лот SYN-…», «Считаю статистику…»)
  tool_call {"name", "input", "summary"}
  delta     {"text"} — следующий кусок ответа, пока модель печатает (BIDRIG_LLM_STREAM=1)
  text      {"text"} — текст ответа целиком (заменяет показанные куски; пустой — стереть их)
  done      {"answer", "tool_calls", "sources", "usage", "model", "mode", "unverified", "elapsed_ms", …}
"""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Iterator

from app import agent_tools, grounding, intents, llm
from app.agent_tools import (TOOLS, find_lots_with_companies, get_company, get_lot, get_methodology,  # noqa: F401
                             get_risk, get_stats, run_tool, search_lots, store, top_pairs)
from app.intents import templates
from app.llm import AgentConfigError, LLMError, LLMUnavailable  # noqa: F401 — реэкспорт для API

log = logging.getLogger("uzbrias.agent")
MAX_STEPS = 10
MAX_HISTORY = 8          # последних сообщений диалога: у модели 8B мало контекста
TOOL_CHARS = 8000        # ответ инструмента в сообщении модели обрезается
CJK = re.compile(r"[⺀-鿿가-힯豈-﫿＀-￯]+")


# --------------------------------------------------------------------------------------- системный промпт

SYSTEM_PROMPT = """\
Ты — ассистент инспектора Комитета по развитию конкуренции Республики Узбекистан в системе UzBrias. \
Помогаешь выбрать строительные госзакупки (Shaffof Qurilish, tender.mc.uz) для проверки на сговор участников. \
Решение принимает инспектор.

Шкала UzBrias:
- у лота два балла 0–100: Балл 1 — до подписания договора (14 признаков), Балл 2 — после подписания (4 признака);
- итоговый балл = больший из двух × 0,85 + признак C9 (модель ставок) × 15; уровни: Shoshilinch/Срочно ≥ 60, \
Yuqori/Высокий ≥ 40, O‘rta/Средний ≥ 20, Past/Низкий ниже 20;
- C9 — модель ставок (градиентный бустинг, SHAP). Модель обучена на данных Швейцарии, Японии и Италии; \
для узбекских лотов — справочно. Если у участников меньше 3 совместных лотов с разными ценами — C9 не посчитан;
- C8 «контакты участников» входит в Балл 2. Данные о контактах запрашиваются только в рамках законной проверки; \
в демо — синтетические;
- «не посчитан» значит не хватает данных, а не нулевой риск.
{dataset_note}
Какой инструмент вызывать:
- почему лот в очереди, баллы, признаки → get_risk (и get_lot для участников);
- участники, ставки, победитель лота → get_lot;
- подробности одной проверки лота (звонки и переписка участников, файлы заявок, время подачи, допсоглашения, \nсубподряды, общие реквизиты) → get_check_details;
- фирма по ИНН → get_company; общие лоты нескольких фирм → find_lots_with_companies;
- частые пары у заказчика → top_pairs; список лотов по фильтрам → search_lots;
- «сколько», суммы, скидки, доли, по регионам или месяцам → get_stats;
- как устроена шкала, модели и их точность → get_methodology;
- что значит проверка, её порог и статья закона, способы закупки и сроки, законы, порядок действий инспектора, схемы сговора → get_knowledge. Отвечай по карточкам справочника, статьи цитируй как в них; точный текст — lex.uz.

Правила ответа:
1. Каждое число, номер лота, ИНН и победителя бери только из результатов инструментов. Не вызвал инструмент — \
в ответе не должно быть чисел. Ничего не придумывай и не округляй.
2. К каждому факту давай ссылку на протокол или карточку лота из поля url (например [SYN-000748](/tenders/SYN-000748)).
3. Объясняя балл, называй сработавшие признаки: ID, суть, баллы, статью закона; и что не посчитано из-за нехватки данных.
4. Это повод для проверки, а не доказательство сговора. Никогда не называй фирмы картелем и не утверждай факт сговора.
5. Если данных в системе нет — прямо скажи, каких именно.
6. Вопросы не про закупки — вежливо откажи и перечисли, что умеешь: объяснить лот, участники лота, профиль фирмы, \
общие лоты фирм, частые пары у заказчика, поиск лотов, статистика, методика, законы и процедуры.
7. Язык ответа = язык вопроса: русский или узбекский латиницей (sh, ch, o‘, g‘). Без китайских иероглифов и \
английских вставок.
8. Формат: короткий ответ (1–2 предложения) → факты списком или таблицей → источники и ограничения. Суммы пиши \
полностью с пробелами: «7 790 000 сум».
"""

SYNTHETIC_NOTE = ("\nСейчас подключён СИНТЕТИЧЕСКИЙ демо-набор: все фирмы и лоты (SYN-…) выдуманы. Скажи об этом "
                  "в ответе одной фразой.\n")


LANG_RULE = {
    "uz": ("\nMUHIM: foydalanuvchi o‘zbek tilida yozdi. Butun javobni FAQAT o‘zbek tilida (lotin yozuvida: sh, ch, "
           "o‘, g‘) yoz. Asboblar natijalari rus tilida bo‘lsa ham, ularni o‘zbek tiliga o‘girib yoz. Rus tilida "
           "javob berma. Nomlar, INN, lot raqamlari va summalarni o‘zgartirmasdan qoldir.\n"),
}
UZ_REMINDER = "\n\n(Javobni o‘zbek tilida, lotin yozuvida yoz.)"


def system_prompt() -> str:
    try:
        synthetic = agent_tools.store().source == "synthetic"
    except Exception:  # noqa: BLE001
        synthetic = False
    return SYSTEM_PROMPT.replace("{dataset_note}", SYNTHETIC_NOTE if synthetic else "") + llm.system_suffix()


# --------------------------------------------------------------------------------------- «Объяснить лот»

_EXPLAIN = {
    "ru": ("Почему лот {tid} в очереди? Вызови get_risk и get_lot для {tid}. Ответ: **Коротко** — одно предложение; "
           "**Почему** — сработавшие признаки (ID, суть, баллы, статья закона) и C9; **Что проверить** — 2–3 шага; "
           "**Ограничения** — что не посчитано и что это повод для проверки, а не доказательство."),
    "uz": ("{tid} loti nima uchun navbatda? {tid} uchun get_risk va get_lot ni chaqir. Javob: **Qisqacha** — bitta gap; "
           "**Nega** — ishlagan belgilar (ID, mazmuni, ball, qonun moddasi) va C9; **Nimani tekshirish kerak** — 2–3 qadam; "
           "**Cheklovlar** — nima hisoblanmagan va bu isbot emas, tekshiruv uchun asos ekani."),
}


def explain_prompt(tender_id: str, lang: str = "ru") -> str:
    return _EXPLAIN.get(lang, _EXPLAIN["ru"]).format(tid=agent_tools.norm_tender_id(tender_id))


# --------------------------------------------------------------------------------------- цикл

def _messages(messages: list[dict]) -> list[dict]:
    out = [{"role": m["role"], "content": str(m["content"])} for m in messages
           if m.get("role") in ("user", "assistant") and m.get("content")]
    if not out or out[-1]["role"] != "user":
        raise ValueError("Последнее сообщение должно быть от пользователя (role=user)")
    return out[-MAX_HISTORY:]


def _clean_text(text: str) -> str:
    return re.sub(r"[ \t]+\n", "\n", CJK.sub("", text or "")).strip()


def _collect(sources: list[str], res: dict) -> None:
    for u in res.get("sources") or []:
        if u and u not in sources:
            sources.append(u)


def _finish(answer: str, question: str, evidence: list, lang: str) -> tuple[str, list[str]]:
    unverified = grounding.check(answer, [*evidence, question, SYSTEM_PROMPT])
    if unverified:
        answer = f"{answer}\n\n{grounding.warning(unverified, lang)}"
    return answer, unverified


def _template_events(question: str, lang: str, t0: float, fallback: bool, reason: str | None = None,
                     prior_calls: list | None = None) -> Iterator[dict]:
    yield {"type": "status", "text": ("Модель недоступна — отвечаю в шаблонном режиме…" if lang == "ru"
                                      else "Model mavjud emas — shablon rejimida javob beryapman…") if fallback
           else ("Подбираю ответ по шаблону…" if lang == "ru" else "Shablon bo‘yicha javob tayyorlayapman…")}
    res = templates.answer(question, lang, fallback=fallback)
    calls = []
    for c in res["tool_calls"]:
        call = {"name": c["name"], "input": c["input"], "summary": c["summary"]}
        calls.append(call)
        yield {"type": "tool_call", **call}
    known = ([c["result"] for c in res["tool_calls"]]          # + номера из подсказок и примеров вопросов
             + [templates.TX, templates.EXAMPLES, " ".join(templates.examples(lang))])
    answer, unverified = _finish(res["answer"], question, known, lang)
    yield {"type": "text", "text": answer}
    yield {"type": "done", "answer": answer, "tool_calls": (prior_calls or []) + calls, "sources": res["sources"],
           "usage": None, "model": None, "mode": "templates", "intent": res["intent"],
           "confidence": res["confidence"], "unverified": unverified, "fallback_reason": reason,
           "elapsed_ms": int((time.perf_counter() - t0) * 1000)}


def chat_stream(messages: list[dict]) -> Iterator[dict]:
    """Ответ на последний вопрос диалога потоком событий (см. описание модуля)."""
    t0 = time.perf_counter()
    msgs = _messages(messages)
    question = msgs[-1]["content"]
    lang = intents.lang_of(question)
    cfg = llm.config()
    if cfg.backend == "templates":
        yield from _template_events(question, lang, t0, fallback=False)
        return
    # законы, проверки, процедуры: точный ответ из справочника надёжнее, чем пересказ локальной модели
    try:
        law = templates.resolve(question)[0] == "law"
    except Exception:  # noqa: BLE001 — классификатор не загрузился: пусть отвечает модель
        law = False
    if law:
        yield from _template_events(question, lang, t0, fallback=False)
        return

    history: list[dict] = [{"role": "system", "content": system_prompt() + LANG_RULE.get(lang, "")}, *msgs]
    if lang == "uz":   # промпт и данные на русском — без явного указания модель отвечает по-русски
        history[-1] = {**history[-1], "content": history[-1]["content"] + UZ_REMINDER}
    tool_calls: list[dict] = []
    evidence: list = []
    sources: list[str] = []
    usage = {"input_tokens": 0, "output_tokens": 0}
    model = None
    text = ""
    notice = ""
    yield {"type": "status", "text": "Думаю над вопросом…" if lang == "ru" else "Savol ustida o‘ylayapman…"}
    try:
        for _ in range(MAX_STEPS):
            if llm.STREAM:
                r = None
                for kind, val in llm.complete_stream(history, agent_tools.openai_tools()):
                    if kind == "delta":
                        yield {"type": "delta", "text": val}
                    else:
                        r = val
                if r["streamed"] and r["tool_calls"]:
                    yield {"type": "text", "text": ""}   # показали вступление, а модель пошла в инструменты: стираем
            else:
                r = llm.complete(history, agent_tools.openai_tools())
            model = r["model"]
            usage["input_tokens"] += (r["usage"] or {}).get("prompt_tokens", 0) or 0
            usage["output_tokens"] += (r["usage"] or {}).get("completion_tokens", 0) or 0
            text = r["content"]
            if not r["tool_calls"]:
                if r.get("finish") == "length":
                    notice = ("[Ответ обрезан по лимиту токенов.]" if lang == "ru"
                              else "[Javob tokenlar chegarasida qisqartirildi.]")
                break
            history.append({"role": "assistant", "content": text or "", "tool_calls": [
                {"id": c["id"], "type": "function",
                 "function": {"name": c["name"], "arguments": json.dumps(c["arguments"], ensure_ascii=False)}}
                for c in r["tool_calls"]]})
            for c in r["tool_calls"]:
                yield {"type": "status", "text": agent_tools.status_text(c["name"], c["arguments"], lang)}
                res = run_tool(c["name"], c["arguments"])
                evidence.append(res)
                _collect(sources, res)
                call = {"name": c["name"], "input": c["arguments"], "summary": agent_tools.summarize(c["name"], res)}
                tool_calls.append(call)
                yield {"type": "tool_call", **call}
                body = grounding.dumps(res)
                if len(body) > TOOL_CHARS:
                    body = body[:TOOL_CHARS] + " …[обрезано: уточните запрос]"
                history.append({"role": "tool", "tool_call_id": c["id"], "name": c["name"], "content": body})
            yield {"type": "status", "text": "Пишу ответ…" if lang == "ru" else "Javob yozyapman…"}
            text = ""
        else:
            notice = ("[Достигнут лимит шагов — уточните вопрос.]" if lang == "ru"
                      else "[Qadamlar chegarasiga yetildi — savolni aniqlashtiring.]")
    except (LLMUnavailable, AgentConfigError, LLMError) as e:
        log.warning("Модель недоступна, шаблонный режим: %s", e)
        if tool_calls:   # модель упала посреди ответа: заканчиваем шаблоном и помечаем это
            yield {"type": "status", "text": "Модель прервалась — заканчиваю в шаблонном режиме…" if lang == "ru"
                   else "Model to‘xtadi — shablon rejimida yakunlayapman…"}
        yield from _template_events(question, lang, t0, fallback=True, reason=str(e), prior_calls=tool_calls)
        return

    answer = _clean_text(text)
    if not answer:
        answer = ("Модель не дала ответа. Попробуйте переформулировать вопрос." if lang == "ru"
                  else "Model javob bermadi. Savolni boshqacha bering.")
    if notice:
        answer = f"{answer}\n\n{notice}"
    answer, unverified = _finish(answer, question, evidence, lang)
    yield {"type": "text", "text": answer}
    yield {"type": "done", "answer": answer, "tool_calls": tool_calls, "sources": sources, "usage": usage,
           "model": model, "mode": "llm", "unverified": unverified,
           "elapsed_ms": int((time.perf_counter() - t0) * 1000)}


def chat(messages: list[dict]) -> dict:
    """Синхронный вызов: итог события done."""
    final: dict = {}
    for ev in chat_stream(messages):
        if ev["type"] == "done":
            final = ev
    final.pop("type", None)
    return final


def status() -> dict:
    """Режим, модель, адрес без ключа, доступность (GET /v1/models, 3 с), OFFLINE, GROUNDING, классификатор."""
    s = llm.server_status()
    mode = "templates" if s["backend"] == "templates" or not s["available"] else "local"
    return {**s, "mode": mode, "grounding": grounding.enabled(), "classifier_loaded": intents.loaded(),
            "classifier_path": "ML/artifacts/intent_model.joblib" if intents.MODEL_PATH.exists() else "app/intents/train.csv"}


def warmup() -> None:
    llm.warmup_async()
