"""Чат с агентом инспектора в терминале (для отладки).

    python -m app.agent_cli                       # интерактивный чат
    python -m app.agent_cli "Кто выиграл SYN-001335?"  # один вопрос
    python -m app.agent_cli --tool get_lot '{"tender_id": "SYN-001335"}'  # вызвать инструмент без LLM
"""

from __future__ import annotations

import argparse
import json
import sys

from app import agent


def _ask(history: list[dict]) -> str:
    answer = ""
    for ev in agent.chat_stream(history):
        if ev["type"] == "text":
            print(ev["text"], end="", flush=True)
        elif ev["type"] == "tool_call":
            print(f"\n  ⚙ {ev['name']}({json.dumps(ev['input'], ensure_ascii=False)}) → {ev['summary']}",
                  file=sys.stderr, flush=True)
        elif ev["type"] == "done":
            answer = ev["answer"]
            if ev["sources"]:
                print("\n\nИсточники:\n  " + "\n  ".join(ev["sources"][:10]))
            u = ev["usage"]
            print(f"\n[{ev['model']}: in {u['input_tokens']}, out {u['output_tokens']}, "
                  f"cache read {u['cache_read_input_tokens']}, cache write {u['cache_creation_input_tokens']}]",
                  file=sys.stderr)
    print()
    return answer


def main() -> int:
    p = argparse.ArgumentParser(description="Чат с агентом инспектора UzBrias")
    p.add_argument("question", nargs="?", help="Один вопрос (без него — интерактивный режим)")
    p.add_argument("--tool", help="Вызвать инструмент без LLM (имя инструмента)")
    args = p.parse_args()

    if args.tool:
        payload = json.loads(args.question or "{}")
        print(json.dumps(agent._clean(agent.run_tool(args.tool, payload)), ensure_ascii=False, indent=2))
        return 0

    try:
        agent.ensure_ready()
    except agent.AgentConfigError as e:
        print(f"Ошибка: {e}", file=sys.stderr)
        return 2

    history: list[dict] = []
    if args.question:
        history.append({"role": "user", "content": args.question})
        _ask(history)
        return 0
    print(f"Агент инспектора ({agent.model_name()}). Пустая строка или Ctrl-D — выход.")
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
