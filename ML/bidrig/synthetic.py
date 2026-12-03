"""Synthetic demo set (data/synthetic, every row is_synthetic=true) -> lots for the 18 checks -> artifacts.

    python -m bidrig.pipeline                       # default: data/synthetic -> artifacts_synthetic/
    python -m bidrig.pipeline --source real         # downloaded open data -> artifacts_real/

All firms, people and lots are made up (tax IDs 9xxxxxxxx, buyers 8xxxxxxxx, lots SYN-xxxxxx); personal
fields (PINFL, phones, e-mail, IP, devices) are stored only as hashes. Unlike the open data, the set has
the Committee-side tables too (owners, commission, documents, market prices, financials, subcontracts,
operator answers), so all 18 checks are computed. answer_key.csv says what must and must not fire.
"""
from __future__ import annotations

import datetime as dt
from collections import defaultdict
from pathlib import Path

import pandas as pd

from . import rules, uzbrias

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "synthetic"
TABLES = ["companies", "company_persons", "customers", "tenders", "bids", "commission_members", "bid_documents",
          "requirements", "market_prices", "okved_map", "financials", "tax_risk", "contracts", "amendments",
          "subcontracts", "contacts", "inspector_decisions"]


def _d(x):
    return dt.date.fromisoformat(x) if isinstance(x, str) and x else None


def load_tables(data=DATA):
    data = Path(data)
    return {n: pd.read_csv(data / f"{n}.csv", dtype=str, keep_default_na=False) for n in TABLES}


def frames(t):
    """The synthetic tables in the shape of the real tenders.csv / bids.csv (uzbrias.TENDER_COLS / BID_COLS)."""
    names = dict(zip(t["companies"].company_stir, t["companies"].company_name))
    buyers = dict(zip(t["customers"].customer_stir, t["customers"].customer_name))
    c = t["contracts"].set_index("tender_id")
    am = t["amendments"].assign(n=lambda x: x.amendment_no.astype(int)).sort_values(["contract_id", "n"])
    last_price = am[am.new_price_uzs != ""].groupby("contract_id").new_price_uzs.last()
    n_am = am.groupby("contract_id").size()
    ext = am[am.new_deadline != ""].groupby("contract_id").size()
    T = t["tenders"].copy()
    cid = T.tender_id.map(c.contract_id)
    tenders = pd.DataFrame({
        "tender_id": T.tender_id, "lot_number": T.tender_id, "title": T.title,
        "customer_name": T.customer_stir.map(buyers), "customer_stir": T.customer_stir, "region": T.region,
        "category": T.category, "object_type": T.category, "published_date": T.published_date,
        "bid_deadline": T.bid_deadline, "award_date": T.award_date,
        "starting_price_uzs": T.starting_price_uzs.astype(float), "winning_price_uzs": T.winning_price_uzs.astype(float),
        "winner_stir": T.winner_stir, "portal_bidders": T.portal_bidders.astype(int), "bid_coverage": "complete",
        "contract_price_final": cid.map(last_price).fillna(T.tender_id.map(c.price_uzs)).astype(float),
        "n_agreements": cid.map(n_am).fillna(0).astype(int), "term_extended": cid.map(ext).fillna(0) > 0,
        "source_url": None, "method": T.method, "contract_id": cid,
    })
    B = t["bids"]
    bids = pd.DataFrame({
        "tender_id": B.tender_id, "company_stir": B.company_stir, "company_name": B.company_stir.map(names),
        "bid_price_uzs": B.bid_price_uzs.astype(float), "total_score": None,
        "is_winner": B.is_winner == "true", "is_reserve": B.is_reserve == "true",
        "is_disqualified": B.is_disqualified == "true", "submitted_at": B.submitted_at,
    })
    return tenders, bids


