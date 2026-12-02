"""Smoke test of the API on whatever artifacts are built (python -m app.smoke_test).

Works with the real downloaded data and with an empty start. The Streamlit dashboard is not checked:
the web app (web/) is the main interface.
"""
from __future__ import annotations

import sys

from fastapi.testclient import TestClient

FAILED: list[str] = []


def check(name: str, ok: bool, info: str = "") -> None:
    print(f"[{'OK' if ok else 'FAIL'}] {name}" + (f" — {info}" if info else ""))
    if not ok:
        FAILED.append(name)


def main() -> int:
    from app.api import app

    c = TestClient(app)
    h = c.get("/health").json()
    check("GET /health", h.get("status") in ("ok", "no_artifacts"), str(h))
    if h.get("status") != "ok":
        print("Artifacts not built: python -m bidrig.pipeline")
        return 1
    j = c.get("/tenders", params={"limit": 10_000, "include_insufficient": True}).json()
    items = j["items"]
    check("GET /tenders", j["total"] == h["n_tenders"], f"total={j['total']}")
    check("two scores 0..100 on every lot",
          all(0 <= (i.get("score_during") or 0) <= 100 and 0 <= (i.get("score_after") or 0) <= 100 for i in items))
    scores = [i.get("risk_score") or 0 for i in items]
    check("ranked by score", scores == sorted(scores, reverse=True))
    if items:
        tid = items[0]["tender_id"]
        d = c.get(f"/tenders/{tid}").json()
        check(f"GET /tenders/{tid}: 18 checks", len(d.get("checks", [])) == 18,
              f"during={d.get('score_during')} after={d.get('score_after')}")
        check(f"GET /tenders/{tid}: bids", isinstance(d.get("bids"), list))
    check("GET /tenders/<unknown> -> 404", c.get("/tenders/__nope__").status_code == 404)
    cov = c.get("/coverage").json()
    check("GET /coverage", cov.get("n_catalog") == h["n_tenders"], f"n_catalog={cov.get('n_catalog')}")
    check("GET /metrics: checks table", "checks" in c.get("/metrics").json().get("uzbekistan", {}))
    check("GET /groups", c.get("/groups", params={"limit": 5}).status_code == 200)
    comp = c.get("/companies", params={"limit": 5})
    check("GET /companies", comp.status_code == 200)
    if comp.status_code == 200 and comp.json().get("items"):
        cid = comp.json()["items"][0]["company_id"]
        check(f"GET /companies/{cid}", c.get(f"/companies/{cid}").status_code == 200)
    r = c.post("/score", json={"bids": [
        {"tender_id": "X", "bidder_id": "1", "bid_amount": 10, "is_winner": True, "submitted_at": "2026-11-01 10:00:00"},
        {"tender_id": "X", "bidder_id": "2", "bid_amount": 11, "submitted_at": "2026-11-01 10:02:00"}]})
    check("POST /score", r.status_code == 200 and r.json()["items"][0]["score_during"] == 14, str(r.json())[:200])
    check("GET /openapi.json", c.get("/openapi.json").status_code == 200)
    print(f"\n{'FAILED: ' + ', '.join(FAILED) if FAILED else 'all OK'}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
