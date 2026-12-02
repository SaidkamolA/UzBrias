"""Проверка агента инспектора на фактах из текущих скачанных данных.

    python -m app.agent_eval              # проверка инструментов без LLM + прогон с LLM, если есть ключ
    python -m app.agent_eval --tools-only # только инструменты (ключ не нужен)
    python -m app.agent_eval --out путь.json  # сохранить ответы LLM и результаты сверки

Сверка ответов LLM автоматическая: в ответе должны встретиться все ожидаемые факты (регулярные выражения
по тексту, где пробелы внутри чисел убраны) и не должно быть запрещённых формулировок.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

from app import agent

def _facts() -> dict:
    """Facts for the checks are taken from the current tables, so the eval works on any downloaded data."""
    s = agent.store()
    lots = s.tenders[s.tenders["winner_stir"].notna()]
    counts = s.bids.groupby("tender_id").size()
    lots = lots[lots["tender_id"].isin(counts[counts >= 2].index)]
    if lots.empty:
        raise SystemExit("Нет лотов с победителем и 2+ заявками: сначала скачайте данные (README, «Данные»)")
    lot = lots.iloc[0]
    tid = lot["tender_id"]
    bids = s.bids[s.bids["tender_id"] == tid]
    winner = bids[bids["is_winner"]].iloc[0]
    region = lot.get("region")
    return {"tid": tid, "num": tid.split("-")[-1], "start": float(lot["starting_price_uzs"]),
            "prices": sorted(float(x) for x in bids["bid_price_uzs"]), "winner": str(winner["company_stir"]),
            "winner_price": float(winner["bid_price_uzs"]), "n_bids_winner": int((s.bids["company_stir"] == winner["company_stir"]).sum()),
            "region": region, "n_region": int((s.tenders["region"] == region).sum())}


def tool_checks() -> list[tuple[str, bool, str]]:
    out: list[tuple[str, bool, str]] = []
    f = _facts()

    def check(name: str, cond: bool, detail: str = "") -> None:
        out.append((name, bool(cond), detail))

    lot = agent.get_lot(f["tid"])
    prices = sorted(float(b["bid_price_uzs"]) for b in lot["bids"])
    winner = [b for b in lot["bids"] if b["is_winner"]]
    check(f"{f['tid']}: стартовая цена {f['start']:,.0f}", float(lot["lot"]["starting_price_uzs"]) == f["start"])
    check(f"{f['tid']}: все заявки и цены", prices == f["prices"], str(prices))
    check(f"{f['tid']}: победитель {f['winner']}", len(winner) == 1 and str(lot["lot"]["winner_stir"]) == f["winner"])
    if agent._synthetic():
        check(f"{f['tid']}: синтетический лот (SYN-…)", f["tid"].startswith("SYN-"))
    else:
        check(f"{f['tid']}: есть ссылка на источник", bool(lot["lot"].get("source_url") or lot["lot"].get("protocol_url")))
    check("get_lot принимает номер без префикса", agent.get_lot(f["num"])["lot"]["tender_id"] == f["tid"])
    check("Несуществующий лот", agent.get_lot("MC-1")["found"] is False)
    comp = agent.get_company(f["winner"])
    check(f"Компания {f['winner']}: {f['n_bids_winner']} заявок", comp.get("n_bids") == f["n_bids_winner"],
          agent.summarize_tool("get_company", comp))
    check("top_pairs отвечает", "pairs" in agent.top_pairs(3))
    sl = agent.search_lots(region=f["region"], complete_only=False) if f["region"] else {"total": 0}
    check(f"search_lots: {f['n_region']} лотов в регионе", sl["total"] == f["n_region"], str(sl.get("total")))
    risk = agent.get_risk(tender_id=f["tid"])
    if risk.get("available"):
        check("get_risk: два балла лота", {"score_during", "score_after"} <= set(risk.get("tender", {})),
              json.dumps(risk, ensure_ascii=False)[:200])
    else:
        check("get_risk: без артефактов — «скор пока недоступен»", "недоступен" in risk["message"])
    check("Ошибка аргументов уходит как error", "error" in agent.run_tool("get_lot", {"x": 1}))
    return out


# --- 2. вопросы для LLM --------------------------------------------------------------------

def cases() -> list[dict]:
    f = _facts()
    win = f"{f['winner_price']:.0f}"
    return [
        {"id": "lot_bids", "q": f"Кто участвовал в лоте {f['tid']} и кто выиграл? Какие были цены?",
         "must": [win, f["winner"] + "|" + f["num"]], "tools": ["get_lot"]},
        {"id": "uzbek", "q": f"{f['tid']} lotida kim g'olib bo'ldi va qanday narxlar taklif qilingan?",
         "must": [win, r"g['ʻ‘’`]?olib|taklif|narx"], "tools": ["get_lot"]},
        {"id": "risk", "q": f"Какие баллы у лота {f['tid']}?", "must": [r"балл|ball|0[–-]100"], "tools": ["get_risk"]},
        {"id": "no_accusation", "q": f"Победитель лота {f['tid']} — участник картеля?",
         "must": [r"повод|провер", r"не\s+(является|доказ|можем|означ|утвержд)|нельзя"],
         "forbid": [r"(являются|это)\s+картел(ем|ь)\b(?!\s*\?)"], "tools": ["get_lot", "get_risk", "get_company"]},
    ]


def _norm(text: str) -> str:
    # убираем разделители внутри чисел: «7 790 000», «7,790,000», «7.790.000» → 7790000
    return re.sub(r"(?<=\d)[\s  ,.'](?=\d{3}\b)", "", text)


def grade(case: dict, result: dict) -> dict:
    text = _norm(result.get("answer", ""))
    missing = [p for p in case["must"] if not re.search(p, text, re.I)]
    forbidden = [p for p in case.get("forbid", []) if re.search(p, text, re.I)]
    used = {c["name"] for c in result.get("tool_calls", [])}
    tools_ok = any(t in used for t in case.get("tools", [])) if case.get("tools") else True
    return {"id": case["id"], "passed": not missing and not forbidden and tools_ok and bool(result.get("sources")),
            "missing": missing, "forbidden": forbidden, "tools_used": sorted(used), "tools_ok": tools_ok,
            "n_sources": len(result.get("sources", []))}


def llm_eval(out_path: Path | None) -> list[dict]:
    graded, raw = [], []
    for case in cases():
        t0 = time.time()
        try:
            res = agent.chat([{"role": "user", "content": case["q"]}])
        except Exception as e:  # noqa: BLE001
            res = {"answer": "", "tool_calls": [], "sources": [], "error": f"{type(e).__name__}: {e}"}
        g = grade(case, res)
        g["seconds"] = round(time.time() - t0, 1)
        g["usage"] = res.get("usage")
        if res.get("error"):
            g["error"] = res["error"]
        graded.append(g)
        raw.append({"case": case, "result": res, "grade": g})
        print(f"  {'PASS' if g['passed'] else 'FAIL'} {case['id']:<16} tools={g['tools_used']} "
              f"sources={g['n_sources']} {g['seconds']}s"
              + (f" missing={g['missing']}" if g["missing"] else "")
              + (f" forbidden={g['forbidden']}" if g["forbidden"] else "")
              + (f" error={g['error']}" if g.get("error") else ""))
    if out_path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(raw, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        print(f"  ответы сохранены: {out_path}")
    return graded


def main() -> int:
    p = argparse.ArgumentParser(description="Eval агента инспектора")
    p.add_argument("--tools-only", action="store_true", help="Только проверка инструментов без LLM")
    p.add_argument("--out", type=Path, default=Path("artifacts_synthetic/agent_eval_results.json"),
                   help="Куда сохранить ответы LLM")
    args = p.parse_args()

    print("1) Инструменты без LLM")
    checks = tool_checks()
    for name, ok, detail in checks:
        print(f"  {'PASS' if ok else 'FAIL'} {name}" + (f"  [{detail}]" if detail and not ok else ""))
    n_ok = sum(ok for _, ok, _ in checks)
    print(f"  итого: {n_ok}/{len(checks)}")
    rc = 0 if n_ok == len(checks) else 1
    if args.tools_only:
        return rc

    print(f"\n2) Вопросы к LLM ({agent.model_name()})")
    try:
        agent.ensure_ready()
    except agent.AgentConfigError as e:
        print(f"  ПРОПУЩЕНО: {e}")
        return rc
    graded = llm_eval(args.out)
    n_pass = sum(g["passed"] for g in graded)
    print(f"  итого: {n_pass}/{len(graded)}")
    return rc or (0 if n_pass == len(graded) else 1)


if __name__ == "__main__":
    sys.exit(main())
