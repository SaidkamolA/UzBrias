"""Public API for artifacts and completed-auction batch scoring."""
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from .explain import contributions, explanations
from .features import feature_table
from .io import clean_bids, clean_companies, clean_tenders
from .model import predict


def load_artifacts(path="ML/artifacts") -> dict:
    path = Path(path)
    result = {}
    from .real import IDS
    id_types = {**IDS, "winner_id": str, "group_id": str}
    # Schema header distinguishes nullable real catalog scores from legacy synthetic CSVs.
    real = "bid_coverage" in pd.read_csv(path / "tender_scores.csv", nrows=0).columns
    for name in ["tender_scores", "company_scores"]:
        result[name] = pd.read_csv(path / f"{name}.csv", dtype=id_types, keep_default_na=real)
    for name in ["cartel_groups", "explanations", "metrics"]:
        result[name] = json.loads((path / f"{name}.json").read_text(encoding="utf-8"))
    return result


def score_features(bundle, x, tenders):
    x = x.copy()
    missing = x.price_estimate_available.eq(0)
    x.loc[missing, "winning_price_ratio"] = bundle["reference"]["winning_price_ratio"]
    scores = predict(bundle["name"], bundle["estimator"], x)
    cats = tenders.set_index("tender_id")
    categories = cats.category.to_dict() if "category" in cats else {}
    values = contributions(bundle, x)
    reasons = explanations(bundle, x, categories, values)
    x["risk_score"] = scores
    threshold = bundle["threshold"]
    x["risk_level"] = np.select([scores >= threshold, scores >= threshold * .5],
                                ["high", "medium"], default="low")
    x["top_reasons"] = [" | ".join(reason["text"] for reason in reasons[tid]) for tid in x.index]
    x["explanation"] = [reasons[tid] for tid in x.index]
    return x.reset_index(), values


def score_bids(bids: pd.DataFrame, tenders: pd.DataFrame | None = None,
               companies: pd.DataFrame | None = None, model_path="ML/artifacts/model.joblib") -> pd.DataFrame:
    bundle = joblib.load(model_path)
    if bundle.get("source") == "real":
        from .real_scoring import score_batch
        return score_batch(bundle, bids, tenders, companies)
    bids = clean_bids(bids)
    if tenders is not None and "tender_id" in tenders:
        tenders = tenders.loc[tenders.tender_id.astype("string").str.strip().isin(bids.tender_id)]
    tenders = clean_tenders(tenders, bids)
    companies = bundle["companies"] if companies is None else clean_companies(companies)
    x, _ = feature_table(bids, tenders, companies, bundle["history"])
    return score_features(bundle, x, tenders)[0]

