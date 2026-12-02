"""Score the bigger Shaffof download (bidrig.sources.shaffof_results) with scoreboard v1.1.

    python -m bidrig.score_external

Reads data/external/shaffof/{tenders,bids}.csv, writes data/external/shaffof/scores_v11.csv and
prints how often every check fires. Outputs stay in data/external (not in git): they hold real tax IDs.
"""
import json

import pandas as pd

from . import rules
from .real import discount_limit
from .scoreboard import load_registers
from .sources.shaffof_results import OUT


def lots_from(tenders, bids):
    books = {t: b for t, b in bids.groupby("tender_id", sort=False)}
    lots = []
    for r in tenders.itertuples(index=False):
        book = books.get(r.tender_id)
        lot = {"lot_id": r.tender_id, "source": "shaffof", "method": "construction", "buyer_id": r.customer_stir,
               "category": f"{r.category}|{r.lot_type}", "subject": r.title, "start_price": r.starting_price_uzs,
               "published": r.published_date, "bid_deadline": r.bid_deadline, "award_date": r.award_date,
               "n_bidders": r.portal_bidders}
        if pd.notna(r.winner_stir):
            lot.update(winner_id=str(r.winner_stir), win_price=r.winning_price_uzs)
        if book is not None and len(book):
            lot["bids"] = [{"bidder_id": str(b.company_stir), "price": b.bid_price_uzs, "is_winner": b.is_winner,
                            "is_reserve": b.is_reserve, "is_disqualified": b.is_disqualified}
                           for b in book.itertuples()]
            admitted = book[~book.is_disqualified]
            # Price floor: on tender.mc.uz most bids sit exactly on a legal discount step (5/10/15/20% below the
            # start, Resolution 46, appendix 2), so identical bids there are the market norm, not a pattern.
            # The step actually used is read from the lowest bid; the 2026 table is the fallback.
            low = admitted.bid_price_uzs.min() / r.starting_price_uzs if r.starting_price_uzs else None
            limit = next((d for d in (.05, .10, .15, .20) if low is not None and abs(low - (1 - d)) < 1e-4), None)
            if limit is None:
                limit = discount_limit(r.starting_price_uzs, r.published_date)
            if limit is not None and pd.notna(limit):
                lot["floor_price"] = r.starting_price_uzs * (1 - limit)
            winner = admitted[admitted.is_winner]
            if len(winner) == 1 and winner.bid_price_uzs.iloc[0] <= admitted.bid_price_uzs.min() + .01:
                lot["price_weight"] = 100.0
        lots.append(lot)
    return lots


def main():
    tenders = pd.read_csv(OUT / "tenders.csv", dtype={"tender_id": str, "customer_stir": str, "winner_stir": str})
    bids = pd.read_csv(OUT / "bids.csv", dtype={"tender_id": str, "company_stir": str})
    lots = lots_from(tenders, bids)
    dishonest, risky = load_registers()
    ctx = rules.build_context(lots, dishonest=dishonest, risky=risky)
    res = [rules.score_lot(lot, ctx) for lot in lots]
    out = pd.DataFrame({"tender_id": [r["lot_id"] for r in res], "score": [r["score"] for r in res],
                        "level": [r["level"] for r in res],
                        "checks_fired": [",".join(f["id"] for f in r["fired"]) for r in res],
                        "checks_computed": [len(r["computed"]) for r in res]})
    out.to_csv(OUT / "scores_v11.csv", index=False)
    computed = pd.Series([c for r in res for c in r["computed"]]).value_counts()
    fired = pd.Series([f["id"] for r in res for f in r["fired"]]).value_counts()
    summary = {"lots": len(res), "levels": out.level.value_counts().to_dict(),
               "checks": {c: {"computed": int(computed.get(c, 0)), "fired": int(fired.get(c, 0)),
                              "rate_pct": round(100 * fired.get(c, 0) / computed[c], 1) if computed.get(c) else None}
                          for c in rules.CHECKS}}
    (OUT / "scores_v11_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
