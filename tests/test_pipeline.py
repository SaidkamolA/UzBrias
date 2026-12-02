"""Pipeline on a tiny fixture (fake firms): two 0-100 scores per lot, artifacts the API serves, empty start."""
import json
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from bidrig import uzbrias

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def art(tmp_path_factory):
    reg = tmp_path_factory.mktemp("reg")
    (reg / "risky_vendors.jsonl").write_text(json.dumps({"inn": "300000003"}) + "\n", encoding="utf-8")
    out = tmp_path_factory.mktemp("art")
    uzbrias.build(out, root=FIX / "shaffof", registers=reg)
    return out


def test_scores_on_fixture(art):
    s = pd.read_csv(art / "tender_scores.csv", dtype={"tender_id": str}).set_index("tender_id")
    t5, t6 = s.loc["T-5"], s.loc["T-6"]
    assert t5.checks_during.split(";") == ["A1:8", "C7:6", "D5:6"] and t5.score_during == 20
    assert t5.checks_after == "B3:30;B5:15" and t5.score_after == 45
    assert set(t6.checks_during.split(";")) == {"A3:4", "D4:4"}          # 2 working days, winner on tax list
    assert s.score_during.between(0, 100).all() and s.score_after.between(0, 100).all()
    checks = json.loads((art / "checks.json").read_text(encoding="utf-8"))
    assert len(checks["T-1"]) == 18 and {c["status"] for c in checks["T-1"]} <= {"fired", "clear", "na"}
    m = json.loads((art / "metrics.json").read_text(encoding="utf-8"))["uzbekistan"]
    assert m["n_catalog"] == 6 and m["checks"]["C1"]["computed"] == 0


def test_pairs(art):
    groups = json.loads((art / "cartel_groups.json").read_text(encoding="utf-8"))
    alfa_beta = next(g for g in groups if g["members"] == ["300000001", "300000002"])
    assert alfa_beta["n_shared_tenders"] == 5 and alfa_beta["score"] == 1.0


def test_empty_start(tmp_path):
    out = tmp_path / "art"
    m = uzbrias.build(out, root=tmp_path / "nothing", registers=tmp_path / "nothing")
    assert m["uzbekistan"]["n_catalog"] == 0
    assert pd.read_csv(out / "tender_scores.csv").empty


def _client(monkeypatch, art):
    monkeypatch.setenv("BIDRIG_ARTIFACTS", str(art))
    monkeypatch.setenv("BIDRIG_DATA", str(FIX / "shaffof"))
    from app import data
    data._CACHE.clear()
    from app.api import app
    return TestClient(app)


def test_api_serves_two_scores(monkeypatch, art):
    c = _client(monkeypatch, art)
    j = c.get("/tenders", params={"limit": 10}).json()
    assert j["total"] == 6 and j["items"][0]["tender_id"] == "T-5"          # ranked by score
    d = c.get("/tenders/T-5").json()
    assert d["score_during"] == 20 and d["score_after"] == 45 and len(d["checks"]) == 18
    assert c.get("/coverage").json()["n_catalog"] == 6
    r = c.post("/score", json={"bids": [
        {"tender_id": "X", "bidder_id": "1", "bid_amount": 10, "is_winner": True, "submitted_at": "2026-11-01 10:00:00"},
        {"tender_id": "X", "bidder_id": "2", "bid_amount": 11, "submitted_at": "2026-11-01 10:02:00"}]}).json()
    assert r["items"][0]["score_during"] == 14                               # A1 8 + C7 6
    from app import data
    data._CACHE.clear()


def test_public_demo_hides_firms(monkeypatch, art):
    monkeypatch.setenv("UZBRIAS_PUBLIC_DEMO", "1")
    monkeypatch.setenv("UZBRIAS_PSEUDONYM_KEY", "test-key")
    c = _client(monkeypatch, art)
    payload = json.dumps([c.get("/tenders/T-5").json(), c.get("/groups").json(), c.get("/companies").json()],
                         ensure_ascii=False)
    assert "300000001" not in payload and "Firma Alfa" not in payload and "F-" in payload
    from app import data
    data._CACHE.clear()
