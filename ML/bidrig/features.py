"""Auction screens and strictly prior, day-batched participation history."""
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from itertools import combinations, groupby
import re

import numpy as np
import pandas as pd

AFFILIATIONS = ("director", "address", "phone")
FEATURES = [
    "bid_cv", "bid_kurtosis", "bid_skewness", "bid_spread", "relative_distance", "rd_available",
    "winning_price_ratio", "price_estimate_available", "first_second_gap", "n_bidders",
    "shared_director_share", "shared_address_share", "shared_phone_share", "affiliated_share",
    "submission_span_minutes", "min_submission_gap_minutes", "winner_prior_win_rate",
    "mean_prior_win_rate", "max_pair_frequency", "chronic_loser_share",
    "market_rotation", "absent_regular_frequency",
]


def affiliation_registry(companies):
    def normalize(value, col):
        if pd.isna(value):
            return ""
        value = " ".join(str(value).casefold().split())
        if value in {"", "-", "—", "нет", "nan", "none", "n/a", "не указан"}:
            return ""
        return re.sub(r"\D", "", value) if col == "phone" else value
    return {row.company_id: tuple(normalize(getattr(row, col), col) for col in AFFILIATIONS)
            for row in companies.itertuples()}


@dataclass(frozen=True)
class Event:
    day: pd.Timestamp
    tender_id: str
    market: tuple
    bidders: tuple
    winner: str


class History:
    def __init__(self):
        self.bids = Counter()
        self.wins = Counter()
        self.pairs = Counter()
        self.market_winners = defaultdict(lambda: deque(maxlen=12))
        self.market_bids = defaultdict(Counter)
        self.market_count = Counter()

    def update(self, e):
        self.bids.update(e.bidders)
        self.wins[e.winner] += 1
        self.pairs.update(combinations(e.bidders, 2))
        if all(e.market):
            self.market_bids[e.market].update(e.bidders)
            self.market_count[e.market] += 1

    def record_day_winners(self, daily):
        markets = defaultdict(list)
        for e in daily:
            if all(e.market):
                markets[e.market].append(e.winner)
        # Exclude ambiguous ordering of multiple awards in the same market/day.
        for key, winners in markets.items():
            self.market_winners[key].append(winners[0] if len(winners) == 1 else None)

    def screens(self, e):
        # Shrink sparse win rates towards one win in five participations.
        rates = [(self.wins[b] + 1) / (self.bids[b] + 5) for b in e.bidders]
        pair_freq = [self.pairs[a, b] / (self.bids[a] + self.bids[b] - self.pairs[a, b] + 5)
                     for a, b in combinations(e.bidders, 2)]
        past = list(self.market_winners[e.market])
        sequence = past + [e.winner]
        triples = [(a, b, c) for a, b, c in zip(sequence, sequence[1:], sequence[2:])
                   if a and b and c]
        rotation = sum(a == c and a != b for a, b, c in triples) / (len(triples) + 2)
        market_n = self.market_count[e.market]
        absent = max((count for bidder, count in self.market_bids[e.market].items()
                      if bidder not in e.bidders), default=0) / (market_n + 5)
        return {
            "winner_prior_win_rate": (self.wins[e.winner] + 1) / (self.bids[e.winner] + 5),
            "mean_prior_win_rate": np.mean(rates), "max_pair_frequency": max(pair_freq, default=0),
            "chronic_loser_share": np.mean([self.bids[b] >= 6 and self.wins[b] / self.bids[b] <= .08
                                             for b in e.bidders]),
            "market_rotation": rotation, "absent_regular_frequency": absent,
        }


def auction_screens(bids, meta, registry):
    amounts = bids.bid_amount.to_numpy(dtype=float)
    ordered = np.sort(amounts)
    winner = bids.loc[bids.is_winner.eq(1)].iloc[0]
    n = len(bids)
    centered = amounts / amounts.mean() - 1
    sigma = np.sqrt(np.mean(centered ** 2))
    z = centered / sigma if sigma > 1e-12 else np.zeros(n)
    losers = amounts[bids.is_winner.to_numpy() == 0]
    loser_sd = np.std(losers, ddof=1) if len(losers) >= 2 else 0
    gap = ordered[1] - ordered[0] if n >= 2 else 0
    rd_ok = loser_sd > ordered[0] * 1e-12
    times = bids.submit_time.sort_values()
    minimum = times.diff().min()
    profiles = [registry.get(b, ("", "", "")) for b in bids.bidder_id]
    linked = np.zeros((n, 3), dtype=bool)
    for k in range(3):
        counts = Counter(profile[k] for profile in profiles if profile[k])
        linked[:, k] = [counts[p[k]] > 1 for p in profiles]
    estimate = meta.get("estimated_price", 0)
    values = {
        "bid_cv": amounts.std(ddof=1) / amounts.mean() if n > 1 else 0,
        "bid_kurtosis": np.mean(z ** 4) - 3 if n >= 4 and sigma > 1e-12 else 0,
        "bid_skewness": np.mean(z ** 3) if n >= 3 else 0,
        "bid_spread": (ordered[-1] - ordered[0]) / ordered[0],
        "relative_distance": gap / loser_sd if rd_ok else 0, "rd_available": int(rd_ok),
        "winning_price_ratio": winner.bid_amount / estimate if estimate else 1.0,
        "price_estimate_available": int(bool(estimate)),
        "first_second_gap": gap / ordered[0], "n_bidders": n,
        "affiliated_share": linked.any(axis=1).mean(),
        "submission_span_minutes": (times.iloc[-1] - times.iloc[0]).total_seconds() / 60,
        "min_submission_gap_minutes": minimum.total_seconds() / 60 if n >= 2 else 0,
    }
    values.update({f"shared_{key}_share": linked[:, i].mean() for i, key in enumerate(AFFILIATIONS)})
    return values


def feature_table(bids, tenders, companies, history=()):
    """Inputs normalized by io. Return features indexed by ID and compact unlabeled events."""
    meta = tenders.fillna("").set_index("tender_id").to_dict("index")
    registry = affiliation_registry(companies)
    rows, events = {}, []
    for tid, group in bids.groupby("tender_id", sort=False):
        item = meta[tid]
        market = (item.get("procuring_entity", ""), item.get("category", ""))
        winner = group.loc[group.is_winner.eq(1), "bidder_id"].iat[0]
        events.append(Event(group.submit_time.max().normalize(), tid, market,
                            tuple(sorted(group.bidder_id)), winner))
        rows[tid] = auction_screens(group, item, registry)
    timeline = [e for e in history if e.tender_id not in rows]
    timeline.extend(events)
    state = History()
    for _, daily in groupby(sorted(timeline, key=lambda e: (e.day, e.tender_id)), key=lambda e: e.day):
        daily = list(daily)
        for e in daily:
            if e.tender_id in rows:
                rows[e.tender_id].update(state.screens(e))
        for e in daily:
            state.update(e)
        state.record_day_winners(daily)
    table = pd.DataFrame.from_dict(rows, orient="index").rename_axis("tender_id")
    return table[FEATURES].sort_index(), events