def to_lots(t, tenders, bids):
    # plain dicts, built once: row access through pandas .loc per lot made this the slowest step on big sets
    co = t["companies"].set_index("company_stir").to_dict("index")
    people = defaultdict(list)          # firm -> [(person, from, to)] founders and directors
    by_person = defaultdict(set)
    for r in t["company_persons"].itertuples():
        if r.role in ("founder", "director"):
            people[r.company_stir].append((r.person_hash, _d(r.date_from), _d(r.date_to)))
            by_person[r.person_hash].add(r.company_stir)
    commission = t["commission_members"].groupby("tender_id").member_hash.agg(set).to_dict()
    docs = defaultdict(lambda: defaultdict(list))
    for r in t["bid_documents"].itertuples():
        docs[r.tender_id][r.company_stir].append((r.file_author, r.text_simhash))
    ips = t["bids"].groupby(["tender_id", "company_stir"]).ip_hash.agg(list).to_dict()
    tailored = dict(zip(t["requirements"].tender_id, t["requirements"].is_tailored == "true"))
    market = {(r.category, r.region, r.unit, r.date): float(r.price_uzs_per_unit) for r in t["market_prices"].itertuples()}
    okved = t["okved_map"].groupby("category").allowed_okved_prefix.agg(list).to_dict()
    fin = {(r.company_stir, int(r.year)): float(r.revenue_uzs) + float(r.extra_financing_uzs)
           for r in t["financials"].itertuples()}
    contracts = t["contracts"]
    by_winner = defaultdict(list)
    for r in contracts.itertuples():
        by_winner[r.winner_stir].append(r)
    subs = t["subcontracts"].groupby("contract_id").subcontractor_stir.agg(list).to_dict()
    comms = [{"a": r.stir_a, "b": r.stir_b, "from": r.period_from, "to": r.period_to,
              "n": int(r.n_calls) + int(r.n_messages)} for r in t["contacts"].itertuples()]
    raw = t["tenders"].set_index("tender_id").to_dict("index")
    books = defaultdict(list)
    for b in bids.to_dict("records"):
        books[b["tender_id"]].append(b)

    lots = []
    for r in tenders.to_dict("records"):
        tid, w = r["tender_id"], r["winner_stir"]
        x = raw[tid]
        pub, aw = _d(r["published_date"]), _d(r["award_date"])
        book = books.get(tid)
        firms = list(dict.fromkeys(b["company_stir"] for b in book)) if book else []

        def persons_at(f):
            return {h for h, a, b in people[f] if (a is None or a <= aw) and (b is None or b >= pub)}

        linked = {w} | {f for h, *_ in people[w] for f in by_person[h]}
        load = sum(max(0.0, float(c.price_uzs) - float(c.paid_uzs)) for c in by_winner[w]
                   if c.tender_id != tid and _d(c.signed_date) < aw
                   and (not c.actual_end_date or _d(c.actual_end_date) > aw))
        mp = market.get((x["category"], x["region"], x["unit"], pub.replace(day=1).isoformat()))
        flags = {"A4": tailored[tid]} if tid in tailored else {}
        pair = [c for c in comms if c["a"] in firms and c["b"] in firms and c["a"] != c["b"]]
        lots.append({
            "lot_id": tid, "source": "synthetic", "method": r["method"], "buyer_id": r["customer_stir"],
            "winner_id": w, "category": r["category"], "subject": r["title"],
            "start_price": r["starting_price_uzs"], "win_price": r["winning_price_uzs"],
            "contract_price": r["winning_price_uzs"], "n_bidders": r["portal_bidders"],
            "published": r["published_date"], "bid_deadline": r["bid_deadline"], "award_date": r["award_date"],
            "contract_price_final": r["contract_price_final"], "n_agreements": r["n_agreements"],
            "term_extended": bool(r["term_extended"]),
            "winner_registered": co[w]["registration_date"], "winner_charter_capital": co[w]["charter_capital_uzs"],
            "winner_activity_matches": any(co[w]["okved"].startswith(p) for p in okved.get(r["category"], [])),
            "winner_capacity": fin.get((w, aw.year - 1), 0.0), "winner_open_load": load, "winner_linked": linked,
            "market_price": mp * float(x["volume"]) if mp else None,
            "persons": {f: persons_at(f) for f in firms}, "commission": commission.get(tid, set()),
            "contacts": {f: {"telefon": co[f]["phone_hash"], "e-mail": co[f]["email_hash"],
                             "manzil": co[f]["address"], "IP": ips.get((tid, f), [])} for f in firms},
            "documents": {f: docs[tid].get(f, []) for f in firms},
            "subcontractors": subs.get(r["contract_id"], []),
            "communications": pair or None,
            "flags": flags,
            "bids": [
                {"bidder_id": b["company_stir"], "price": b["bid_price_uzs"], "is_winner": bool(b["is_winner"]),
                 "is_disqualified": bool(b["is_disqualified"]), "submitted_at": b["submitted_at"]}
                for b in book or ()],
        })
    return lots


