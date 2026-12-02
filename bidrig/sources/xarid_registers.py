"""Download the two public registers used by checks D3 and D4 (xarid.uzex.uz).

    python -m bidrig.sources.xarid_registers

D3: register of unscrupulous executors (Procurement Law, Art. 48): firm tax ID + ban start/end.
D4: tax-risk vendor list: firm tax ID + date added.
Only tax IDs and dates are stored (no names of people). Output: data/external/*.jsonl (not in git).
"""
import json
import time

from . import EXTERNAL, call

XT = "https://xarid-api-trade.uzex.uz"
ORIGIN = "https://xarid.uzex.uz"


def _pages(url, page):
    start = 1
    while True:
        rows = call(url, {"from": start, "to": start + page - 1}, origin=ORIGIN)
        if not rows:
            return
        yield from rows
        total = rows[0].get("total_count")
        if total is None or start + page - 1 >= total:
            return
        start += page
        time.sleep(1.0)


def _write(name, rows):
    EXTERNAL.mkdir(parents=True, exist_ok=True)
    path = EXTERNAL / f"{name}.jsonl"
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return path


def main():
    dishonest = [{"inn": str(r["resident_inn"]), "start": (r.get("date_becoming_dishonest") or "")[:10] or None,
                  "end": (r.get("date_ending_dishonest") or "")[:10] or None}
                 for r in _pages(f"{XT}/Lib/GetDishonestSuppliers", 500) if r.get("resident_inn")]
    print("dishonest suppliers:", len(dishonest), "->", _write("dishonest_suppliers", dishonest))
    seen, risky = set(), []
    for r in _pages(f"{XT}/Lib/GetRiskyVendors", 2000):
        if r.get("inn") and r["inn"] not in seen:
            seen.add(r["inn"])
            risky.append({"inn": str(r["inn"]), "added": (r.get("becoming_date") or "")[:10] or None})
    print("tax-risk vendors:", len(risky), "->", _write("risky_vendors", risky))


if __name__ == "__main__":
    main()
