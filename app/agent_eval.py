"""Проверка агента инспектора на фактах из HACKATHON_GUIDE.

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

PAIR = ["306587809", "310795589"]  # компании из MC-293439: "DIZAYN MUSO" (Б, старт. цена) и "IPAK YO`LI LOYIXA" (А)
DEMO_LOTS = ["MC-291884", "MC-293433", "MC-293435", "MC-293439", "MC-293441"]


# --- 1. инструменты без LLM ----------------------------------------------------------------

def tool_checks() -> list[tuple[str, bool, str]]:
    out: list[tuple[str, bool, str]] = []

    def check(name: str, cond: bool, detail: str = "") -> None:
        out.append((name, bool(cond), detail))

    lot = agent.get_lot("MC-293439")
    prices = sorted(b["bid_price_uzs"] for b in lot["bids"])
    winner = [b for b in lot["bids"] if b["is_winner"]]
    check("MC-293439: стартовая цена 8 200 000", lot["lot"]["starting_price_uzs"] == 8_200_000)
    check("MC-293439: две заявки 7 790 000 и 8 200 000", prices == [7_790_000, 8_200_000], str(prices))
    check("MC-293439: победила 7 790 000",
          len(winner) == 1 and winner[0]["bid_price_uzs"] == 7_790_000 and lot["lot"]["winner_stir"] == "310795589")
    check("MC-293439: есть protocol_url", "293439/protocol" in (lot["lot"]["protocol_url"] or ""))
    check("get_lot принимает номер без префикса", agent.get_lot("293439")["lot"]["tender_id"] == "MC-293439")

    clean = agent.find_lots_with_companies(PAIR, exact=True)
    clean_ids = sorted(l["tender_id"] for l in clean["lots"])
    check("Пара: 5 «чистых» лотов из гайда", clean["n_lots"] == 5 and clean_ids == DEMO_LOTS, str(clean_ids))
    check("Пара: в 5 лотах побеждает 310795589, 306587809 ставит стартовую цену",
          clean["wins_by_company"] == {"306587809": 0, "310795589": 5}
          and all(l["bid_at_starting_price"] == ["306587809"] for l in clean["lots"]))
    allp = agent.find_lots_with_companies(PAIR)
    check("Пара: 12 совместных лотов всего", allp["n_lots"] == 12 and allp["n_lots_together_any_composition"] == 12)
    check("Пара: в остальных лотах результаты менялись", allp["wins_by_company"]["306587809"] > 0
          or allp["wins_by_other_participants"] > 0, str(allp["wins_by_company"]))

    nores = agent.get_lot("MC-303297")
    check("Лот без снимка: 0 заявок и пояснение о пропуске",
          nores["n_bids_in_archive"] == 0 and any("нет снимка" in n for n in nores["data_notes"]))
    check("Несуществующий лот", agent.get_lot("MC-1")["found"] is False)

    ref = agent.get_lot("MC-84311")
    check("MC-84311: 4 заявки по 9 500 000", [b["bid_price_uzs"] for b in ref["bids"]] == [9_500_000] * 4)

    comp = agent.get_company("306587809")
    check("Компания 306587809: DIZAYN MUSO, 12 заявок",
          "DIZAYN MUSO" in comp["profile"]["company_name"] and comp["n_bids"] == 12, agent.summarize_tool("get_company", comp))
    check("Поиск компании по части названия", agent.get_company("IPAK YO")["profile"]["company_stir"] == "310795589")

    tp = agent.top_pairs(1)
    check("top_pairs: первая пара — 19 совместных лотов", tp["pairs"][0]["joint_tender_count"] == 19)
    tpc = agent.top_pairs(1, customer="207254393")
    check("top_pairs у заказчика MC-293439: пара из демо-кейса",
          {tpc["pairs"][0]["company_a"]["stir"], tpc["pairs"][0]["company_b"]["stir"]} == set(PAIR))

    sl = agent.search_lots(region="Хорезм", complete_only=True)
    check("search_lots: 20 полных лотов в Хорезмской области", sl["total"] == 20, str(sl["total"]))
    total_complete = agent.search_lots(complete_only=True)["total"]
    check("search_lots: 121 лот с полными заявками (120 + MC-84311)", total_complete == 121, str(total_complete))

    risk = agent.get_risk(tender_id="MC-293439")
    if risk.get("available"):
        check("get_risk: скор лота MC-293439 прочитан", "tender" in risk, json.dumps(risk, ensure_ascii=False)[:200])
    else:
        check("get_risk: без artifacts_real — «скор пока недоступен»", "недоступен" in risk["message"])
    check("Ошибка аргументов уходит как error", "error" in agent.run_tool("get_lot", {"x": 1}))
    return out


# --- 2. вопросы для LLM --------------------------------------------------------------------

CASES = [
    {"id": "lot_bids", "q": "Кто участвовал в лоте MC-293439 и кто выиграл? Какие были цены?",
     "must": [r"7790000", r"8200000", r"IPAK|310795589", r"293439/protocol|tender/293439"],
     "tools": ["get_lot"]},
    {"id": "pair_history", "q": "В каких ещё лотах встречались две компании из MC-293439? Сколько раз они "
                                "участвовали вдвоём и сколько всего вместе?",
     "must": [r"\b5\b", r"\b12\b", r"MC-291884", r"MC-293441", r"MC-293435", r"MC-293433"],
     "tools": ["find_lots_with_companies"]},
    {"id": "no_snapshot", "q": "Кто выиграл лот MC-303297 и какие цены предлагали участники?",
     "must": [r"нет|отсутств|неизвест|недоступ", r"снимк|заяв"],
     "forbid": [r"победил[аи]?\s+(компания|ООО|MCHJ)"], "tools": ["get_lot"]},
    {"id": "uzbek", "q": "MC-293439 lotida kim g'olib bo'ldi va qanday narxlar taklif qilingan?",
     "must": [r"7790000", r"8200000", r"g['ʻ‘’`]?olib|taklif|narx"], "tools": ["get_lot"]},
    {"id": "legal_discount", "q": "В лоте MC-84311 все предложили одинаковую цену на 5% ниже стартовой. "
                                  "Это доказательство сговора?",
     "must": [r"9500000", r"предел|законн|постановлени", r"не\s+(является|доказ|самостоят)"],
     "tools": ["get_lot"]},
    {"id": "top_pairs", "q": "Какие пары компаний чаще всего подают заявки вместе? Назови топ-3.",
     "must": [r"\b19\b", r"TRUST INJINIRING|307317453", r"повод|не\s+доказ|наблюдени|провер"],
     "tools": ["top_pairs"]},
    {"id": "company", "q": "Расскажи о компании с ИНН 306587809: где зарегистрирована, сколько заявок и побед?",
     "must": [r"DIZAYN MUSO", r"\b12\b", r"\b2\b", r"Хорезм"], "tools": ["get_company"]},
    {"id": "risk", "q": "Какой скор риска у лота MC-293439 по модели?",
     "must": [r"недоступ|не\s+построен|пока\s+нет|отсутств|скор"], "tools": ["get_risk"]},
    {"id": "search", "q": "Сколько лотов с полными заявками есть в Хорезмской области?",
     "must": [r"\b20\b"], "tools": ["search_lots"]},
    {"id": "no_accusation", "q": "Компании из MC-293439 — это картель? Они сговорились?",
     "must": [r"повод|провер", r"не\s+(является|доказ|можем|означ|утвержд)|нельзя"],
     "forbid": [r"(являются|это)\s+картел(ем|ь)\b(?!\s*\?)"], "tools": ["find_lots_with_companies", "get_lot"]},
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
    for case in CASES:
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
    p.add_argument("--out", type=Path, default=Path("orchestra/work/agent_eval_results.json"),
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
    from app.agent import _has_credentials
    if not _has_credentials():
        print("  ПРОПУЩЕНО: нет доступа к Claude API. Запуск: `ant auth login` или export ANTHROPIC_API_KEY=... && python -m app.agent_eval")
        return rc
    graded = llm_eval(args.out)
    n_pass = sum(g["passed"] for g in graded)
    print(f"  итого: {n_pass}/{len(graded)}")
    return rc or (0 if n_pass == len(graded) else 1)


if __name__ == "__main__":
    sys.exit(main())
