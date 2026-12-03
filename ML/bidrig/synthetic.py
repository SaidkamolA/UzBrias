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
import json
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
    try:
        return dt.date.fromisoformat(x[:10]) if isinstance(x, str) and x else None
    except ValueError:
        return None


def _f(x, default=None):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return default
    return default if v != v else v


def load_tables(data=DATA, mapping=None, report=None):
    """The 17 tables of the contract, read and normalized by bidrig.normalize (any missing table comes empty)."""
    from . import normalize
    tables, rep = normalize.load(Path(data), mapping)
    if report is not None:
        report.update(rep)
    return tables


def frames(t):
    """The synthetic tables in the shape of the real tenders.csv / bids.csv (uzbrias.TENDER_COLS / BID_COLS)."""
    names = dict(zip(t["companies"].company_stir, t["companies"].company_name))
    buyers = dict(zip(t["customers"].customer_stir, t["customers"].customer_name))
    co = t["contracts"]
    c = co[co.tender_id.ne("")].drop_duplicates("tender_id").set_index("tender_id")
    am = (t["amendments"].assign(n=lambda x: pd.to_numeric(x.amendment_no, errors="coerce").fillna(0))
          .sort_values(["contract_id", "n", "date"]))
    last_price = am[am.new_price_uzs != ""].groupby("contract_id").new_price_uzs.last()
    n_am = am.groupby("contract_id").size()
    ext = am[am.new_deadline != ""].groupby("contract_id").size()
    T = t["tenders"].copy()
    num = lambda s: pd.to_numeric(s, errors="coerce")   # noqa: E731  "" -> NaN (the check reports "not computed")
    cid = T.tender_id.map(c.contract_id).replace("", None)
    has_contract = cid.notna()
    T = T.assign(winner_stir=T.winner_stir.replace("", None), award_date=T.award_date.replace("", None))
    tenders = pd.DataFrame({
        "tender_id": T.tender_id, "lot_number": T.tender_id, "title": T.title,
        "customer_name": T.customer_stir.map(buyers), "customer_stir": T.customer_stir.replace("", None),
        "region": T.region, "category": T.category, "object_type": T.category,
        "published_date": T.published_date.replace("", None), "bid_deadline": T.bid_deadline.replace("", None),
        "award_date": T.award_date,
        "starting_price_uzs": num(T.starting_price_uzs), "winning_price_uzs": num(T.winning_price_uzs),
        "winner_stir": T.winner_stir, "portal_bidders": num(T.portal_bidders),
        "bid_coverage": "complete",
        # after-tender inputs exist only for lots with a contract; without one B3/B5 stay "not computed"
        "contract_price_final": num(cid.map(last_price)).fillna(num(T.tender_id.map(c.price_uzs))),
        "n_agreements": cid.map(n_am).fillna(0).astype(int).where(has_contract, None),
        "term_extended": (cid.map(ext).fillna(0) > 0).where(has_contract, None),
        "source_url": None, "method": T.method, "contract_id": cid,
    })
    B = t["bids"]
    bids = pd.DataFrame({
        "tender_id": B.tender_id, "company_stir": B.company_stir, "company_name": B.company_stir.map(names),
        "bid_price_uzs": num(B.bid_price_uzs), "total_score": None,
        "is_winner": B.is_winner == "true", "is_reserve": B.is_reserve == "true",
        "is_disqualified": B.is_disqualified == "true", "submitted_at": B.submitted_at.replace("", None),
    })
    return tenders, bids


