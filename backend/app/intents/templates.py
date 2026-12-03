"""Шаблонный режим чата: ответ без языковой модели.

Намерение — классификатор (`app.intents.classify`), параметры — регулярные выражения (`app.intents.extract`),
данные — те же инструменты, что у модели (`app.agent_tools`). Текст — по шаблону на языке вопроса со ссылками.
"""

from __future__ import annotations

import re
from typing import Any

from app import agent_tools as tools
from app import intents

EXAMPLES = {
    "ru": ["Почему лот {lot} в очереди?", "Кто участвовал в {lot} и кто выиграл?",
           "Где ещё участвовала фирма {inn}?", "Сколько лотов с 2 участниками по регионам за 2026 год?"],
    "uz": ["{lot} loti nima uchun navbatda?", "{lot} lotida kim qatnashgan va kim yutgan?",
           "{inn} firmasi yana qayerda qatnashgan?", "2026 yilda viloyatlar bo‘yicha 2 ishtirokchili lotlar soni"],
}
CAN = {
    "ru": ["объяснить, почему лот в очереди: баллы, сработавшие признаки и статьи закона",
           "показать участников лота, ставки и победителя", "собрать профиль фирмы по ИНН и её общие лоты с другими",
           "найти частые пары участников у заказчика", "подобрать лоты по региону, уровню и периоду",
           "посчитать сводки: число лотов, суммы, скидки, средний балл", "рассказать, как устроены шкала и модели",
           "объяснить проверки, их пороги и статьи закона, способы закупки и сроки подачи"],
    "uz": ["lot nega navbatda ekanini tushuntirish: ballar, işlagan belgilar va qonun moddalari",
           "lot ishtirokchilari, takliflar va g‘olibni ko‘rsatish",
           "STIR bo‘yicha firma ma’lumotlari va boshqa firmalar bilan umumiy lotlari",
           "buyurtmachida tez-tez birga qatnashgan juftlarni topish",
           "viloyat, daraja va davr bo‘yicha lotlarni tanlash",
           "hisob-kitoblar: lotlar soni, summalar, chegirmalar, o‘rtacha ball", "shkala va modellar qanday ishlashi",
           "tekshiruvlar, ularning chegaralari va qonun moddalari, xarid usullari va muddatlarni tushuntirish"],
}
TX = {
    "ru": {"template": "_Шаблонный режим: ответ собран по данным без языковой модели._",
           "fallback": "_Модель недоступна — ответ собран в шаблонном режиме._",
           "knowledge": "_Ответ из справочника UzBrias, без языковой модели._",
           "not_proof": "Это повод для проверки, а не доказательство сговора.",
           "sources": "Источники", "need_lot": "Укажите номер лота, например SYN-000748 или MC-293439.",
           "need_inn": "Укажите ИНН фирмы (9 цифр).", "need_two": "Укажите ИНН двух фирм (по 9 цифр).",
           "not_found": "В данных нет: {what}.", "sum": "сум", "cant": "Я помогаю инспектору с закупками. Я умею:",
           "examples": "Например:", "none": "нет данных"},
    "uz": {"template": "_Shablon rejimi: javob til modelisiz, ma’lumotlar asosida tuzilgan._",
           "fallback": "_Model mavjud emas — javob shablon rejimida tuzildi._",
           "knowledge": "_Javob UzBrias ma’lumotnomasidan, til modelisiz._",
           "not_proof": "Bu tekshiruv uchun asos, til biriktirish isboti emas.",
           "sources": "Manbalar", "need_lot": "Lot raqamini kiriting, masalan SYN-000748 yoki MC-293439.",
           "need_inn": "Firma STIR raqamini kiriting (9 ta raqam).", "need_two": "Ikki firmaning STIR raqamini kiriting.",
           "not_found": "Ma’lumotlarda yo‘q: {what}.", "sum": "so‘m",
           "cant": "Men inspektorga xaridlar bo‘yicha yordam beraman. Qila olaman:", "examples": "Masalan:",
           "none": "ma’lumot yo‘q"},
}


