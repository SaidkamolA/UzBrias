"""UzBrias pipeline: downloaded public data -> two 0-100 scores per lot -> artifacts the API serves.

    python -m bidrig.sources.shaffof_results catalog|results|cards|build   # download (data/external, not in git)
    python -m bidrig.sources.xarid_registers                               # registers for D4
    python -m bidrig.pipeline                                              # this module -> artifacts_real/

With no downloaded data the pipeline still writes valid empty artifacts, so the API and the web app start
empty. Artifacts are git-ignored: they hold real tax IDs and names from the portals.
"""
from __future__ import annotations

import json
from collections import defaultdict
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

from . import rules
from .sources import EXTERNAL
from .sources.shaffof_results import OUT as SHAFFOF

TENDER_COLS = ["tender_id", "lot_number", "title", "customer_name", "customer_stir", "region", "category",
               "object_type", "published_date", "bid_deadline", "award_date", "starting_price_uzs",
               "winning_price_uzs", "winner_stir", "portal_bidders", "bid_coverage", "contract_price_final",
               "n_agreements", "term_extended", "source_url"]
BID_COLS = ["tender_id", "company_stir", "company_name", "bid_price_uzs", "total_score", "is_winner", "is_reserve",
            "is_disqualified", "submitted_at"]
PAIR_MIN_SHARED = 3


def _read(path, cols, ids):
    if not Path(path).exists():
        return pd.DataFrame(columns=cols)
    return pd.read_csv(path, dtype={c: str for c in ids})


def load_inputs(root=SHAFFOF, registers=EXTERNAL):
    root = Path(root)
    tenders = _read(root / "tenders.csv", TENDER_COLS, ["tender_id", "lot_number", "customer_stir", "winner_stir"])
    bids = _read(root / "bids.csv", BID_COLS, ["tender_id", "company_stir"])
    for col in ("is_winner", "is_reserve", "is_disqualified"):
        if col in bids:
            bids[col] = bids[col].astype(str).str.lower().isin(["true", "1"])
    risky_path = Path(registers) / "risky_vendors.jsonl"
    risky = ([json.loads(x)["inn"] for x in risky_path.read_text(encoding="utf-8").splitlines() if x.strip()]
             if risky_path.exists() else None)
    return tenders, bids, risky


def _v(x):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) or x is pd.NA else x


def to_lots(tenders, bids):
    books = {t: b for t, b in bids.groupby("tender_id", sort=False)}
    lots = []
    for r in tenders.to_dict("records"):
        r = {k: _v(v) for k, v in r.items()}
        book = books.get(r["tender_id"])
        term = r.get("term_extended")
        lots.append({
            "lot_id": r["tender_id"], "source": "shaffof", "method": "construction",
            "buyer_id": r.get("customer_stir"), "winner_id": r.get("winner_stir"), "category": r.get("category"),
            "subject": r.get("title"), "start_price": r.get("starting_price_uzs"), "win_price": r.get("winning_price_uzs"),
            "n_bidders": r.get("portal_bidders"), "published": r.get("published_date"),
            "bid_deadline": r.get("bid_deadline"), "award_date": r.get("award_date"),
            "contract_price_final": r.get("contract_price_final"), "n_agreements": r.get("n_agreements"),
            "term_extended": None if term is None else str(term).lower() in ("true", "1"),
            "bids": [] if book is None else [
                {"bidder_id": b["company_stir"], "price": _v(b.get("bid_price_uzs")), "is_winner": bool(b["is_winner"]),
                 "is_disqualified": bool(b["is_disqualified"]), "submitted_at": _v(b.get("submitted_at"))}
                for b in book.to_dict("records")],
        })
    return lots


def _code(fired):
    return ";".join(f"{f['id']}:{f['points']}" for f in fired)


def _all_checks(res):
    out = []
    for phase in (rules.DURING, rules.AFTER):
        fired = {f["id"]: f for f in res[phase]["fired"]}
        for c in rules.PHASE_CHECKS[phase]:
            f = fired.get(c.id)
            status = "fired" if f else ("na" if c.id in res[phase]["not_computable"] else "clear")
            out.append({"id": c.id, "phase": phase, "status": status, "points": f["points"] if f else 0,
                        "max": c.points, "title_uz": c.title_uz, "title_ru": c.title_ru, "law": c.law,
                        "source": c.source, "reason": f["reason"] if f else None,
                        "why": res[phase]["not_computable"].get(c.id)})
    return out


