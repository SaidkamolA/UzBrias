"""CSV contracts and validation shared by training and batch scoring."""
from pathlib import Path

import numpy as np
import pandas as pd

BID_COLUMNS = ["tender_id", "bidder_id", "bid_amount", "is_winner", "submit_time"]
TENDER_COLUMNS = ["tender_id", "procuring_entity", "region", "category", "announce_date",
                  "estimated_price", "n_bidders", "winner_id", "winning_bid"]
COMPANY_COLUMNS = ["company_id", "name", "region", "registration_date", "director", "address", "phone"]
# Illustrative source -> canonical names. Confirm against the actual supplied export.
XARID_EXAMPLE = {
    "tenders": {"lot_id": "tender_id", "customer_name": "procuring_entity",
                "start_price": "estimated_price", "publication_date": "announce_date",
                "winner_inn": "winner_id"},
    "bids": {"lot_id": "tender_id", "supplier_inn": "bidder_id", "offer_price": "bid_amount",
             "submitted_at": "submit_time", "won": "is_winner"},
    "companies": {"inn": "company_id", "company_name": "name", "legal_address": "address"},
}
# Column names from the local Shaffof extract. Date-only submissions still
# require minute-level enrichment before the temporal screens can be scored.
SHAFFOF_PROCESSED = {
    "tenders": {"customer_stir": "procuring_entity", "published_date": "announce_date",
                "starting_price_uzs": "estimated_price", "winner_stir": "winner_id",
                "winning_price_uzs": "winning_bid", "portal_bidders": "n_bidders"},
    "bids": {"company_stir": "bidder_id", "bid_price_uzs": "bid_amount",
             "submitted_date": "submit_time"},
    "companies": {"company_stir": "company_id", "company_name": "name"},
}


def require(frame, cols, table):
    missing = set(cols).difference(frame.columns)
    if missing:
        raise ValueError(f"{table}: отсутствуют колонки {', '.join(sorted(missing))}")
    if frame.columns.duplicated().any() or frame.empty:
        raise ValueError(f"{table}: пустая таблица или повтор названия колонки")


def identifiers(series):
    result = series.astype("string").str.strip()
    if result.isna().any() or result.eq("").any():
        raise ValueError(f"{series.name}: пустой идентификатор")
    return result


def numeric(series, *, binary=False):
    values = pd.to_numeric(series, errors="coerce")
    if not np.isfinite(values.to_numpy(dtype=float)).all():
        raise ValueError(f"{series.name}: ожидаются конечные числа")
    if binary and not values.isin([0, 1]).all():
        raise ValueError(f"{series.name}: допустимы только 0 и 1")
    if not binary and (values <= 0).any():
        raise ValueError(f"{series.name}: ожидаются положительные числа")
    return values


def dates(series):
    parsed = pd.to_datetime(series, format="mixed", utc=True, errors="coerce")
    if parsed.isna().any():
        raise ValueError(f"{series.name}: неверная дата или время")
    return parsed


def clean_bids(frame):
    require(frame, BID_COLUMNS, "bids")
    frame = frame[BID_COLUMNS].copy()
    for col in ["tender_id", "bidder_id"]:
        frame[col] = identifiers(frame[col])
    frame["bid_amount"] = numeric(frame.bid_amount)
    frame["is_winner"] = numeric(frame.is_winner, binary=True).astype(int)
    if not pd.api.types.is_datetime64_any_dtype(frame.submit_time):
        timed = frame.submit_time.astype("string").str.contains(r"[Tt\s]\d{1,2}:\d{2}", na=False)
        if not timed.all():
            raise ValueError("submit_time: нужны дата и время с точностью до минут")
    frame["submit_time"] = dates(frame.submit_time)
    if frame.duplicated(["tender_id", "bidder_id"]).any():
        raise ValueError("bids: повтор участника в тендере")
    if frame.groupby("tender_id").is_winner.sum().ne(1).any():
        raise ValueError("bids: для каждого завершённого лота нужен один победитель")
    return frame


def clean_companies(frame, full=False):
    if frame is None:
        return pd.DataFrame(columns=COMPANY_COLUMNS)
    require(frame, COMPANY_COLUMNS if full else ["company_id"], "companies")
    frame = frame.copy()
    frame["company_id"] = identifiers(frame.company_id)
    if frame.company_id.duplicated().any():
        raise ValueError("companies: повтор company_id")
    if "registration_date" in frame:
        known = frame.registration_date.dropna()
        dates(known[known.astype("string").str.strip().ne("")])
    return frame.reindex(columns=COMPANY_COLUMNS)


def clean_tenders(frame, bids, full=False):
    if frame is None:
        return pd.DataFrame({"tender_id": bids.tender_id.unique()})
    require(frame, TENDER_COLUMNS if full else ["tender_id"], "tenders")
    frame = frame.copy()
    frame["tender_id"] = identifiers(frame.tender_id)
    if frame.tender_id.duplicated().any() or set(frame.tender_id) != set(bids.tender_id):
        raise ValueError("tenders: проверьте уникальность и соответствие tender_id заявкам")
    winners = bids.loc[bids.is_winner.eq(1)].set_index("tender_id").reindex(frame.tender_id)
    if "winner_id" in frame and not np.array_equal(identifiers(frame.winner_id), winners.bidder_id):
        raise ValueError("tenders: winner_id расходится с заявками")
    if "winning_bid" in frame and not np.allclose(numeric(frame.winning_bid), winners.bid_amount, rtol=1e-10):
        raise ValueError("tenders: winning_bid расходится с заявками")
    if "n_bidders" in frame:
        counts = bids.groupby("tender_id").size().reindex(frame.tender_id)
        if not np.array_equal(numeric(frame.n_bidders), counts):
            raise ValueError("tenders: n_bidders расходится с заявками")
    if "estimated_price" in frame:
        frame["estimated_price"] = numeric(frame.estimated_price)
    if "announce_date" in frame:
        announced = dates(frame.announce_date)
        first = bids.groupby("tender_id").submit_time.min().reindex(frame.tender_id)
        if (announced.to_numpy() > first.to_numpy()).any():
            raise ValueError("tenders: заявка подана до объявления")
    if "is_collusive" in frame:
        frame["is_collusive"] = numeric(frame.is_collusive, binary=True).astype(int)
    return frame


def load_data(path="data", mapping=None):
    path = Path(path)
    def read(name):
        raw = pd.read_csv(path / f"{name}.csv", dtype="string", keep_default_na=False)
        return raw.rename(columns=(mapping or {}).get(name, {}))

    bids = clean_bids(read("bids"))
    tenders = clean_tenders(read("tenders"), bids, full=True)
    companies = clean_companies(read("companies"), full=True)
    if set(bids.bidder_id).difference(companies.company_id):
        raise ValueError("companies: отсутствует карточка участника")
    return tenders, bids, companies