def inputs(data=DATA):
    t = load_tables(data)
    tenders, bids = frames(t)
    lots = to_lots(t, tenders, bids)
    risky = defaultdict(list)
    for r in t["tax_risk"].itertuples():
        risky[r.company_stir].append((r.listed_from, r.listed_to or None))
    decisions = [(r.company_stir, r.decision_date) for r in t["inspector_decisions"].itertuples()
                 if r.decision == "confirmed"]
    return t, tenders, bids, lots, dict(risky), decisions


def build(out="ML/artifacts_synthetic", data=DATA, metrics_extra=None, model=None):
    t, tenders, bids, lots, risky, decisions = inputs(data)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    tenders.to_csv(out / "tenders.csv", index=False)   # the same tables in the real-data shape (for the API)
    bids.to_csv(out / "bids.csv", index=False)
    t["companies"].to_csv(out / "companies.csv", index=False)
    return uzbrias.write_artifacts(
        out, tenders, bids, lots, risky=risky, decisions=decisions, metrics_extra=metrics_extra, model=model,
        dataset="synthetic", source="Синтетический демо-набор UzBrias v1 (data/synthetic): все данные выдуманы",
        registers={"tax_risk": True, "company_cards": len(t["companies"]), "commission": True, "documents": True,
                   "market_prices": True, "financials": True, "subcontracts": True, "communications": True})


def answer_key_errors(results_by_lot, data=DATA):
    """Compare scored lots with answer_key.csv (tender rows: during score, contract rows: after score)."""
    t = load_tables(data)
    key = pd.read_csv(Path(data) / "answer_key.csv", dtype=str, keep_default_na=False)
    by_contract = dict(zip(t["contracts"].contract_id, t["contracts"].tender_id))
    errs = []
    for a in key.itertuples():
        if a.entity_type not in ("tender", "contract"):
            continue
        tid = a.entity_id if a.entity_type == "tender" else by_contract[a.entity_id]
        phase = rules.DURING if a.entity_type == "tender" else rules.AFTER
        res = results_by_lot[tid][phase]
        got = {f["id"]: f["points"] for f in res["fired"]}
        exp = {x for x in a.expected_fired.split(";") if x}
        bad = {x for x in a.expected_not_fired.split(";") if x}
        if not exp <= set(got):
            errs.append(f"{a.scenario_id} {a.entity_id}: not fired {sorted(exp - set(got))}, fired {sorted(got)}")
        if bad & set(got):
            errs.append(f"{a.scenario_id} {a.entity_id}: trap fired {sorted(bad & set(got))}")
        for part in a.note.replace(",", ";").split(";"):
            part = part.strip()
            if part[:3] in ("D1=", "D8=") and got.get(part[:2]) != int(part[3]):
                errs.append(f"{a.scenario_id} {a.entity_id}: {part[:2]} gives {got.get(part[:2])}, expected {part[3]}")
    return errs