def pairs(bids, tenders):
    """Co-bidding pairs: two firms that bid together in at least PAIR_MIN_SHARED lots."""
    winners = dict(zip(tenders.tender_id, tenders.winner_stir)) if len(tenders) else {}
    by_pair = defaultdict(list)
    admitted = bids[~bids.is_disqualified] if len(bids) else bids
    for tid, book in admitted.groupby("tender_id", sort=False):
        firms = sorted(set(book.company_stir))
        if len(firms) > 12:          # very large lots tell little about a pair
            continue
        for a, b in combinations(firms, 2):
            by_pair[(a, b)].append(tid)
    groups = []
    for (a, b), lots in by_pair.items():
        if len(lots) < PAIR_MIN_SHARED:
            continue
        won = [t for t in lots if winners.get(t) in (a, b)]
        wins_a = sum(winners.get(t) == a for t in lots)
        wins_b = sum(winners.get(t) == b for t in lots)
        groups.append({
            "type": "pair", "members": [a, b], "n_shared_tenders": len(lots),
            # Share of their joint lots that one of the two won: firms that meet often and keep winning.
            "score": round(len(won) / len(lots), 3),
            "shared_tenders": [{"tender_id": t, "winner_id": winners.get(t)} for t in lots],
            "evidence": [f"{len(lots)} ta lotda birga qatnashgan, {len(won)} tasini ulardan biri yutgan "
                         f"({wins_a} / {wins_b})."]})
    groups.sort(key=lambda g: (-(g["score"] * g["n_shared_tenders"]), -g["n_shared_tenders"], g["members"]))
    for i, g in enumerate(groups, 1):
        g["group_id"] = f"P{i:04d}"
    return groups


def build(out="artifacts_real", root=SHAFFOF, metrics_extra=None, registers=EXTERNAL):
    tenders, bids, risky = load_inputs(root, registers)
    lots = to_lots(tenders, bids)
    results = rules.score_lots(lots, risky=risky)
    rows, expl, checks = [], {}, {}
    for t, res in zip(tenders.to_dict("records"), results):
        d, a = res[rules.DURING], res[rules.AFTER]
        tid = t["tender_id"]
        fired = d["fired"] + a["fired"]
        expl[tid] = [{"feature": f["id"], "check": f["id"], "phase": f["phase"], "contribution": f["points"],
                      "max": f["max"], "title": f["title_ru"], "title_uz": f["title_uz"], "law": f["law"],
                      "value": f["evidence"] or None, "text": f"{f['id']} · {f['title_uz']}. {f['reason']} ({f['law']})",
                      "source_url": t.get("source_url")} for f in fired]
        checks[tid] = _all_checks(res)
        rows.append({**{k: t.get(k) for k in TENDER_COLS}, "winner_id": t.get("winner_stir"),
                     "n_bidders": t.get("portal_bidders"),
                     "score_during": d["score"], "score_after": a["score"],
                     "computed_during": len(d["computed"]), "computed_after": len(a["computed"]),
                     "checks_during": _code(d["fired"]), "checks_after": _code(a["fired"]),
                     "risk_score": float(d["score"]),
                     "risk_level": "scored" if d["computed"] else "insufficient_data",
                     "top_reasons": " | ".join(e["text"] for e in expl[tid][:5])})
    scores = pd.DataFrame(rows, columns=[*TENDER_COLS, "winner_id", "n_bidders", "score_during", "score_after",
                                         "computed_during", "computed_after", "checks_during", "checks_after",
                                         "risk_score", "risk_level", "top_reasons"])
    groups = pairs(bids, tenders)

    b = bids.merge(tenders[["tender_id", "starting_price_uzs"]], on="tender_id", how="left") if len(bids) else bids
    b = b.assign(bidder_id=b.get("company_stir"), bid_amount=b.get("bid_price_uzs"), bidder_name=b.get("company_name"))
    if len(b):
        per = b.merge(scores[["tender_id", "score_during", "score_after"]], on="tender_id", how="left")
        firms = per.groupby("company_stir").agg(
            name=("company_name", "first"), n_bids=("tender_id", "size"), n_wins=("is_winner", "sum"),
            risk_score=("score_during", "mean"), max_score=("score_during", "max"),
            after_score=("score_after", "mean")).reset_index().rename(columns={"company_stir": "company_id"})
        firms["n_scored"] = firms.n_bids
        firms["win_rate"] = firms.n_wins / firms.n_bids
        first_group = {}
        for g in groups:
            for m in g["members"]:
                first_group.setdefault(m, g["group_id"])
        firms["group_id"] = firms.company_id.map(first_group)
        firms = firms.sort_values("risk_score", ascending=False)
    else:
        firms = pd.DataFrame(columns=["company_id", "name", "n_bids", "n_wins", "risk_score", "max_score",
                                      "after_score", "n_scored", "win_rate", "group_id"])

    fired_counts = defaultdict(int)
    computed_counts = defaultdict(int)
    for res in results:
        for phase in (rules.DURING, rules.AFTER):
            for f in res[phase]["fired"]:
                fired_counts[f["id"]] += 1
            for c in res[phase]["computed"]:
                computed_counts[c] += 1
    metrics = {**(metrics_extra or {}), "uzbekistan": {
        "labels_available": False, "scale": "two scores 0-100 (during / after the tender), no levels",
        "note": "Меток сговора по Узбекистану нет: балл задаёт очередь проверки, а не вероятность.",
        "n_catalog": len(scores), "n_bids": len(bids), "n_companies": len(firms), "n_groups": len(groups),
        "registers": {"tax_risk": risky is not None},
        "checks": {c: {"phase": rules.CHECKS[c].phase, "points": rules.CHECKS[c].points,
                       "computed": computed_counts[c], "fired": fired_counts[c],
                       "rate": round(fired_counts[c] / computed_counts[c], 4) if computed_counts[c] else None}
                   for c in rules.CHECKS},
        "thresholds": {"C7_minutes": rules.C7_MINUTES, "A1_max_bidders": rules.A1_MAX_BIDDERS,
                       "D5_share": rules.D5_SHARE}}}

    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    scores.to_csv(out / "tender_scores.csv", index=False)
    firms.to_csv(out / "company_scores.csv", index=False)
    b.to_csv(out / "bids_enriched.csv", index=False)
    for name, obj in [("cartel_groups", groups), ("explanations", expl), ("checks", checks), ("metrics", metrics)]:
        (out / f"{name}.json").write_text(json.dumps(obj, ensure_ascii=False, default=str), encoding="utf-8")
    return metrics


