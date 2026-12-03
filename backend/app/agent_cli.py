"""Чат инспектора в терминале (для отладки).

    python -m app.agent_cli                                   # интерактивный чат
    python -m app.agent_cli "Кто выиграл SYN-000748?"         # один вопрос
    python -m app.agent_cli --tool get_lot '{"tender_id": "SYN-000748"}'   # инструмент без модели
"""

from __future__ import annotations

import argparse
import json
import sys

from app import agent


def _ask(history: list[dict]) -> str:
    answer = ""
    for ev in agent.chat_stream(history):
        if ev["type"] == "status":
            print(f"  … {ev['text']}", file=sys.stderr, flush=True)
        elif ev["type"] == "tool_call":
            print(f"  ⚙ {ev['name']}({json.dumps(ev['input'], ensure_ascii=False)}) → {ev['summary']}",
                  file=sys.stderr, flush=True)
        elif ev["type"] == "text":
            print(ev["text"], flush=True)
        elif ev["type"] == "done":
            answer = ev["answer"]
            if ev["sources"]:
                print("\nИсточники: " + ", ".join(ev["sources"][:10]))
            print(f"\n[режим {ev['mode']}, модель {ev.get('model')}, {ev['elapsed_ms'] / 1000:.1f} с]", file=sys.stderr)
    return answer


def main() -> int:
    p = argparse.ArgumentParser(description="Чат инспектора UzBrias")
    p.add_argument("question", nargs="?", help="Один вопрос (без него — интерактивный режим)")
    p.add_argument("--tool", help="Вызвать инструмент без модели (имя инструмента)")
    args = p.parse_args()
    if args.tool:
        print(json.dumps(agent.run_tool(args.tool, json.loads(args.question or "{}")), ensure_ascii=False, indent=2))
        return 0
    history: list[dict] = []
    if args.question:
        history.append({"role": "user", "content": args.question})
        _ask(history)
        return 0
    st = agent.status()
    print(f"Чат инспектора: режим {st['mode']}, модель {st['model']}. Пустая строка — выход.")
    while True:
        try:
            q = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not q:
            break
        history.append({"role": "user", "content": q})
        history.append({"role": "assistant", "content": _ask(history) or "(пустой ответ)"})
    return 0


if __name__ == "__main__":
    sys.exit(main())
