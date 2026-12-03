import joblib
import numpy as np
import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from bidrig.features import FEATURES, feature_table
from bidrig.explain import contributions
from bidrig.io import XARID_EXAMPLE, clean_bids, clean_tenders, load_data
from bidrig.model import ScreeningRules, predict
from bidrig.pipeline import run_pipeline
from bidrig.scoring import load_artifacts, score_bids
from bidrig.synth import generate_data, write_data


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    base = tmp_path_factory.mktemp("pipeline")
    data, out = base / "data", base / "artifacts"
    run_pipeline(data, out, n_tenders=1100, n_companies=95, seed=37)
    return out, load_data(data), load_artifacts(out)


def test_generator_repeats_exactly():
    a = generate_data(90, 50, seed=19)
    b = generate_data(90, 50, seed=19)
    for first, second in zip(a, b):
        assert_frame_equal(first, second)
    t = a[0]
    assert t.cartel_id.ne("").eq(t.is_collusive.astype(bool)).all()
    assert generate_data(90, 50, seed=20)[0].winning_bid.tolist() != t.winning_bid.tolist()


def test_csv_mapping_and_validation(tmp_path):
    write_data(tmp_path, n_tenders=20, n_companies=40)
    for name, table_map in XARID_EXAMPLE.items():
        path = tmp_path / f"{name}.csv"
        frame = pd.read_csv(path).rename(columns={v: k for k, v in table_map.items()})
        frame.to_csv(path, index=False)
    tenders, bids, _ = load_data(tmp_path, XARID_EXAMPLE)
    with pytest.raises(ValueError, match="повтор"):
        clean_bids(pd.concat([bids, bids.head(1)]))
    with pytest.raises(ValueError, match="n_bidders"):
        clean_tenders(tenders.assign(n_bidders=1), bids)
    with pytest.raises(ValueError, match="конечные"):
        clean_bids(bids.assign(bid_amount=np.inf))
    with pytest.raises(ValueError, match="точностью до минут"):
        clean_bids(bids.assign(submit_time="2026-03-01"))
    assert set(bids.tender_id) == set(tenders.tender_id)


def test_screens_and_time_barrier():
    rows = []
    for tid, day in [("a", "01"), ("b", "01"), ("c", "02")]:
        for bidder, price in zip("XYZ", [100, 110, 120]):
            rows.append((tid, bidder, price, int(bidder == "X"), f"2025-05-{day}T09:00:00"))
    bids = clean_bids(pd.DataFrame(rows, columns=["tender_id", "bidder_id", "bid_amount", "is_winner", "submit_time"]))
    tender = pd.DataFrame({"tender_id": list("abc"), "estimated_price": 125,
                           "procuring_entity": "Buyer", "category": "Test", "is_collusive": [0, 1, 0]})
    companies = pd.DataFrame({"company_id": list("XYZ"), "director": ["", "", None],
                              "phone": ["+12 34", "1234", ""], "address": ["", "", ""]})
    x, _ = feature_table(bids, tender, companies)
    assert x.loc["a", "bid_cv"] == pytest.approx(10 / 110)
    assert x.loc["a", "relative_distance"] == pytest.approx(2 ** .5)
    assert x.loc["a", "shared_phone_share"] == pytest.approx(2 / 3)
    assert x.loc["a", "shared_director_share"] == 0
    assert x.loc["a", "winner_prior_win_rate"] == x.loc["b", "winner_prior_win_rate"] == .2
    assert x.loc["c", "winner_prior_win_rate"] == pytest.approx(3 / 7)
    other, _ = feature_table(bids[bids.tender_id != "c"], tender.assign(is_collusive=1, cartel_id="fake"), companies)
    assert_frame_equal(x.iloc[:2], other)
    flat, _ = feature_table(bids.assign(bid_amount=100), tender, companies)
    assert flat.rd_available.eq(0).all() and np.isfinite(flat).all().all()
    single, _ = feature_table(bids[bids.is_winner.eq(1)], tender, companies)
    assert np.isfinite(single).all().all()


