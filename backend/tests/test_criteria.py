"""Editable criteria (bidrig.criteria, API /criteria): checks on/off, points, thresholds, rescoring all lots."""
import json

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from bidrig import criteria, rules, synthetic


def test_defaults_are_the_presentation_scale():
    assert criteria.validate({}) == {"version": 1, "checks": {}, "params": {}}
    assert sum(c.points for c in rules.PHASE_CHECKS[rules.DURING]) == 100
    assert sum(c.points for c in rules.PHASE_CHECKS[rules.AFTER]) == 100
    assert rules.A1_MAX_BIDDERS == 2 and rules.MIN_WORKING_DAYS["tender"] == 12


def test_disabled_check_does_not_run_and_points_change():
    criteria.apply({"checks": {"A1": {"enabled": False}, "C7": {"points": 20}}})
    assert "A1" not in {c.id for c in rules.PHASE_CHECKS[rules.DURING]}
    lot = {"n_bidders": 2, "bids": [{"bidder_id": "a", "submitted_at": "2026-01-01 10:00:00"},
                                    {"bidder_id": "b", "submitted_at": "2026-01-01 10:01:00"}]}
    res = rules.score_lot(lot)[rules.DURING]
    assert "A1" not in res["computed"] and "A1" not in res["not_computable"]
    assert {f["id"]: f["points"] for f in res["fired"]} == {"C7": 20}
    criteria.reset()
    assert {f["id"] for f in rules.score_lot(lot)[rules.DURING]["fired"]} == {"A1", "C7"}


def test_thresholds_and_two_step_points():
    criteria.apply({"params": {"A1_MAX_BIDDERS": 3, "B3_RISE": 0.5}, "checks": {"D1": {"points": 10}}})
    assert rules.score_lot({"n_bidders": 3}, only={"A1"})[rules.DURING]["fired"]
    after = rules.score_lot({"win_price": 100, "contract_price_final": 140}, only={"B3"})[rules.AFTER]
    assert not after["fired"]                                  # +40% is below the new 50% threshold
    young = {"award_date": "2026-06-01", "winner_registered": "2026-01-01"}
    assert rules.score_lot(young, only={"D1"})[rules.DURING]["fired"][0]["points"] == 5   # half of 10


def test_phase_score_stays_capped_at_100():
    criteria.apply({"checks": {"B3": {"points": 80}, "B5": {"points": 80}}})
    lot = {"win_price": 100, "contract_price_final": 200, "n_agreements": 3}
    assert rules.score_lot(lot)[rules.AFTER]["score"] == 100


@pytest.mark.parametrize("cfg,msg", [
    ({"checks": {"Z9": {}}}, "Неизвестная проверка"),
    ({"checks": {"A1": {"points": 0}}}, "баллы"),
    ({"checks": {"A1": {"enabled": "no"}}}, "enabled"),
    ({"params": {"C7_MINUTES": -1}}, "допустимо"),
    ({"params": {"A1_MAX_BIDDERS": 2.5}}, "целое"),
    ({"params": {"D1_NEW": 24}}, "D1"),
    ({"params": {"nope": 1}}, "Неизвестный порог"),
])
def test_invalid_settings_are_refused(cfg, msg):
    with pytest.raises(criteria.CriteriaError, match=msg):
        criteria.validate(cfg)


@pytest.fixture(scope="module")
def art(tmp_path_factory):
    out = tmp_path_factory.mktemp("crit") / "art"
    synthetic.build(out)
    lot = pd.read_csv(out / "tender_scores.csv", dtype={"tender_id": str}).tender_id.iloc[0]
    (out / "ml_signals.json").write_text(json.dumps({lot: {"score": 0.5, "members": []}}), encoding="utf-8")
    return out


@pytest.fixture
def client(monkeypatch, art):
    monkeypatch.setenv("BIDRIG_ARTIFACTS", str(art))
    monkeypatch.setenv("BIDRIG_DATA", str(synthetic.DATA))
    monkeypatch.delenv("UZBRIAS_PUBLIC_DEMO", raising=False)
    monkeypatch.delenv("UZBRIAS_CRITERIA_EDIT", raising=False)
    from app import data
    data._CACHE.clear()
    from app.api import app
    yield TestClient(app)
    criteria.path(art).unlink(missing_ok=True)


