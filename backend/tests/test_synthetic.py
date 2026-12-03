"""The synthetic demo set (data/synthetic): every check from the presentation against answer_key.csv."""
import json

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from bidrig import rules, synthetic


@pytest.fixture(scope="module")
def scored():
    _, _, _, lots, risky, decisions = synthetic.inputs()
    return {r["lot_id"]: r for r in rules.score_lots(lots, risky=risky, decisions=decisions)}


def test_answer_key(scored):
    assert synthetic.answer_key_errors(scored) == []


def test_all_18_checks_fire(scored):
    fired = {f["id"] for r in scored.values() for p in (rules.DURING, rules.AFTER) for f in r[p]["fired"]}
    assert fired == set(rules.CHECKS)


def test_every_row_is_synthetic():
    for name, df in synthetic.load_tables().items():
        assert (df.is_synthetic == "true").all(), name
    t = synthetic.load_tables()
    assert t["companies"].company_stir.str.fullmatch(r"9\d{8}").all()
    assert t["tenders"].tender_id.str.fullmatch(r"SYN-\d{6}").all()


def test_api_serves_synthetic(monkeypatch, tmp_path):
    out = tmp_path / "art"
    synthetic.build(out)
    monkeypatch.setenv("BIDRIG_ARTIFACTS", str(out))
    monkeypatch.setenv("BIDRIG_DATA", str(synthetic.DATA))
    from app import data
    data._CACHE.clear()
    from app.api import app
    c = TestClient(app)
    h = c.get("/health").json()
    n_lots = len(pd.read_csv(synthetic.DATA / "tenders.csv", usecols=["tender_id"]))  # 1500 базовых + набор ×5
    assert n_lots >= 1500
    assert h["source"] == "synthetic" and h["n_tenders"] == n_lots
    ak = pd.read_csv(synthetic.DATA / "answer_key.csv", dtype=str)
    s2 = ak[(ak.scenario_id == "S2") & (ak.entity_type == "tender")].entity_id.iloc[0]
    d = c.get(f"/tenders/{s2}").json()                           # S2: commission member = winner's director
    assert {x["id"] for x in d["checks"] if x["status"] == "fired"} >= {"C1", "A4", "A1", "A3"}
    e = c.get(f"/tenders/{s2}/explain").json()
    assert {"C1", "A4"} <= set(e["fired"]) and "o‘" in e["uz"]["text"]
    assert c.get("/coverage").json()["dataset"] == "synthetic"
    m = json.loads((out / "metrics.json").read_text(encoding="utf-8"))["uzbekistan"]
    assert all(m["checks"][c]["computed"] > 0 for c in rules.CHECKS)
    assert len(pd.read_csv(out / "tender_scores.csv")) == n_lots
    data._CACHE.clear()