def score_upload(bids, tenders=None):
    """Score uploaded bid books (API /score) with the same two scores; no archive is needed."""
    b = bids.copy()
    alias = {"bidder_id": "company_stir", "bid_amount": "bid_price_uzs", "bidder_name": "company_name"}
    for src, dst in alias.items():
        if dst not in b and src in b:
            b[dst] = b[src]
    for col in ("is_winner", "is_reserve", "is_disqualified"):
        b[col] = b[col].astype(str).str.lower().isin(["true", "1"]) if col in b else False
    if "submitted_at" not in b:
        b["submitted_at"] = None
    b["tender_id"], b["company_stir"] = b.tender_id.astype(str), b.company_stir.astype(str)
    t = pd.DataFrame({"tender_id": b.tender_id.unique()})
    if tenders is not None and "tender_id" in tenders:
        extra = tenders.copy()
        extra["tender_id"] = extra.tender_id.astype(str)
        t = t.merge(extra, on="tender_id", how="left")
    for col in TENDER_COLS:
        if col not in t:
            t[col] = None
    win = b[b.is_winner & ~b.is_disqualified]
    t["winner_stir"] = t.winner_stir.fillna(t.tender_id.map(win.groupby("tender_id").company_stir.first()))
    t["winning_price_uzs"] = t.winning_price_uzs.fillna(t.tender_id.map(win.groupby("tender_id").bid_price_uzs.first()))
    t["portal_bidders"] = t.portal_bidders.fillna(t.tender_id.map(b.groupby("tender_id").size()))
    _, _, risky = load_inputs()
    results = rules.score_lots(to_lots(t, b), risky=risky)
    out = []
    for tid, r in zip(t.tender_id, results):
        fired = r[rules.DURING]["fired"] + r[rules.AFTER]["fired"]
        out.append({"tender_id": tid, "score_during": r[rules.DURING]["score"], "score_after": r[rules.AFTER]["score"],
                    "risk_score": r[rules.DURING]["score"],
                    "top_reasons": [f"{f['id']} · {f['title_uz']}. {f['reason']}" for f in fired],
                    "explanation": [{"feature": f["id"], "contribution": f["points"],
                                     "text": f"{f['id']} · {f['title_uz']}. {f['reason']} ({f['law']})"} for f in fired],
                    "checks": _all_checks(r)})
    out.sort(key=lambda x: (-x["score_during"], -x["score_after"]))
    return out
