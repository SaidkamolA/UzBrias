"""Проверка связи с локальной моделью перед запуском чата инспектора.

    .venv/Scripts/python backend/scripts/check_llm.py            # Windows
    .venv/bin/python backend/scripts/check_llm.py                # Linux / macOS

Читает backend/.env (как бэкенд), затем:
  1. адрес модели и режим BIDRIG_OFFLINE (адрес должен быть внутренним);
  2. GET /v1/models — время ответа, список моделей, есть ли нужная;
  3. «Ответь одним словом: да» — время короткого ответа (без рассуждений);
  4. тестовый вызов инструмента с настоящим системным промптом и всеми инструментами чата —
     модель должна вызвать get_lot; заодно видно, сколько токенов занимает промпт.
При ошибке печатает подсказки. Код выхода: 0 — всё в порядке, 1 — есть ошибки.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT / "backend", ROOT / "ML"):
    sys.path.insert(0, str(_p))

from app import llm  # noqa: E402  (llm сам читает .env при импорте)

OLLAMA_DEFAULT_CTX = 4096

HINTS = """\
Что проверить (подробно — backend/LOCAL_LLM.md, раздел «Что делать, если…»):
  • ПК выключен или спит? (Chrome Remote Desktop; `powercfg /change standby-timeout-ac 0`)
  • Tailscale включён на обоих устройствах и аккаунт один? (`tailscale status`, `ping 100.x.x.x`)
  • Ollama запущена на ПК? (значок в трее; http://127.0.0.1:11434/v1/models на самом ПК)
  • OLLAMA_HOST=0.0.0.0:11434 задан (`setx`) и Ollama перезапущена после этого?
    Правило брандмауэра на порт 11434 для 100.64.0.0/10 создано?
  • Модель скачана (`ollama pull qwen3:8b` или та, что в BIDRIG_LLM_MODEL)?
  • В backend/.env ноутбука: LOCAL_LLM_BASE_URL=http://100.x.x.x:11434/v1 (с /v1 на конце)."""


def ok(msg: str) -> None:
    print(f"  [OK]   {msg}")


def warn(msg: str) -> None:
    print(f"  [!]    {msg}")


def fail(msg: str) -> None:
    print(f"  [FAIL] {msg}")


def main() -> int:
    cfg = llm.config()
    errors = 0
    print("Чат инспектора: проверка локальной модели\n")
    print(f"Адрес:    {cfg.public_url}")
    print(f"Модель:   {cfg.model}")
    print(f"OFFLINE:  {'1 (только внутренняя сеть)' if cfg.offline else '0'}")
    print(f"Режим:    {cfg.backend}   рассуждения: {'вкл' if cfg.think else 'выкл'}   таймаут: {cfg.timeout:.0f} с\n")
    if cfg.backend == "templates":
        warn("BIDRIG_LLM_BACKEND=templates — чат работает без модели, проверять нечего.")
        return 0

    # 1. адрес
    print("1. Адрес модели")
    try:
        llm.check_offline(cfg)
        ok("адрес внутренний" if cfg.offline else "проверка адреса выключена (BIDRIG_OFFLINE=0)")
    except llm.AgentConfigError as e:
        fail(str(e))
        print("\n  Укажите адрес ПК в Tailscale (100.x.x.x) или localhost в LOCAL_LLM_BASE_URL.")
        return 1

    # 2. список моделей
    print("2. Список моделей (GET /v1/models)")
    t0 = time.perf_counter()
    try:
        ids = llm.list_models(timeout=5.0)
    except (llm.LLMUnavailable, llm.LLMError) as e:
        fail(str(e))
        print("\n" + HINTS)
        return 1
    ok(f"ответ за {(time.perf_counter() - t0) * 1000:.0f} мс; моделей: {len(ids)}: {', '.join(ids) or '—'}")
    if cfg.model in ids:
        ok(f"нужная модель {cfg.model} есть")
    else:
        model = llm.resolve_model()
        warn(f"модели {cfg.model} нет на сервере — чат возьмёт {model}. Скачать: `ollama pull {cfg.model}`")

    # 3. короткий ответ
    print("3. Короткий ответ («Ответь одним словом: да»)")
    try:
        r = llm.complete([{"role": "system", "content": "Отвечай кратко." + llm.system_suffix()},
                          {"role": "user", "content": "Ответь одним словом: да"}], max_tokens=16)
        sec = r["elapsed_ms"] / 1000
        (ok if sec < 15 else warn)(f"«{r['content'][:40]}» за {sec:.1f} с (модель {r['model']})")
        if sec >= 15:
            warn("долго: модель загружалась в память или включены рассуждения. Повторите проверку.")
    except (llm.LLMUnavailable, llm.LLMError) as e:
        fail(str(e))
        print("\n" + HINTS)
        return 1

    # 4. вызов инструмента с настоящим промптом
    print("4. Вызов инструмента (системный промпт чата + все инструменты)")
    from app import agent, agent_tools
    try:
        tid = str(agent_tools.store().tenders["tender_id"].iloc[0])
    except Exception:  # noqa: BLE001 — данных может не быть, проверка всё равно имеет смысл
        tid = "SYN-000001"
    try:
        r = llm.complete([{"role": "system", "content": agent.system_prompt()},
                          {"role": "user", "content": f"Кто выиграл лот {tid}?"}],
                         tools=agent_tools.openai_tools(), max_tokens=256)
    except (llm.LLMUnavailable, llm.LLMError) as e:
        fail(str(e))
        errors += 1
    else:
        names = [c["name"] for c in r["tool_calls"]]
        sec = r["elapsed_ms"] / 1000
        if "get_lot" in names:
            ok(f"модель вызвала get_lot({r['tool_calls'][names.index('get_lot')]['arguments']}) за {sec:.1f} с")
        elif names:
            warn(f"модель вызвала {', '.join(names)} вместо get_lot за {sec:.1f} с")
        else:
            fail(f"модель не вызвала инструмент за {sec:.1f} с; ответ: «{r['content'][:120]}»")
            errors += 1
        pt = (r["usage"] or {}).get("prompt_tokens")
        if pt:
            msg = f"промпт: {pt} токенов (контекст Ollama по умолчанию {OLLAMA_DEFAULT_CTX})"
            if pt > OLLAMA_DEFAULT_CTX * 0.6:
                warn(msg + " — после ответа инструмента может не хватить места. На ПК задайте "
                     "OLLAMA_CONTEXT_LENGTH=32768 (или 16384 при нехватке видеопамяти) и перезапустите Ollama.")
            else:
                ok(msg)

    print("\nИтог: " + ("всё в порядке, чат будет отвечать моделью." if not errors
                        else "есть ошибки — чат будет отвечать в шаблонном режиме."))
    if errors:
        print("\n" + HINTS)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
