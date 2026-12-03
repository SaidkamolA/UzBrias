"""Apply scoreboard v1.1 (bidrig/rules.py) to the Shaffof construction catalog.

The team's earlier signals stay as evidence inside the scoreboard:
    coalition group (ML), group_repeat, winner_rotation -> C3
    cover_at_start, too close / equal-step bids         -> C5 (computed by rules.check_C5)
The old 0..1 priority is kept as ``ml_risk_score`` for reference; it is not part of the 0-100 score.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

from . import rules

ROOT = Path(__file__).resolve().parents[2]
EXTERNAL = Path(os.environ.get("UZBRIAS_EXTERNAL", ROOT / "data/Uzbek_BRIAS_Data/data/external"))
C3_GROUP_SCORE = .5       # coalition group score that counts as repeated-group evidence


def _read_jsonl(path):
    if not path.exists():
        return None
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def load_registers(root=EXTERNAL):
    """Registers downloaded by bidrig.sources.xarid_registers (not in git). Missing -> None (check is na)."""
    root = Path(root)
    dishonest = _read_jsonl(root / "dishonest_suppliers.jsonl")
    risky = _read_jsonl(root / "risky_vendors.jsonl")
    return (None if dishonest is None else [{"firm_id": r["inn"], "start": r.get("start"), "end": r.get("end")}
                                            for r in dishonest if r.get("inn")],
            None if risky is None else [r["inn"] for r in risky if r.get("inn")])


def _bool(v):
    return bool(v) and not (isinstance(v, float) and np.isnan(v))


def catalog_to_lots(scores, bids):
    """One rules.py lot per catalog row. `scores` is the frame built in real_scoring.score_catalog."""
    books = {tid: b for tid, b in bids.groupby("tender_id", sort=False)}
    lots = []
    for r in scores.itertuples(index=False):
        book = books.get(r.tender_id)
        # Same guard as the team's eligible_ids: only the 2026 cohort has the legal floor needed for price checks.
        complete = (r.cohort == "catalog_2026" and r.bid_coverage == "complete" and book is not None
                    and len(book) == r.portal_bidders)
        lot = {"lot_id": r.tender_id, "source": "shaffof", "method": "construction",
               "buyer_id": r.customer_stir, "category": f"{r.category}|{r.lot_type}", "subject": r.title,
               "start_price": r.starting_price_uzs, "published": r.published_date, "award_date": r.award_date,
               "n_bidders": len(book) if complete else r.portal_bidders, "flags": {}, "flag_reasons": {},
               "complete": complete}
        if pd.notna(r.winner_stir):
            lot.update(winner_id=r.winner_stir, win_price=r.winning_price_uzs)
        if complete:
            lot["bids"] = [{"bidder_id": b.company_stir, "price": b.bid_price_uzs, "is_winner": bool(b.is_winner),
                            "is_reserve": bool(b.is_reserve), "is_disqualified": bool(b.is_disqualified)}
                           for b in book.itertuples()]
            if book.floor_price_uzs.notna().any():
                lot["floor_price"] = float(book.floor_price_uzs.dropna().iloc[0])
            admitted = book[~book.is_disqualified]
            winner = admitted[admitted.is_winner]
            # Observed rule on Shaffof: the winner is the lowest admitted offer (120 of 121 lots),
            # so price decides; otherwise the weight is unknown and B1 stays na.
            if len(winner) == 1 and winner.bid_price_uzs.iloc[0] <= admitted.bid_price_uzs.min() + .01:
                lot["price_weight"] = 100.0
            g = getattr(r, "coalition_score", np.nan)
            if (pd.notna(g) and g >= C3_GROUP_SCORE) or getattr(r, "winner_rotation", np.nan) == 1:
                lot["flags"]["C3"] = True
                lot["flag_reasons"]["C3"] = (
                    f"Shu firmalar guruhi ({getattr(r, 'coalition_group_id', None) or '—'}) bir necha lotda birga "
                    f"qatnashgan, rollari takrorlangan; guruh bali {g:.2f}." if pd.notna(g) and g >= C3_GROUP_SCORE
                    else "Ketma-ket natijalarda guruhning har bir a’zosi bir martadan yutgan.")
        lots.append(lot)
    return lots


def apply(scores, bids, registers=None, legacy=None):
    """Return `scores` with the 0-100 v1.1 score and the explanation per lot."""
    dishonest, risky = registers if registers is not None else load_registers()
    lots = catalog_to_lots(scores, bids)
    ctx = rules.build_context(lots, dishonest=dishonest, risky=risky)
    results = [rules.score_lot(lot, ctx) for lot in lots]
    out = scores.copy()
    out["ml_risk_score"], out["ml_risk_level"] = scores["risk_score"], scores["risk_level"]
    url = scores["protocol_url"].where(scores["protocol_url"].notna(), scores["source_url"])
    explanations, level, score = {}, [], []
    for lot, res, u in zip(lots, results, url):
        # A level is given only with a confirmed full bid book (the team's eligibility rule) or when a
        # critical check fired; otherwise insufficient_data, but fired checks are still listed.
        enough = lot["complete"] or bool(res["critical"])
        level.append(res["level"] if enough else "insufficient_data")
        score.append(float(res["score"]) if enough else np.nan)
        explanations[res["lot_id"]] = [
            dict(feature=f["id"], check=f["id"], value=f["evidence"] or None, contribution=f["points"],
                 critical=f["critical"], law=f["law"], title=f["title_ru"], title_uz=f["title_uz"],
                 text=f"{f['id']} · {f['title_ru']}. {f['reason']} ({f['law']}) {u}", source_url=u)
            for f in res["fired"]]  # fired checks are shown even when the level is insufficient_data
        # Keep the coalition model's evidence (group id, SHAP) on the C3 reason it now feeds.
        ml = next((e for e in (legacy or {}).get(res["lot_id"], []) if e.get("feature") == "coalition_score"), None)
        for e in explanations[res["lot_id"]]:
            if e["check"] == "C3" and ml:
                e.update({k: ml[k] for k in ("group_id", "ml", "ml_contribution_to_risk") if k in ml})
    out["risk_score"], out["risk_level"] = score, level
    out["partial_score"] = [float(r["score"]) for r in results]
    out["checks_fired"] = [",".join(f["id"] for f in r["fired"]) for r in results]
    out["checks_computed"] = [len(r["computed"]) for r in results]
    out["checks_critical"] = [",".join(r["critical"]) for r in results]
    for g in rules.GROUP_CAPS:
        out[f"group_{g}"] = [r["groups"][g] for r in results]
    out["top_reasons"] = [" | ".join(e["text"] for e in explanations[t][:5]) or
                          (f"Проверок сработало 0 из {c}. {u}" if s == s else
                           f"Недостаточно данных: посчитано {c} из 21 проверок. {u}")
                          for t, c, s, u in zip(out.tender_id, out.checks_computed, out.risk_score, url)]
    return out, explanations
