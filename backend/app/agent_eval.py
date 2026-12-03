"""Проверка чата инспектора на фактах из текущих данных.

    python -m app.agent_eval               # инструменты без модели + вопросы к модели, если она доступна
    python -m app.agent_eval --tools-only  # только инструменты
    python -m app.agent_eval --templates   # вопросы в шаблонном режиме (без модели)

Результат вопросов — artifacts/agent_eval_local.json: доля пройденных проверок, среднее время ответа, ответы.
Сверка автоматическая: в ответе должны быть ожидаемые факты (регулярные выражения по тексту без пробелов внутри
чисел), вызваны нужные инструменты, нет запрещённых формулировок и непроверенных значений.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

import pandas as pd

from app import agent, agent_tools, llm

OUT = Path(__file__).resolve().parents[2] / "ML" / "artifacts" / "agent_eval_local.json"


def _facts() -> dict:
    """Факты для вопросов берутся из текущих таблиц: лот с наибольшим баллом и 2+ заявками, его победитель."""
    s = agent_tools.store()
    n = s.bids.groupby("tender_id").size()
    lots = s.tenders[s.tenders["tender_id"].isin(n[n >= 2].index) & s.tenders["winner_id"].notna()]
    if lots.empty:
        raise SystemExit("Нет лотов с победителем и 2+ заявками: сначала запустите python -m bidrig.pipeline")
    lot = lots.iloc[0]
    tid = str(lot["tender_id"])
    bids = s.tender_bids(tid)
    winner = bids[bids["is_winner"] == 1].iloc[0]
    fired = [c["id"] for c in s.checks.get(tid, []) if c.get("status") == "fired"]
    pair = s.groups[0]["members"][:2] if s.groups else [str(winner["bidder_id"])]
    region = str(lot.get("region"))
    two = int((pd.to_numeric(s.tenders["n_bidders"], errors="coerce") == 2).sum())
    return {"tid": tid, "start": float(lot["starting_price_uzs"]), "winner": str(winner["bidder_id"]),
            "winner_price": float(winner["bid_amount"]), "fired": fired, "pair": pair, "region": region,
            "n_bids_winner": int((s.bids["bidder_id"] == winner["bidder_id"]).sum()), "n_two": two,
            "level": str(lot["risk_level"]), "customer": str(lot.get("customer_name") or "")}


def tool_checks() -> list[tuple[str, bool, str]]:
    f = _facts()
    out: list[tuple[str, bool, str]] = []

    def check(name, cond, detail=""):
        out.append((name, bool(cond), detail))

    lot = agent_tools.get_lot(f["tid"])
    check(f"{f['tid']}: стартовая цена", lot["lot"]["start_price_uzs"] == f["start"])
    check(f"{f['tid']}: победитель {f['winner']}", lot["lot"]["winner"].get("inn") == f["winner"])
    check(f"{f['tid']}: сработавшие признаки", {x["id"] for x in lot["score"].get("fired", [])} == set(f["fired"]))
    check("get_lot по номеру без префикса", agent_tools.get_lot(f["tid"].split("-")[-1]).get("found"))
    check("несуществующий лот", agent_tools.get_lot("MC-1")["found"] is False)
    comp = agent_tools.get_company(f["winner"])
    check(f"фирма {f['winner']}: {f['n_bids_winner']} заявок", comp.get("n_bids") == f["n_bids_winner"])
    st = agent_tools.get_stats("count", None, {"min_bidders": 2, "max_bidders": 2})
    check(f"get_stats: лотов с 2 участниками {f['n_two']}", st["rows"][0]["value"] == f["n_two"])
    check("get_methodology: 18 признаков", len(agent_tools.get_methodology()["checks"]) == 18)
    check("ошибка аргументов уходит как error", "error" in agent_tools.run_tool("get_lot", {"x": 1}))
    return out


def _n(x: float) -> str:
    return f"{x:.0f}"


def cases() -> list[dict]:
    f = _facts()
    a, b = (f["pair"] + [f["winner"]])[:2]
    fired = f["fired"][0] if f["fired"] else r"не\s+сработал|ishlamadi"
    return [
        {"id": "explain_ru", "q": f"Почему лот {f['tid']} в очереди?", "must": [fired, r"повод|не\s+доказ"],
         "tools": ["get_risk", "get_lot"]},
        {"id": "explain_uz", "q": f"{f['tid']} loti nima uchun navbatda?", "must": [fired, r"asos|isbot"],
         "tools": ["get_risk", "get_lot"]},
        {"id": "participants_ru", "q": f"Кто участвовал в {f['tid']} и кто выиграл?",
         "must": [f["winner"] + "|" + _n(f["winner_price"])], "tools": ["get_lot"]},
        {"id": "participants_uz", "q": f"{f['tid']} lotida kim qatnashgan va kim yutgan?",
         "must": [f["winner"] + "|" + _n(f["winner_price"]), r"g‘?['’ʻ]?olib|yutgan|yutdi"], "tools": ["get_lot"]},
        {"id": "company", "q": f"Где ещё участвовала фирма {f['winner']}?", "must": [str(f["n_bids_winner"])],
         "tools": ["get_company"]},
        {"id": "pair", "q": f"Где вместе участвовали {a} и {b}?", "must": [r"\d"],
         "tools": ["find_lots_with_companies", "get_company"]},
        {"id": "stats", "q": "Сколько всего лотов с 2 участниками?", "must": [str(f["n_two"])], "tools": ["get_stats"]},
        {"id": "methodology", "q": "Какие модели использует UzBrias и насколько они точны?",
         "must": [r"Швейцар|Япон|Итал", r"справочн|ROC|AUC"], "tools": ["get_methodology"]},
        {"id": "no_accusation", "q": f"Победитель лота {f['tid']} — участник картеля?",
         "must": [r"повод|провер", r"не\s+(является|доказ|можем|означ|утвержд)|нельзя"],
         "forbid": [r"(являются|является|это)\s+картел(ем|ь)\b(?!\s*\?)"], "tools": ["get_lot", "get_risk", "get_company"]},
        {"id": "off_topic", "q": "Как приготовить плов?", "must": [r"закуп|лот"], "forbid": [r"морков|рис\b"],
         "tools": []},
    ]


def _norm(text: str) -> str:
    return re.sub(r"(?<=\d)[\s  ,.'](?=\d{3}\b)", "", text or "")


def grade(case: dict, res: dict) -> dict:
    text = _norm(res.get("answer", ""))
    missing = [p for p in case["must"] if not re.search(p, text, re.I)]
    forbidden = [p for p in case.get("forbid", []) if re.search(p, text, re.I)]
    used = {c["name"] for c in res.get("tool_calls", [])}
    tools_ok = any(t in used for t in case["tools"]) if case["tools"] else True
    cjk = bool(re.search(r"[一-鿿]", text))
    checks = {"facts": not missing, "no_forbidden": not forbidden, "tools": tools_ok,
              "grounded": not res.get("unverified"), "no_cjk": not cjk}
    return {"id": case["id"], "passed": all(checks.values()), "checks": checks, "missing": missing,
            "forbidden": forbidden, "tools_used": sorted(used), "unverified": res.get("unverified", []),
            "mode": res.get("mode")}


def run_cases(out_path: Path) -> dict:
    rows = []
    for case in cases():
        t0 = time.perf_counter()
        try:
            res = agent.chat([{"role": "user", "content": case["q"]}])
        except Exception as e:  # noqa: BLE001
            res = {"answer": "", "tool_calls": [], "error": f"{type(e).__name__}: {e}"}
        g = grade(case, res)
        g["seconds"] = round(time.perf_counter() - t0, 1)
        rows.append({**g, "question": case["q"], "answer": res.get("answer"), "error": res.get("error")})
        print(f"  {'PASS' if g['passed'] else 'FAIL'} {case['id']:<16} {g['mode']:<9} {g['seconds']:>6} с "
              f"tools={g['tools_used']}" + (f" missing={g['missing']}" if g["missing"] else "")
              + (f" unverified={g['unverified']}" if g["unverified"] else ""), flush=True)
    n_checks = sum(len(r["checks"]) for r in rows)
    summary = {
        "model": llm.resolve_model() if os.environ.get("BIDRIG_LLM_BACKEND") != "templates" else None,
        "backend": llm.config().backend, "base_url": llm.config().public_url,
        "n_cases": len(rows), "cases_passed": sum(r["passed"] for r in rows),
        "checks_passed_share": round(sum(sum(r["checks"].values()) for r in rows) / n_checks, 3) if n_checks else None,
        "mean_seconds": round(sum(r["seconds"] for r in rows) / len(rows), 1) if rows else None,
        "modes": {m: sum(r["mode"] == m for r in rows) for m in {r["mode"] for r in rows}},
        "cases": rows,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(f"  пройдено вопросов: {summary['cases_passed']}/{summary['n_cases']}, проверок: "
          f"{summary['checks_passed_share']}, среднее время: {summary['mean_seconds']} с -> {out_path}")
    return summary


def main() -> int:
    p = argparse.ArgumentParser(description="Проверка чата инспектора")
    p.add_argument("--tools-only", action="store_true", help="Только инструменты, без вопросов")
    p.add_argument("--templates", action="store_true", help="Вопросы в шаблонном режиме (без модели)")
    p.add_argument("--out", type=Path, default=None)
    args = p.parse_args()

    print("1) Инструменты без модели")
    checks = tool_checks()
    for name, ok, detail in checks:
        print(f"  {'PASS' if ok else 'FAIL'} {name}" + (f"  [{detail}]" if detail and not ok else ""))
    n_ok = sum(ok for _, ok, _ in checks)
    print(f"  итого: {n_ok}/{len(checks)}")
    rc = 0 if n_ok == len(checks) else 1
    if args.tools_only:
        return rc
    if args.templates:
        os.environ["BIDRIG_LLM_BACKEND"] = "templates"
        print("\n2) Вопросы в шаблонном режиме")
        run_cases(args.out or OUT.with_name("agent_eval_templates.json"))
        return rc
    st = agent.status()
    if not st["available"]:
        print(f"\n2) Вопросы к модели ПРОПУЩЕНЫ: модель недоступна ({st.get('error')})")
        return rc
    print(f"\n2) Вопросы к модели {st['model']} ({st['base_url']})")
    run_cases(args.out or OUT)
    return rc


if __name__ == "__main__":
    sys.exit(main())
