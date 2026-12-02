from itertools import permutations
from pathlib import Path
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest

from bidrig.benchmark import FEATURES, FILES, SCREENS, firm_folds, load_benchmark
from bidrig.coalitions import screens
from bidrig.real import discount_limit, load_real
from bidrig.scoring import load_artifacts, score_bids

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "Uzbek_BRIAS_Data"
DEMO = {"MC-291884", "MC-293441", "MC-293435", "MC-293433", "MC-293439"}


@pytest.fixture(scope="module")
def run_real(tmp_path_factory):
    out = tmp_path_factory.mktemp("core") / "artifacts_real"
    proc = subprocess.run([sys.executable, "-m", "bidrig.pipeline", "--out", str(out)],
                          cwd=ROOT, text=True, capture_output=True, check=True)
    return out, load_artifacts(out), proc.stdout


def test_real_demo_and_coverage(run_real):
    out, art, stdout = run_real
    for country in FILES:
        assert f"Leave-one-country-out {country}: ROC-AUC" in stdout
    s = art["tender_scores"].set_index("tender_id")
    assert len(s) == 5448 and s.risk_score.count() == 120
    assert s[s.bid_coverage.ne("complete")].risk_level.eq("insufficient_data").all()
    missing = s[s.risk_level.eq("insufficient_data")]
    assert missing[["risk_score", "cv_bids", "cover_at_start", "coalition_score"]].isna().all().all()
    # Fired checks stay visible on insufficient lots (e.g. A1 single participant from the portal count).
    assert all({e["check"] for e in art["explanations"][tid]} <= {"A1"} for tid in missing.index)
    # Scoreboard v1.1: the team's group G0001 shows up as repeated group (C3) + cover bid at start (C5).
    assert all({"C3", "C5"} <= set(s.loc[t, "checks_fired"].split(",")) for t in DEMO)
    assert s.risk_score.dropna().between(0, 100).all()
    b = pd.read_csv(out / "bids_enriched.csv", dtype={"company_stir": str})
    assert len(b) == 871 and b.company_name.notna().all()
    members = set(b[b.tender_id.eq("MC-293439")].company_stir)
    group = next(g for g in art["cartel_groups"][:5] if set(g["members"]) == members)
    assert DEMO == set(group["cover_lots"]) == {r["tender_id"] for r in group["shared_tenders"] if r["exact_field"]}
    assert group["ml"] is None and all(r["protocol_url"] for r in group["shared_tenders"])
    assert s.loc["MC-293439", "protocol_url"] in s.loc["MC-293439", "top_reasons"]
    fields = pd.read_parquet(RAW / "data/processed/features.parquet").set_index("tender_id")
    scored = s.dropna(subset="risk_score")
    for name in ["cv_bids", "discount", "group_repeat", "rel_distance", "rel_distance_vs_history", "winner_rotation"]:
        np.testing.assert_allclose(scored[name], fields.loc[scored.index, name].astype(float), atol=1e-12, equal_nan=True)
    np.testing.assert_allclose(scored.risk_score, scored.filter(regex="^group_[ABCD]$").sum(axis=1).clip(upper=100))
    assert art["metrics"]["uzbekistan"]["labels_available"] is False
    assert art["metrics"]["group_kfold"]["Italy"]["status"] == "unavailable"
    assert art["metrics"]["leave_one_country_out"]["Italy"]["n_test"] == 20251
    assert len(art["company_scores"]) == 104 and art["company_scores"].n_bids.sum() == len(b)
    triples = [g for g in art["cartel_groups"] if g["type"] == "triple"]
    assert any(g["ml"] for g in triples)
    for g in triples:
        if g["n_informative"] == 0:
            assert g["components"]["ml"] == 0
        if g["ml"]:
            m = g["ml"]
            raw = m["shap_base_log_odds"] + m["remaining_log_odds"] + sum(v["contribution"] for v in m["top_shap"])
            assert 1/(1+np.exp(-raw)) == pytest.approx(m["score"])


def test_screen_formulas_and_price_floor():
    values = screens([[.9, 1, 1.2], [1, 1, 1], [1, 1.2, 1.2]])
    assert values.loc[0, "D"] == pytest.approx(.1)
    assert values.loc[0, "RD1"] == pytest.approx(1 / np.sqrt(2))
    assert values.loc[0, "RDnorm"] == pytest.approx(2/3)
    assert values.loc[0, "RDalter"] == pytest.approx(.5)
    assert values.loc[1, "cvbid"] == 0 and pd.isna(values.loc[1, "Kolmo_stat"])
    assert pd.isna(values.loc[2, "RD1"]) and pd.isna(values.loc[2, "RDalter"])
    assert screens([[1, 1.05]])[["skew1", "RD1", "RDalter"]].isna().all().all()
    for mult, expected in [(300, .05), (300.1, .10), (1500, .10), (1500.1, .15), (3001, .20)]:
        assert discount_limit(440000 * mult, "2026-10-01") == expected


@pytest.mark.parametrize("country", FILES)
def test_published_three_project_screen_scales(country):
    data = load_benchmark(RAW / "data/raw/benchmark")
    row = data[(data.country == country) & (data.number_project == 3)].iloc[0]
    def three(screen):
        return np.array([row[agg+"3"+screen] for agg in ("min", "median", "max")])
    # Three projects give all three observations via min/median/max. Reconstruct
    # normalized prices from spread and first adjacent gap, match by CV alone.
    span = three("Spread")
    candidates = [screens(np.column_stack([np.ones(3), 1 + span*np.array(order)/2, 1+span]))
                  for order in permutations(three("RDnorm"))]
    sample = min(candidates, key=lambda d: np.linalg.norm(np.sort(d.cvbid)-three("cvbid")))
    for f in SCREENS:
        if f != "D":
            np.testing.assert_allclose(np.sort(sample[f]), three(f), rtol=2e-6)
    assert not any(c.endswith("3D") for c in FEATURES)
    for train, test in firm_folds(data[data.country == country], 2026):
        def firms(frame):
            return set(frame.idfirm_.str.findall(r"\d+").explode())
        assert firms(train).isdisjoint(firms(test))


def test_real_batch_replay_and_partial_upload(run_real):
    out, art, _ = run_real
    tenders, bids, _ = load_real(RAW)
    original = bids[bids.tender_id.eq("MC-293439")]
    # A new row without coverage evidence and a partial replacement must abstain.
    partial = bids[bids.tender_id.eq("MC-291884")].iloc[:1]
    batch = pd.concat([original, partial, original.assign(tender_id="NEW")])
    actual = score_bids(batch, model_path=out / "model.joblib").set_index("tender_id")
    expected = art["tender_scores"].set_index("tender_id")
    # The other changed book affects retrospective group support, so replay separately.
    replay = score_bids(original, tenders, model_path=out / "model.joblib").iloc[0]
    assert replay.risk_score == pytest.approx(expected.loc["MC-293439", "risk_score"])
    assert replay.explanation == art["explanations"]["MC-293439"]
    assert actual.loc[["NEW", "MC-291884"], "risk_score"].isna().all()
    assert actual.loc[["NEW", "MC-291884"], "risk_level"].eq("insufficient_data").all()
