"""Final score, levels and the ML signal (bidrig.rules.combine / level, bidrig.ml_signal), methodology API."""
import numpy as np
import pandas as pd
import pytest

from bidrig import rules
from bidrig.ml_signal import feature_name, lot_signals


def test_combine_without_ml_is_rules_only():
    assert rules.combine(30, 45) == (45.0, 45.0, None)        # higher of the two rule scores, ML missing != 0


def test_combine_with_ml():
    score, rules_part, ml_part = rules.combine(40, 0, 1.0)
    assert ml_part == rules.ML_POINTS and rules_part == pytest.approx(40 * (1 - rules.ML_POINTS / 100))
    assert score == pytest.approx(rules_part + ml_part)
    assert rules.combine(100, 100, 1.0)[0] == 100


def test_levels_follow_thresholds():
    lows = dict(rules.LEVELS)
    assert rules.level(0) == "low"
    for name, low in rules.LEVELS:
        assert rules.level(low) == name
    assert rules.level(lows["medium"] - 0.1) == "low"
    assert list(lows) == ["urgent", "high", "medium", "low"]


@pytest.fixture(scope="module")
def model():
    from sklearn.ensemble import HistGradientBoostingClassifier

    from bidrig.benchmark import FEATURES
    rng = np.random.default_rng(0)
    x = pd.DataFrame(rng.normal(size=(200, len(FEATURES))), columns=FEATURES)
    y = (x.iloc[:, 0] > 0).astype(int)
    return HistGradientBoostingClassifier(max_iter=10).fit(x, y)


def test_lot_signal_needs_repeated_price_contrast(model):
    rows = []
    for i in range(4):   # the same three firms in 4 lots with different prices; firm D only once
        for firm, k in zip("ABC", (1.0, 1.02 + i / 100, 1.05)):
            rows.append({"tender_id": f"L{i}", "company_stir": firm, "bid_price_uzs": 100 * k})
    rows.append({"tender_id": "L9", "company_stir": "A", "bid_price_uzs": 100})
    rows.append({"tender_id": "L9", "company_stir": "D", "bid_price_uzs": 100})
    rows.append({"tender_id": "L9", "company_stir": "E", "bid_price_uzs": 100})   # flat book: no contrast
    sig = lot_signals(pd.DataFrame(rows), model)
    assert set(sig) == {"L0", "L1", "L2", "L3"}
    s = sig["L0"]
    assert 0 <= s["score"] <= 1 and s["members"] == ["A", "B", "C"] and s["n_lots"] == 4
    assert len(s["top_shap"]) == 5 and all({"ru", "uz"} <= set(x["name"]) for x in s["top_shap"])


def test_feature_names_are_plain_language():
    n = feature_name("median3cvbid")
    assert "медиана" in n["ru"] and "mediana" in n["uz"]


def test_ml_criteria_points_add_up(model):
    from bidrig.ml_signal import ml_criteria
    rows = []
    for i in range(4):
        for firm, k in zip("ABC", (1.0, 1.02 + i / 100, 1.05)):
            rows.append({"tender_id": f"L{i}", "company_stir": firm, "bid_price_uzs": 100 * k})
    sig = lot_signals(pd.DataFrame(rows), model)["L0"]
    r = ml_criteria(sig, 15, {})
    total = r["base_points"] + r["other_points"] + sum(c["points"] for c in r["criteria"])
    assert total == pytest.approx(15 * sig["score"], abs=0.05) and r["points"] == pytest.approx(15 * sig["score"], abs=0.01)
    assert all({"ru", "uz"} <= set(c["why"]) for c in r["criteria"])