def money(x: Any, lang: str = "ru") -> str:
    if x is None:
        return TX[lang]["none"]
    return f"{int(round(float(x))):,}".replace(",", " ") + " " + TX[lang]["sum"]


def num(x: Any, lang: str = "ru") -> str:
    if x is None:
        return TX[lang]["none"]
    if isinstance(x, float) and not x.is_integer():
        return f"{x:.1f}".replace(".", ",")
    return f"{int(x):,}".replace(",", " ")


def _link(tid: str, url: str | None) -> str:
    return f"[{tid}]({url or f'/tenders/{tid}'})"


def examples(lang: str) -> list[str]:
    try:
        s = tools.store()
        lot = str(s.tenders["tender_id"].iloc[0])
        inn = str(s.bids["bidder_id"].value_counts().index[0])
    except Exception:  # noqa: BLE001
        lot, inn = "SYN-000748", "928195150"
    return [e.format(lot=lot, inn=inn) for e in EXAMPLES[lang]]


def capabilities(lang: str) -> str:
    t = TX[lang]
    return "\n".join([t["cant"], *[f"- {x}" for x in CAN[lang]], "", t["examples"],
                      *[f"- «{x}»" for x in examples(lang)]])


# --------------------------------------------------------------------------------------- ответы по намерениям

def _explain(p: dict, lang: str, calls: list) -> str:
    t = TX[lang]
    if not p["lots"]:
        return t["need_lot"]
    res = calls_run(calls, "get_risk", {"tender_id": p["lots"][0]})
    tender = res.get("tender") or {}
    if "message" in tender or "error" in res:
        return t["not_found"].format(what=tender.get("tender_id") or p["lots"][0])
    from app import api   # те же функции, что у кнопки «Объяснить лот»
    s = tools.store()
    tid = tender["tender_id"]
    row = s.tender(tid)
    ex = api.explain_lot(tid, s.checks.get(tid, []), row.get("score_during"), row.get("score_after"),
                         api._url(row), final=api._final(row), ml=api._ml(s, tid))
    return f"**{_link(tid, tender.get('url'))}**\n\n" + ex[lang]["text"]


def _participants(p: dict, lang: str, calls: list) -> str:
    t = TX[lang]
    if not p["lots"]:
        return t["need_lot"]
    res = calls_run(calls, "get_lot", {"tender_id": p["lots"][0]})
    if not res.get("found"):
        return t["not_found"].format(what=res.get("tender_id") or p["lots"][0])
    lot, bids, sc = res["lot"], res["bids"], res["score"]
    w = lot.get("winner") or {}
    ru = lang == "ru"
    head = (f"В лоте {_link(lot['tender_id'], lot.get('url'))} заявок: {len(bids)}. Победитель — "
            f"{w.get('name') or t['none']} (ИНН {w.get('inn') or t['none']}) с ценой {money(lot.get('winning_price_uzs'), lang)}."
            if ru else
            f"{_link(lot['tender_id'], lot.get('url'))} lotida takliflar: {len(bids)}. G‘olib — "
            f"{w.get('name') or t['none']} (STIR {w.get('inn') or t['none']}), narxi {money(lot.get('winning_price_uzs'), lang)}.")
    facts = [f"- {'Заказчик' if ru else 'Buyurtmachi'}: {lot.get('customer') or t['none']}",
             f"- {'Стартовая цена' if ru else 'Boshlang‘ich narx'}: {money(lot.get('start_price_uzs'), lang)}",
             f"- {'Итоговый балл' if ru else 'Yakuniy ball'}: {num(sc.get('final_score'), lang)}"
             f" ({(sc.get('level') or {}).get(lang, t['none'])})"]
    rows = ["", f"| {'Участник' if ru else 'Ishtirokchi'} | {'ИНН' if ru else 'STIR'} | {'Ставка' if ru else 'Taklif'} "
                f"| {'Скидка' if ru else 'Chegirma'} | |", "|---|---|---:|---:|---|"]
    for b in bids:
        mark = ("победитель" if ru else "g‘olib") if b.get("winner") else ""
        disc = f"{b['discount_pct']:.2f} %".replace(".", ",") if b.get("discount_pct") is not None else "—"
        rows.append(f"| {b.get('name') or '—'} | {b.get('inn')} | {money(b.get('bid_uzs'), lang)} | {disc} | {mark} |")
    return "\n".join([head, "", *facts, *rows])