def to_lots(t, tenders, bids):
    """Lots for bidrig.rules. A table that is missing (empty) leaves its checks "not computed": never "clear"."""
    has = {n: len(t[n]) > 0 for n in t}
    co = t["companies"].drop_duplicates("company_stir").set_index("company_stir").to_dict("index")
    people = defaultdict(list)          # firm -> [(person, from, to)] founders and directors
    by_person = defaultdict(set)
    for r in t["company_persons"].itertuples():
        if r.role in ("founder", "director") and r.person_hash:
            people[r.company_stir].append((r.person_hash, _d(r.date_from), _d(r.date_to)))
            by_person[r.person_hash].add(r.company_stir)
    commission = t["commission_members"][t["commission_members"].member_hash.ne("")] \
        .groupby("tender_id").member_hash.agg(set).to_dict()
    docs = defaultdict(lambda: defaultdict(list))
    for r in t["bid_documents"].itertuples():
        docs[r.tender_id][r.company_stir].append((r.file_author, r.text_simhash))
    ipb = t["bids"][t["bids"].ip_hash.ne("")]
    ips = ipb.groupby(["tender_id", "company_stir"]).ip_hash.agg(list).to_dict()
    req = t["requirements"][t["requirements"].is_tailored.isin(["true", "false"])]
    tailored = dict(zip(req.tender_id, req.is_tailored == "true"))
    market = {(r.category, r.region, r.unit, r.date[:7]): _f(r.price_uzs_per_unit) for r in t["market_prices"].itertuples()
              if _f(r.price_uzs_per_unit)}
    okm = t["okved_map"][t["okved_map"].allowed_okved_prefix.ne("")]
    okved = okm.groupby("category").allowed_okved_prefix.agg(list).to_dict()
    # a report with an empty revenue is unknown (D7 "not computed"), unlike no report at all (revenue 0, README)
    fin = {(r.company_stir, int(_f(r.year))): (None if _f(r.revenue_uzs) is None
                                               else _f(r.revenue_uzs) + _f(r.extra_financing_uzs, 0.0))
           for r in t["financials"].itertuples() if _f(r.year) is not None}
    by_winner = defaultdict(list)
    for r in t["contracts"].itertuples():
        price, paid = _f(r.price_uzs), _f(r.paid_uzs)
        if r.winner_stir and price is not None and paid is not None:   # unknown payments never add load
            by_winner[r.winner_stir].append((r.tender_id, _d(r.signed_date), _d(r.actual_end_date), price, paid))
    subs = t["subcontracts"].groupby("contract_id").subcontractor_stir.agg(list).to_dict()
    comms_by_firm = defaultdict(list)
    for r in t["contacts"].itertuples():
        if r.stir_a and r.stir_b and r.stir_a != r.stir_b:
            c = {"a": r.stir_a, "b": r.stir_b, "from": r.period_from, "to": r.period_to,
                 "n": _f(r.n_calls, 0.0) + _f(r.n_messages, 0.0)}
            comms_by_firm[r.stir_a].append(c)
    raw = t["tenders"].drop_duplicates("tender_id").set_index("tender_id")[["unit", "volume"]].to_dict("index")
    books = defaultdict(list)   # plain records: a pandas group per lot costs seconds per 10k lots
    for b in bids[["tender_id", "company_stir", "bid_price_uzs", "is_winner", "is_disqualified",
                   "submitted_at"]].to_dict("records"):
        books[b["tender_id"]].append(b)

    def firm(f, col):
        v = (co.get(f) or {}).get(col)
        return v if v else None

    lots = []
    for r in tenders.to_dict("records"):
        tid, w = r["tender_id"], r["winner_stir"]
        x = raw.get(tid, {})
        pub, aw = _d(r["published_date"]), _d(r["award_date"])
        book = books.get(tid)
        firms = list(dict.fromkeys(b["company_stir"] for b in book)) if book is not None else []
        firmset = set(firms)

        def persons_at(f, pub=pub, aw=aw):
            return {h for h, a, b in people[f] if (a is None or aw is None or a <= aw)
                    and (b is None or pub is None or b >= pub)}

        lot = {
            "lot_id": tid, "source": "synthetic", "method": r["method"], "buyer_id": r["customer_stir"],
            "winner_id": w, "category": r["category"], "subject": r["title"],
            "start_price": r["starting_price_uzs"], "win_price": r["winning_price_uzs"],
            "contract_price": r["winning_price_uzs"], "n_bidders": r["portal_bidders"],
            "published": r["published_date"], "bid_deadline": r["bid_deadline"], "award_date": r["award_date"],
            "contract_price_final": r["contract_price_final"], "n_agreements": r["n_agreements"],
            "term_extended": None if r["term_extended"] is None else bool(r["term_extended"]),
            "flags": {"A4": tailored[tid]} if tid in tailored else {},
            "bids": [] if book is None else [
                {"bidder_id": b["company_stir"], "price": b["bid_price_uzs"], "is_winner": bool(b["is_winner"]),
                 "is_disqualified": bool(b["is_disqualified"]), "submitted_at": b["submitted_at"]}
                for b in book],
        }
        if w:
            lot["winner_registered"] = firm(w, "registration_date")
            lot["winner_charter_capital"] = firm(w, "charter_capital_uzs")
            ok, prefixes = firm(w, "okved"), okved.get(r["category"])
            lot["winner_activity_matches"] = (any(ok.startswith(p) for p in prefixes) if ok and prefixes else None)
            if has["financials"] and aw:
                # the contract (data/synthetic/README): no report for last year -> revenue 0
                lot["winner_capacity"] = fin.get((w, aw.year - 1), 0.0)
            if has["contracts"] and aw:
                lot["winner_open_load"] = sum(
                    max(0.0, price - paid) for ctid, signed, end, price, paid in by_winner[w]
                    if ctid != tid and signed and signed < aw and (end is None or end > aw))
            lot["winner_linked"] = {w} | {f for h, *_ in people[w] for f in by_person[h]}
        unit, volume = x.get("unit"), _f(x.get("volume"))
        mp = market.get((r["category"], r["region"], unit, pub.isoformat()[:7])) if pub and volume else None
        lot["market_price"] = mp * volume if mp else None
        if has["company_persons"]:
            lot["persons"] = {f: persons_at(f) for f in firms if f in people}
        lot["commission"] = commission.get(tid, set())
        contacts = {}
        for f in firms:
            c = {k: firm(f, col) for k, col in (("telefon", "phone_hash"), ("e-mail", "email_hash"), ("manzil", "address"))}
            c = {k: v for k, v in c.items() if v}
            if ips.get((tid, f)):
                c["IP"] = ips[(tid, f)]
            if c:
                contacts[f] = c
        lot["contacts"] = contacts
        if has["bid_documents"]:
            lot["documents"] = {f: docs[tid].get(f, []) for f in firms}
        if has["subcontracts"] and isinstance(r["contract_id"], str) and r["contract_id"]:
            lot["subcontractors"] = subs.get(r["contract_id"], [])
        pair = [c for f in firms for c in comms_by_firm.get(f, []) if c["b"] in firmset]
        lot["communications"] = pair or None
        lots.append(lot)
    return lots