def test_end_to_end_metrics_and_groups(run):
    out, (t, b, c), art = run
    assert set(art) == {"tender_scores", "company_scores", "cartel_groups", "metrics", "explanations"}
    assert (out / "model.joblib").is_file()
    scores = art["tender_scores"]
    assert len(scores) == len(t)
    assert np.isfinite(scores[FEATURES]).all().all()
    assert scores.risk_score.between(0, 1).all()
    assert set(scores.risk_level) <= {"low", "medium", "high"}
    assert not {"is_collusive", "cartel_id"}.intersection(scores.columns)
    assert len(art["company_scores"]) == len(c)
    assert art["company_scores"].n_bids.sum() == len(b)
    seen = set()
    for group in art["cartel_groups"]:
        members = set(group["members"])
        assert seen.isdisjoint(members)
        seen |= members
        shared = b[b.bidder_id.isin(members)].groupby("tender_id").size()
        assert group["n_shared_tenders"] == int(shared.ge(2).sum())
        assert 0 <= group["score"] <= 1 and group["evidence"]
    assert seen
    m = art["metrics"]
    split = m["split"]
    assert split["train"]["end"] < split["validation"]["start"] <= split["validation"]["end"] < split["test"]["start"]
    ml, rules = m["models"]["gradient_boosting"], m["models"]["rule_based"]
    assert ml["roc_auc"] > rules["roc_auc"] > .5
    assert ml["pr_auc"] > rules["pr_auc"] > split["test"]["prevalence"]
    assert set(m["models"]) == {"gradient_boosting", "rule_based", "isolation_forest"}
    assert m["best_model"] == max(m["validation"], key=lambda k: m["validation"][k]["pr_auc"])


def test_batch_api_reproduces_published_tenders(run):
    out, (t, b, c), art = run
    model = out / "model.joblib"
    chosen = t.tender_id.iloc[[0, 50, -2]].tolist()
    bids = b[b.tender_id.isin(chosen)]
    actual = score_bids(bids, t.drop(columns=["is_collusive", "cartel_id"]), c, model)
    expected = art["tender_scores"].query("tender_id in @chosen").reset_index(drop=True)
    assert actual.columns.tolist() == [*expected.columns, "explanation"]
    assert_frame_equal(actual.drop(columns="explanation"), expected, check_dtype=False)
    for row in actual.itertuples():
        assert row.explanation == art["explanations"][row.tender_id]
        assert len(row.explanation) == 5
        assert all(set(r) == {"feature", "value", "contribution", "text"} for r in row.explanation)
        assert sorted(row.explanation, key=lambda r: -abs(r["contribution"])) == row.explanation
    fresh = bids[bids.tender_id.eq(chosen[0])].assign(tender_id="Новый лот")
    limited = score_bids(fresh, model_path=model)
    assert limited.price_estimate_available.item() == 0
    assert np.isfinite(limited[FEATURES]).all().all()
    bundle = joblib.load(model)
    np.testing.assert_allclose(actual.risk_score, predict(bundle["name"], bundle["estimator"], actual[FEATURES]))


def test_shap_additivity(run):
    out, _, art = run
    sample = art["tender_scores"][FEATURES].iloc[:100]
    bundle = joblib.load(out / "model.joblib")
    rules = ScreeningRules().fit(sample)
    for candidate in [bundle, {"name": "rule_based", "estimator": rules}]:
        values = contributions(candidate, sample)
        estimator = candidate["estimator"]
        if candidate["name"] == "gradient_boosting":
            raw = estimator.decision_function(sample)
        elif candidate["name"] == "rule_based":
            raw = estimator.predict(sample)
        else:
            # log2(-score_samples) is proportional to negative path length.
            continue
        # The omitted SHAP baseline is constant; differences cancel it exactly.
        np.testing.assert_allclose(raw - raw[0], values.sum(axis=1) - values[0].sum(), atol=1e-8)