def _company(p: dict, lang: str, calls: list) -> str:
    t, ru = TX[lang], lang == "ru"
    if not p["inns"]:
        return t["need_inn"]
    res = calls_run(calls, "get_company", {"stir_or_name": p["inns"][0]})
    if not res.get("found"):
        return t["not_found"].format(what=(f"фирма {p['inns'][0]}" if ru else f"{p['inns'][0]} firmasi"))
    pr = res["profile"]
    head = (f"Фирма {pr.get('name') or pr['inn']} (ИНН {pr['inn']}) подала заявок: {res['n_bids']}, побед: {res['n_wins']}."
            if ru else f"{pr.get('name') or pr['inn']} firmasi (STIR {pr['inn']}): takliflar {res['n_bids']}, "
                       f"g‘alabalar {res['n_wins']}.")
    lines = [head, ""]
    if res.get("frequent_co_bidders"):
        lines.append("**Чаще всего вместе с:**" if ru else "**Ko‘pincha birga qatnashgan:**")
        lines += [f"- {c.get('name') or c['inn']} ({c['inn']}) — {c['joint_lots']}" for c in res["frequent_co_bidders"][:5]]
    lines += ["", "**Последние лоты:**" if ru else "**Oxirgi lotlar:**"]
    for h in res["history"][-8:]:
        win = (" — победа" if ru else " — g‘alaba") if h.get("winner") else ""
        lines.append(f"- {_link(h['tender_id'], h.get('url'))}, {h.get('date') or ''}: {money(h.get('bid_uzs'), lang)}{win}")
    return "\n".join(lines)


def _pairs(p: dict, lang: str, calls: list) -> str:
    t, ru = TX[lang], lang == "ru"
    if len(p["inns"]) < 2:
        return t["need_two"]
    res = calls_run(calls, "find_lots_with_companies", {"stirs": p["inns"][:5]})
    if "error" in res:
        return t["not_found"].format(what=res["error"])
    names = ", ".join(f"{c.get('name') or c['inn']} ({c['inn']})" for c in res["companies"])
    wins = ", ".join(f"{k}: {v}" for k, v in res["wins_by_company"].items())
    head = (f"{names}: вместе в {res['n_lots_together_any_composition']} лотах, только эта группа — "
            f"{res['n_lots_only_this_group']}. Победы: {wins}; у других участников — {res['wins_by_others']}."
            if ru else f"{names}: birga {res['n_lots_together_any_composition']} ta lotda, faqat shu guruh — "
                       f"{res['n_lots_only_this_group']}. G‘alabalar: {wins}; boshqalarda — {res['wins_by_others']}.")
    lines = [head, ""]
    for r in res["lots"][:15]:
        lines.append(f"- {_link(r['tender_id'], r.get('url'))}, {r.get('date') or ''}: "
                     + ", ".join(f"{k} — {money(v, lang)}" for k, v in (r.get("bids_uzs") or {}).items())
                     + (f"; {'победитель' if ru else 'g‘olib'} {r['winner_inn']}" if r.get("winner_inn") else ""))
    if res.get("unknown_inn"):
        lines.append(t["not_found"].format(what=", ".join(res["unknown_inn"])))
    return "\n".join(lines)


