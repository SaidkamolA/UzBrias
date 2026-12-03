"""Shaffof catalog and eligible completed project-design tenders."""
from pathlib import Path

import numpy as np
import pandas as pd

IDS = dict.fromkeys(["tender_id", "lot_number", "customer_stir", "winner_stir", "company_stir",
                     "company_id", "bidder_id", "lot_type"], str)
ALIASES = {"tender_id": "tender_id", "customer_name": "procuring_entity", "published_date": "announce_date",
           "starting_price_uzs": "estimated_price", "winning_price_uzs": "winning_bid",
           "winner_stir": "winner_id", "portal_bidders": "n_bidders"}
BID_ALIASES = {"company_stir": "bidder_id", "bid_price_uzs": "bid_amount", "company_name": "bidder_name"}


def load_real(root="data/Uzbek_BRIAS_Data"):
    p = Path(root) / "data/processed"
    tenders, bids, companies = [pd.read_csv(p / f"{name}.csv", dtype=IDS)
                                 for name in ["tenders", "bids", "companies"]]
    if not tenders.tender_id.is_unique or not companies.company_stir.is_unique:
        raise ValueError("Повтор ID лота или ИНН в справочнике")
    if not bids.tender_id.isin(tenders.tender_id).all() or not bids.company_stir.isin(companies.company_stir).all():
        raise ValueError("Неизвестный лот или ИНН в заявках")
    return tenders, bids, companies


def discount_limit(start, published):
    """Appendix 2 of Resolution 46, prices incl. VAT. Scope is the supplied 2026 cohort."""
    if pd.isna(published) or pd.isna(start) or not ("2026-01-01" <= str(published) < "2027"):
        return np.nan
    base = 440_000 if str(published) >= "2026-09-01" else 412_000
    return (.05, .10, .15, .20)[int(np.searchsorted([300, 1500, 3000], start / base))]


def enrich_bids(tenders, bids, companies):
    if bids.duplicated(["tender_id", "company_stir"]).any():
        raise ValueError("Повтор участника в лоте")
    data = bids.merge(companies[["company_stir", "company_name", "region"]], on="company_stir", how="left",
                      validate="many_to_one").rename(columns={"region": "company_region"})
    cols = ["tender_id", "starting_price_uzs", "published_date", "protocol_url", "cohort"]
    data = data.merge(tenders[cols], on="tender_id", how="left", validate="many_to_one")
    data["discount_limit"] = [discount_limit(r.starting_price_uzs, r.published_date)
                              if r.cohort == "catalog_2026" else np.nan for r in data.itertuples()]
    data["floor_price_uzs"] = data.starting_price_uzs * (1 - data.discount_limit)
    data["bid_to_floor"] = data.bid_price_uzs / data.floor_price_uzs
    for original, alias in BID_ALIASES.items():
        data[alias] = data[original]
    return data


def eligible_ids(tenders, bids):
    """A coverage flag alone cannot license a price score for a partial uploaded book."""
    subset = tenders[tenders.cohort.eq("catalog_2026") & tenders.bid_coverage.eq("complete")]
    by_id = {tid: rows for tid, rows in bids.groupby("tender_id", sort=False)}
    result = []
    for t in subset.itertuples():
        b = by_id.get(t.tender_id)
        if b is None or len(b) != t.portal_bidders or b.company_stir.isna().any():
            continue
        if not np.isfinite(b.bid_to_floor).all() or b.bid_to_floor.le(0).any():
            continue
        winners = b[b.is_winner]
        if (len(winners) == 1 and not winners.is_disqualified.iloc[0]
                and winners.company_stir.iloc[0] == t.winner_stir
                and np.isclose(winners.bid_amount.iloc[0], t.winning_price_uzs, rtol=0, atol=.01)):
            result.append(t.tender_id)
    return result
