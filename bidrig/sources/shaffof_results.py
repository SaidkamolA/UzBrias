"""All bidders of construction lots on tender.mc.uz (Shaffof Qurilish).

    python -m bidrig.sources.shaffof_results catalog              # lot list, ~250 requests
    python -m bidrig.sources.shaffof_results results --since 2025-12-01 --limit 3000
    python -m bidrig.sources.shaffof_results build                # -> tenders.csv + bids.csv

`POST /api/offeror/tender-result {"tender_id", "unique_name"}` returns every bidder of a finished lot:
tax ID, offer, total score, winner / reserve / disqualified. One cached JSON per lot, so the download
can be stopped and resumed. Everything is written to data/external/ (not in git): it holds firm names.
"""
import argparse
import gzip
import json
import time

import pandas as pd

from . import EXTERNAL, call

API = "https://apisitender.mc.uz/api"
ORIGIN = "https://tender.mc.uz"
OUT = EXTERNAL / "shaffof"
CATALOG = OUT / "catalog.jsonl.gz"
CACHE = OUT / "results"
CARDS = OUT / "cards"

KEEP = ("id", "unique_name", "name", "status", "start_price", "confirmed_date", "placement_term",
        "winner_determined_date", "bidders_count", "winner_id", "reserve_winner_id", "lot_type",
        "financial_source")


def catalog(per_page=500, pause=.5):
    OUT.mkdir(parents=True, exist_ok=True)
    page, n = 1, 0
    with gzip.open(CATALOG, "wt", encoding="utf-8") as f:
        while True:
            res = call(f"{API}/tenders?per_page={per_page}&page={page}", origin=ORIGIN)["result"]
            for r in res["data"]:
                row = {k: r.get(k) for k in KEEP}
                row["customer_inn"] = (r.get("customer") or {}).get("inn")
                row["customer_name"] = (r.get("customer") or {}).get("name")
                row["region"] = (r.get("region") or {}).get("name")
                row["object_type"] = (r.get("object_type") or {}).get("name")
                row["service_type"] = (r.get("service_type") or {}).get("name")
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
                n += 1
            last = res["meta"]["last_page"]
            print(f"catalog page {page}/{last}: {n} lots", flush=True)
            if page >= last:
                return n
            page += 1
            time.sleep(pause)