def _top_pairs(p: dict, lang: str, calls: list) -> str:
    t, ru = TX[lang], lang == "ru"
    args = {"limit": 10, **({"customer": p["customer"]} if p.get("customer") else {})}
    res = calls_run(calls, "top_pairs", args)
    if not res.get("pairs"):
        return t["not_found"].format(what=res.get("message") or p.get("customer") or "")
    where = (f" у заказчика {p['customer']}" if ru else f" ({p['customer']} buyurtmachisida)") if p.get("customer") else ""
    lines = [(f"Самые частые пары участников{where} (лотов в выборке: {res['n_lots']}):" if ru
              else f"Eng ko‘p birga qatnashgan juftlar{where} (lotlar: {res['n_lots']}):"), "",
             f"| {'Фирма А' if ru else 'A firma'} | {'Фирма Б' if ru else 'B firma'} | {'Общих лотов' if ru else 'Umumiy lotlar'} "
             f"| {'Побед А / Б' if ru else 'G‘alaba A / B'} | {'Лоты' if ru else 'Lotlar'} |", "|---|---|---:|---:|---|"]
    for pr in res["pairs"]:
        a, b = pr["company_a"], pr["company_b"]
        lots = ", ".join(_link(x["tender_id"], x["url"]) for x in pr["lots"][:3])
        lines.append(f"| {a.get('name') or ''} ({a['inn']}) | {b.get('name') or ''} ({b['inn']}) | {pr['joint_lots']} "
                     f"| {pr['wins_a']} / {pr['wins_b']} | {lots} |")
    return "\n".join(lines)


def _search(p: dict, lang: str, calls: list) -> str:
    ru = lang == "ru"
    args = {k: v for k, v in {"region": p.get("region"), "risk_level": p.get("level"), "customer": p.get("customer"),
                               "date_from": p.get("date_from"), "date_to": p.get("date_to"), "limit": 10}.items() if v}
    res = calls_run(calls, "search_lots", args)
    lines = [(f"Найдено лотов: {res['total']}. Первые {len(res['lots'])}, самые высокие баллы первыми:" if ru
              else f"Topilgan lotlar: {res['total']}. Birinchi {len(res['lots'])} tasi, eng yuqori ball birinchi:"), ""]
    for r in res["lots"]:
        lines.append(f"- {_link(r['tender_id'], r.get('url'))} — {r.get('title') or ''}; {r.get('region') or ''}; "
                     f"{money(r.get('start_price_uzs'), lang)}; {'балл' if ru else 'ball'} {num(r.get('final_score'), lang)}")
    return "\n".join(lines)


STAT_WORDS = [  # (шаблон, metric)
    (r"сумм\w*\s+(цен\s+)?побед|g‘olib\w*\s+narx\w*\s+yig‘indi", "sum_win_price"),
    (r"сумм|yig‘indi|jami\s+summa", "sum_start_price"), (r"медиан|mediana", "median_discount"),
    (r"скидк|chegirma", "mean_discount"), (r"средн\w+\s+балл|o‘rtacha\s+ball", "mean_score"),
    (r"дол[яию]|ulush|foiz", "share"),
]
GROUP_WORDS = [(r"регион|област|viloyat", "region"), (r"месяц|oylar|oy\s+bo‘yicha", "month"),
               (r"категор|toifa", "category"), (r"заказчик|buyurtmachi", "customer"), (r"уровн|daraja", "risk_level")]


def _stats(p: dict, lang: str, calls: list, text: str) -> str:
    ru = lang == "ru"
    low = text.lower().replace("’", "‘").replace("'", "‘")
    metric = next((m for pat, m in STAT_WORDS if re.search(pat, low)), "count")
    group = next((g for pat, g in GROUP_WORDS if re.search(pat, low)), None)
    f: dict = {k: p[k] for k in ("region", "date_from", "date_to") if p.get(k)}
    if p.get("level"):
        f["risk_level"] = p["level"]
    if p.get("bidders"):
        f["min_bidders"] = f["max_bidders"] = p["bidders"]
    if group == "region":
        f.pop("region", None)
    res = calls_run(calls, "get_stats", {"metric": metric, "group_by": group, "filters": f})
    if "error" in res:
        return res["error"]
    money_metric = metric.startswith("sum")
    pct = metric in ("mean_discount", "median_discount", "share")

    def val(v):
        if v is None:
            return TX[lang]["none"]
        return money(v, lang) if money_metric else (f"{num(float(v), lang)} %" if pct else num(v, lang))
    lines = [res["description"] if ru else f"Hisob: {metric}; guruhlash: {group or '—'}; lotlar: {res['n_lots']}.", ""]
    if group:
        lines += [f"| {'Группа' if ru else 'Guruh'} | {'Значение' if ru else 'Qiymat'} | {'Лотов' if ru else 'Lotlar'} |",
                  "|---|---:|---:|"]
        lines += [f"| {r['group']} | {val(r['value'])} | {r['n_lots']} |" for r in res["rows"]]
    else:
        lines.append(f"**{val(res['rows'][0]['value'])}** ({'лотов' if ru else 'lotlar'}: {res['n_lots']})")
    return "\n".join(lines)