def _scores(art):
    return pd.read_csv(art / "tender_scores.csv", dtype={"tender_id": str}).set_index("tender_id").sort_index()


def test_api_rescores_all_lots(client, art):
    got = client.get("/criteria").json()
    assert got["editable"] and not got["customized"] and len(got["checks"]) == 18
    assert got["totals"]["during"]["points"] == 100
    a1 = next(c for c in got["checks"] if c["id"] == "A1")
    assert a1["params"][0]["key"] == "A1_MAX_BIDDERS" and a1["params"][0]["value"] == 2

    off_after = {c.id: {"enabled": False} for c in rules.DEFAULT_CHECKS.values() if c.phase == rules.AFTER}
    r = client.put("/criteria", json={"checks": {"A1": {"enabled": False}, **off_after}})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["customized"] and body["rescored"]["n_lots"] > 0 and body["rescored"]["changed"] > 0
    assert body["totals"]["after"] == {"points": 0, "n_checks": 0, "n_total": 4}
    s = _scores(art)
    assert not s.checks_during.fillna("").str.contains("A1:").any()
    assert (s.score_after.fillna(0) == 0).all()
    assert s.ml_points.notna().sum() == 1                       # the ML signal survives the rescore
    m = client.get("/methodology").json()
    assert m["scale"]["phases"]["after"]["n_checks"] == 0
    assert next(c for c in m["scale"]["checks"] if c["id"] == "A1")["status"] == "off"
    assert criteria.path(art).exists()

    r = client.delete("/criteria")
    assert r.status_code == 200 and not r.json()["customized"]
    assert not criteria.path(art).exists()
    assert _scores(art).checks_during.fillna("").str.contains("A1:").any()


def test_api_refuses_bad_values_and_public_demo(client, art, monkeypatch):
    before = (art / "tender_scores.csv").read_bytes()
    r = client.put("/criteria", json={"params": {"C7_MINUTES": 99999}})
    assert r.status_code == 422 and "допустимо" in r.json()["detail"]
    monkeypatch.setenv("UZBRIAS_PUBLIC_DEMO", "1")
    from app.api import criteria_editable
    assert criteria_editable()[0] is False
    assert client.put("/criteria", json={}).status_code == 403
    monkeypatch.setenv("UZBRIAS_CRITERIA_EDIT", "1")            # explicitly allowed even in the public demo
    assert criteria_editable()[0] is True
    assert (art / "tender_scores.csv").read_bytes() == before


def test_pipeline_keeps_saved_criteria(tmp_path):
    out = tmp_path / "art"
    criteria.save(out, {"checks": {"A1": {"enabled": False}}})
    synthetic.build(out)
    m = json.loads((out / "metrics.json").read_text(encoding="utf-8"))["uzbekistan"]
    assert m["criteria_customized"] and m["checks"]["A1"]["enabled"] is False and m["checks"]["A1"]["computed"] == 0


def test_titles_follow_thresholds():
    criteria.apply({"params": {"A1_MAX_BIDDERS": 3, "B3_RISE": 0.25, "B5_MIN_AGREEMENTS": 3}})
    assert rules.CHECKS["A1"].title_ru == "Минимум участников (3)"
    assert ">25%" in rules.CHECKS["B3"].title_uz and rules.CHECKS["B5"].title_ru.startswith("3+")
    criteria.reset()
    assert {c.id: c.title_ru for c in rules.CHECKS.values()} == {c.id: c.title_ru for c in rules.DEFAULT_CHECKS.values()}


def test_rescore_refuses_other_source_data(art, tmp_path):
    import shutil

    from bidrig import uzbrias
    out = tmp_path / "art"
    shutil.copytree(art, out)
    s = pd.read_csv(out / "tender_scores.csv", dtype=str)
    s.iloc[1:].to_csv(out / "tender_scores.csv", index=False)
    with pytest.raises(RuntimeError, match="pipeline"):
        uzbrias.rescore(out, synthetic.DATA)