def _catalog():
    with gzip.open(CATALOG, "rt", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def results(since=None, until=None, limit=None, pause=.3):
    CACHE.mkdir(parents=True, exist_ok=True)
    lots = [r for r in _catalog() if r.get("winner_id") and r.get("winner_determined_date")
            and (since is None or r["winner_determined_date"][:10] >= since)
            and (until is None or r["winner_determined_date"][:10] <= until)]
    lots.sort(key=lambda r: r["winner_determined_date"], reverse=True)
    todo = [r for r in lots if not (CACHE / f"{r['id']}.json").exists()][:limit]
    print(f"{len(lots)} awarded lots in range, {len(todo)} to download", flush=True)
    for i, r in enumerate(todo, 1):
        try:
            res = call(f"{API}/offeror/tender-result", {"tender_id": r["id"], "unique_name": r["unique_name"]},
                       origin=ORIGIN)
            data = (res.get("result") or {}).get("data") or {}
            keep = {"bidders": [{k: b.get(k) for k in ("inn", "name", "offer", "total_score", "is_winner",
                                                         "is_reserve_winner", "is_disqualified", "created_at")}
                                for b in data.get("bidders") or []]}
            (CACHE / f"{r['id']}.json").write_text(json.dumps(keep, ensure_ascii=False), encoding="utf-8")
        except Exception as e:  # keep going; a missing file is retried on the next run
            print(f"lot {r['id']}: {e}", flush=True)
        if i % 100 == 0:
            print(f"{i}/{len(todo)}", flush=True)
        time.sleep(pause)


def _dop(raw):
    """The additional agreement on the card: `dop_contract` is a JSON string such as
    {"contract_number": "292305 доп 1", "contract_expire_date": "01.01.2027", ...}."""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return {}
    return raw if isinstance(raw, dict) else {}


def _card_subset(t):
    """Contract fields for the after-tender score (B3, B5); the rest of the card is not kept.
    `generated_dop_dogovor` is the signed text of the latest additional agreement, its contract_summ is the
    contract total after the agreement (B3). The agreement number "доп N" gives how many there were (B5)."""
    gen = t.get("generated_dop_dogovor") or {}
    doc = t.get("winner_doc") or {}
    dop = _dop(t.get("dop_contract"))
    number = str(dop.get("contract_number") or "")
    n = int(number.rsplit(" ", 1)[-1]) if number.rsplit(" ", 1)[-1].isdigit() else (1 if dop or gen else 0)
    return {"id": t.get("id"), "shartnoma_summa": t.get("shartnoma_summa"),
            "dop_shartnoma_summa": t.get("dop_shartnoma_summa"),
            "agreement_summ": ((gen.get("contract_json") or {}).get("contract_summ") if isinstance(gen, dict) else None),
            "n_agreements": n, "dop_expire": dop.get("contract_expire_date"),
            "winner_offer": doc.get("offer") or (doc.get("price_offer") or {}).get("sum"),
            "end_term_work": t.get("end_term_work"), "new_end_term_work": t.get("new_end_term_work"),
            "contract_signed": t.get("shartnoma_tasdiqlangan_sana"), "v": 2}


def cards(pause=.3):
    """Full lot cards for every lot whose bidder list is cached (B3, B5)."""
    CARDS.mkdir(parents=True, exist_ok=True)
    def stale(p):
        c = CARDS / p.name
        return not c.exists() or json.loads(c.read_text(encoding="utf-8")).get("v") != 2
    todo = [p.stem for p in CACHE.glob("*.json") if stale(p)]
    print(f"{len(todo)} cards to download", flush=True)
    for i, tid in enumerate(todo, 1):
        try:
            res = call(f"{API}/tenders/{tid}", origin=ORIGIN)
            t = res.get("result", {}).get("data") if isinstance(res.get("result"), dict) else res
            t = t or res
            (CARDS / f"{tid}.json").write_text(json.dumps(_card_subset(t), ensure_ascii=False), encoding="utf-8")
        except Exception as e:
            print(f"card {tid}: {e}", flush=True)
        if i % 100 == 0:
            print(f"{i}/{len(todo)}", flush=True)
        time.sleep(pause)


def _extended(card):
    """Term extended: a new end date on the card, or an agreement that moves the end date later."""
    if card.get("new_end_term_work"):
        return True
    exp, end = card.get("dop_expire"), (card.get("end_term_work") or "")[:10]
    if not exp or not end:
        return False
    try:
        d, m, y = str(exp).split(".")
        return f"{y}-{m}-{d}" > end
    except ValueError:
        return False


def _num(v):
    try:
        return float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return None


def build():
    """Write tenders.csv and bids.csv in the schema of Uzbek_BRIAS_Data/data/processed."""
    tenders, bids = [], []
    for r in _catalog():
        path = CACHE / f"{r['id']}.json"
        if not path.exists():
            continue
        book = json.loads(path.read_text(encoding="utf-8"))["bidders"]
        win = [b for b in book if b.get("is_winner") and not b.get("is_disqualified")]
        tid = f"MC-{r['id']}"
        card_path = CARDS / f"{r['id']}.json"
        card = json.loads(card_path.read_text(encoding="utf-8")) if card_path.exists() else {}
        win_price = _num(win[0]["offer"]) if len(win) == 1 else None
        final = _num(card.get("agreement_summ"))
        tenders.append(dict(
            tender_id=tid, lot_number=r["unique_name"], title=r.get("name"), customer_stir=r.get("customer_inn"),
            customer_name=r.get("customer_name"),
            region=r.get("region"), category=r.get("service_type"), object_type=r.get("object_type"),
            lot_type=r.get("lot_type"), starting_price_uzs=_num(r.get("start_price")),
            published_date=(r.get("confirmed_date") or "")[:10] or None,
            bid_deadline=(r.get("placement_term") or "")[:10] or None,
            award_date=(r.get("winner_determined_date") or "")[:10] or None,
            winner_stir=str(win[0]["inn"]) if len(win) == 1 else None,
            winning_price_uzs=win_price,
            # after-tender data from the lot card (None = card not downloaded)
            contract_price_final=final if final else None,
            n_agreements=card.get("n_agreements") if card else None,
            term_extended=(_extended(card) if card else None),
            portal_bidders=len(book), bid_coverage="complete" if book else "empty",
            source_url=f"https://tender.mc.uz/tender-list/tender/{r['id']}/view"))
        for b in book:
            bids.append(dict(tender_id=tid, company_stir=str(b["inn"]), company_name=b.get("name"),
                             bid_price_uzs=_num(b.get("offer")), total_score=_num(b.get("total_score")),
                             is_winner=bool(b.get("is_winner")), is_reserve=bool(b.get("is_reserve_winner")),
                             is_disqualified=bool(b.get("is_disqualified")),
                             submitted_at=b.get("created_at") or None))
    t, b = pd.DataFrame(tenders), pd.DataFrame(bids)
    t.to_csv(OUT / "tenders.csv", index=False)
    b.to_csv(OUT / "bids.csv", index=False)
    print(f"{len(t)} lots, {len(b)} bids -> {OUT}")
    return t, b


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("step", choices=["catalog", "results", "cards", "build"])
    p.add_argument("--since"), p.add_argument("--until")
    p.add_argument("--limit", type=int)
    a = p.parse_args()
    if a.step == "catalog":
        catalog()
    elif a.step == "results":
        results(a.since, a.until, a.limit)
    elif a.step == "cards":
        cards()
    else:
        build()


if __name__ == "__main__":
    main()