def _methodology(p: dict, lang: str, calls: list) -> str:
    ru = lang == "ru"
    res = calls_run(calls, "get_methodology", {})
    lines = [res["formula"] if ru else "Lot bali = ikki qoidaviy balldan kattasi × 0,85 + ML signali (C9) × 15.", ""]
    lines.append(("**Уровни:** " if ru else "**Darajalar:** ")
                 + ", ".join(f"{lv['level'] if ru else lv['uz']} ≥ {lv['min_score']}" for lv in res["levels"]))
    n1 = sum(1 for c in res["checks"] if c["stage"] == "1")
    lines.append((f"**Признаки:** {n1} до подписания договора (Балл 1) и {len(res['checks']) - n1} после (Балл 2), "
                  "каждая стадия — 100 баллов." if ru else
                  f"**Belgilar:** shartnoma imzolangunça {n1} ta (1-ball), keyin {len(res['checks']) - n1} ta (2-ball), "
                  "har bir bosqich — 100 ball."))
    for m in res["models"]:
        macro = m.get("metrics_macro", {}).get("gradient_boosting", {})
        def d2(v):
            return TX[lang]["none"] if v is None else f"{float(v):.2f}".replace(".", ",")
        lines += ["", f"**{m['name']} ({m['id']})** — {m['algorithm']}; {'признаков' if ru else 'belgilar'}: "
                      f"{m['features']}; {m['validation']}.",
                  (f"- {'Среднее по трём странам' if ru else 'Uch mamlakat bo‘yicha o‘rtacha'}: ROC-AUC "
                   f"{d2(macro.get('roc_auc'))}, PR-AUC {d2(macro.get('pr_auc'))}") if macro else "",
                  f"- {m['note']}"]
    lines.append("")
    lines.append("Подробнее — страница «Как работает UzBrias»: [/how](/how)" if ru
                 else "Batafsil — «UzBrias qanday işlaydi» sahifasi: [/how](/how)")
    return "\n".join(x for x in lines if x is not None)


def _law(p: dict, lang: str, calls: list, text: str) -> str:
    """Справочник: проверки, статьи, процедуры (app.knowledge через инструмент get_knowledge)."""
    ru = lang == "ru"
    res = calls_run(calls, "get_knowledge", {"query": text})
    lines: list[str] = []
    if not res.get("found"):
        lines.append("Точной карточки по вопросу нет. Вот общее:" if ru else "Savol bóyiça aniq karta yóq. Umumiy ma’lumot:")
    for c in res["cards"]:
        lines += ["", f"**{c['id'] + ' — ' if c['kind'] == 'check' else ''}{c['title'][lang]}**"]
        if c["kind"] == "check":
            stage = ("Балл 1, до подписания договора" if c["stage"] == "1" else "Балл 2, после подписания") if ru else \
                ("1-ball, şartnoma imzolangunça" if c["stage"] == "1" else "2-ball, imzodan keyin")
            lines += [f"- {'Когда срабатывает' if ru else 'Qaçon işlaydi'}: {c['threshold'][lang]}.",
                      f"- {'Почему это риск' if ru else 'Nega bu xavf'}: {c['why'][lang]}.",
                      f"- {'Что проверить' if ru else 'Nimani tekşiriş kerak'}: {c['verify'][lang]}.",
                      f"- {'Баллы' if ru else 'Ball'}: {c['points']} ({stage}); "
                      f"{'основание' if ru else 'asos'}: {c['law'].rstrip('.')}."]
        else:
            lines += [f"- {x}" for x in c["text"][lang]]
    lines += ["", (f"Точный текст законов — на [lex.uz]({res['law_texts']}). Это справка, а не юридическая "
                   "консультация; решение принимает инспектор.") if ru else
              (f"Qonunlarning aniq matni — [lex.uz]({res['law_texts']}) saytida. Bu ma’lumotnoma, yuridik maslahat "
               "emas; qarorni inspektor qabul qiladi.")]
    return "\n".join(lines).strip()