def registers(t):
    """Tax risk list ({firm: [(from, to)]}, None when the table is missing) and confirmed inspector decisions."""
    risky = None
    if len(t["tax_risk"]):
        risky = defaultdict(list)
        for r in t["tax_risk"].itertuples():
            risky[r.company_stir].append((r.listed_from or None, r.listed_to or None))
        risky = dict(risky)
    decisions = [(r.company_stir, r.decision_date) for r in t["inspector_decisions"].itertuples()
                 if r.decision == "confirmed" and r.company_stir and r.decision_date]
    return risky, decisions


def inputs(data=DATA, mapping=None, report=None):
    t = load_tables(data, mapping, report)
    tenders, bids = frames(t)
    lots = to_lots(t, tenders, bids)
    risky, decisions = registers(t)
    return t, tenders, bids, lots, risky, decisions


DATASETS = {
    "synthetic": "Синтетический демо-набор UzBrias v1 (data/synthetic): все данные выдуманы",
    "committee": "Данные Комитета (выгрузка в формате data/synthetic, папка {data})",
}


def build(out="ML/artifacts_synthetic", data=DATA, metrics_extra=None, model=None, dataset="synthetic", mapping=None):
    """dataset: synthetic (the demo set) or committee (a real export in the same 17-table contract)."""
    report = {}
    t, tenders, bids, lots, risky, decisions = inputs(data, mapping, report)
    if dataset != "synthetic":
        for lot in lots:
            lot["source"] = dataset
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    tenders.to_csv(out / "tenders.csv", index=False)   # the same tables in the real-data shape (for the API)
    bids.to_csv(out / "bids.csv", index=False)
    t["companies"].to_csv(out / "companies.csv", index=False)
    if dataset != "synthetic":   # normalized source tables for «Полные данные» of a check (app.check_details)
        (out / "tables").mkdir(exist_ok=True)
        for name, frame in t.items():
            frame.to_csv(out / "tables" / f"{name}.csv", index=False)
    (out / "ingest_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str),
                                            encoding="utf-8")
    present = {n: len(t[n]) > 0 for n in t}
    return uzbrias.write_artifacts(
        out, tenders, bids, lots, risky=risky, decisions=decisions, metrics_extra=metrics_extra, model=model,
        dataset=dataset, source=DATASETS.get(dataset, dataset).format(data=Path(data).name),
        registers={"tax_risk": risky is not None, "company_cards": len(t["companies"]),
                   "commission": present["commission_members"], "documents": present["bid_documents"],
                   "market_prices": present["market_prices"], "financials": present["financials"],
                   "subcontracts": present["subcontracts"], "communications": present["contacts"],
                   "warnings": report.get("warnings", [])})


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