# --------------------------------------------------------------------------------------- точка входа

def calls_run(calls: list, name: str, args: dict) -> dict:
    res = tools.run_tool(name, args)
    calls.append({"name": name, "input": args, "summary": tools.summarize(name, res), "result": res})
    return res


def route(intent: str, p: dict) -> str:
    """Поправки по найденным параметрам: два ИНН — пары фирм, один ИНН — профиль фирмы."""
    if intent in ("company_profile", "company_pairs"):
        return "company_pairs" if len(p["inns"]) >= 2 else "company_profile"
    return intent


def resolve(text: str) -> tuple[str, float, dict]:
    """(намерение, уверенность, параметры) — с поправками route() и правилом для вопросов к справочнику."""
    try:
        customers = sorted({m for c in tools.store().tenders["customer_name"].dropna().unique()
                            for m in re.findall(r"«([^»]+)»", str(c))}, key=len, reverse=True)
    except Exception:  # noqa: BLE001
        customers = []
    p = intents.extract(text, customers)
    intent, conf = intents.classify(text)
    intent = route(intent, p)
    # явный номер проверки (A1…D8) или слово «закон/статья» без лота и ИНН — вопрос к справочнику
    if not p["lots"] and not p["inns"] and intent in ("methodology", "unknown") and re.search(
            r"(?<![A-Za-z0-9])[ABCDabcd]\s?[1-8](?!\d)|закон|стать[яиюе]|qonun|modda|рабоч\w* дн|срок\w* подач|"
            r"способ\w* закуп|сговор|iş kun|ish kun|xarid usul|til biriktir", text, re.I):
        intent = "law"
    return intent, conf, p


def answer(text: str, lang: str | None = None, fallback: bool = False) -> dict:
    """Ответ шаблонного режима: {answer, tool_calls, sources, intent, confidence, lang}."""
    lang = lang or intents.lang_of(text)
    intent, conf, p = resolve(text)
    calls: list = []
    handlers = {"explain_lot": _explain, "lot_participants": _participants, "company_profile": _company,
                "company_pairs": _pairs, "top_pairs_customer": _top_pairs, "search_lots": _search,
                "methodology": _methodology}
    try:
        if intent == "stats":
            body = _stats(p, lang, calls, text)
        elif intent == "law":
            body = _law(p, lang, calls, text)
        elif intent in handlers:
            body = handlers[intent](p, lang, calls)
        else:
            body = capabilities(lang)
    except tools.ToolError as e:
        body = TX[lang]["not_found"].format(what=str(e))
    sources = []
    for c in calls:
        for u in c["result"].get("sources") or []:
            if u and u not in sources:
                sources.append(u)
    t = TX[lang]
    parts = [body]
    if intent not in ("unknown", "law") and calls:
        parts += ["", t["not_proof"]]
        if sources:
            parts += ["", f"**{t['sources']}:** " + ", ".join(
                f"[{u.rsplit('/', 1)[-1] or u}]({u})" for u in sources[:8])]
    parts += ["", t["knowledge"] if intent == "law" else (t["fallback"] if fallback else t["template"])]
    return {"answer": "\n".join(parts).strip(), "tool_calls": calls, "sources": sources, "intent": intent,
            "confidence": round(conf, 3), "lang": lang}
