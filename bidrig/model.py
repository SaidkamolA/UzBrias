"""Chronological model selection, threshold choice and held-out benchmark."""
import numpy as np
from sklearn.ensemble import GradientBoostingClassifier, IsolationForest
from sklearn.metrics import average_precision_score, f1_score, precision_recall_curve, roc_auc_score

from .features import FEATURES


class ScreeningRules:
    """Equal votes from prespecified screens. Only cut-offs use training covariates."""
    specs = [("bid_cv", .20, "low"), ("relative_distance", .80, "high"),
             ("winning_price_ratio", .75, "high"), ("min_submission_gap_minutes", .15, "low"),
             ("max_pair_frequency", .80, "high"), ("affiliated_share", None, "high")]

    def fit(self, x):
        self.rules = []
        for key, q, direction in self.specs:
            cutoff = float(x[key].quantile(q)) if q else 0.
            prob_left = float((x[key] <= cutoff).mean())
            self.rules.append((key, cutoff, direction, prob_left))
        return self

    def predict(self, x):
        return np.mean([x[k] <= t if direction == "low" else x[k] > t
                        for k, t, direction, _ in self.rules], axis=0)

    def shap_model(self):
        # Exact representation as a sum of stumps, including training branch masses.
        trees = []
        for k, t, direction, p in self.rules:
            l, r = (1., 0.) if direction == "low" else (0., 1.)
            trees.append(dict(children_left=np.array([1, -1, -1]),
                              children_right=np.array([2, -1, -1]),
                              children_default=np.array([1, -1, -1]),
                              features=np.array([FEATURES.index(k), -1, -1]),
                              thresholds=np.array([t, 0., 0.]),
                              values=np.array([[p*l + (1-p)*r], [l], [r]]) / len(self.rules),
                              node_sample_weight=np.array([1., p, 1-p])))
        return {"trees": trees, "input_dtype": np.float64}


def predict(name, estimator, x):
    if name == "gradient_boosting":
        return estimator.predict_proba(x)[:, 1]
    if name == "isolation_forest":
        return -estimator.score_samples(x)
    return estimator.predict(x)


def select_threshold(y, scores):
    precision, recall, thresholds = precision_recall_curve(y, scores)
    f1 = 2 * precision[:-1] * recall[:-1] / np.maximum(precision[:-1] + recall[:-1], 1e-12)
    return float(thresholds[np.argmax(f1)])


def evaluate(y, scores, threshold):
    order = np.argsort(-scores, kind="stable")
    return {
        "roc_auc": float(roc_auc_score(y, scores)),
        "pr_auc": float(average_precision_score(y, scores)),
        "precision_at_50": float(y[order[:50]].mean()),
        "precision_at_100": float(y[order[:100]].mean()),
        "f1": float(f1_score(y, scores >= threshold, zero_division=0)),
        "threshold": threshold,
    }


def train_benchmark(x, tenders, events, seed):
    if "is_collusive" not in tenders:
        raise ValueError("Для обучения нужны подтверждённые метки is_collusive. "
                         "Для данных без меток используйте score_bids с обученной моделью.")
    labels = tenders.set_index("tender_id").is_collusive.reindex(x.index)
    days = {e.tender_id: e.day for e in events}
    dates = x.index.map(days)
    unique = sorted(set(dates))
    if len(unique) < 5:
        raise ValueError("Для временного бенчмарка нужно минимум пять разных дат")
    a, b = unique[int(.60 * len(unique))], unique[int(.80 * len(unique))]
    masks = {"train": dates < a, "validation": (dates >= a) & (dates < b), "test": dates >= b}
    split = {}
    for key, mask in masks.items():
        y = labels[mask]
        if y.nunique() != 2:
            raise ValueError(f"Для оценки нужны оба класса в периоде {key}")
        split[key] = dict(n=len(y), positives=int(y.sum()), prevalence=float(y.mean()),
                          start=str(min(dates[mask]).date()), end=str(max(dates[mask]).date()))
    xt = x[masks["train"]]
    xv = x[masks["validation"]]
    yv = labels[masks["validation"]].to_numpy()
    estimators = {
        "rule_based": ScreeningRules().fit(xt),
        "isolation_forest": IsolationForest(n_estimators=160, random_state=seed, n_jobs=1).fit(xt),
        "gradient_boosting": GradientBoostingClassifier(n_estimators=130, learning_rate=.05,
                            max_depth=2, min_samples_leaf=10, random_state=seed).fit(xt, labels[masks["train"]]),
    }
    validation = {}
    for name, estimator in estimators.items():
        scores = predict(name, estimator, xv)
        validation[name] = evaluate(yv, scores, select_threshold(yv, scores))
    selected = max(validation, key=lambda k: validation[k]["pr_auc"])
    metrics = {
        "best_model": selected, "selection_metric": "validation average precision",
        "split": split, "validation": validation, "models": {},
        "pr_auc_definition": "average_precision", "precision_at_k_denominator": "min(k, n_test)",
    }
    for name, estimator in estimators.items():
        score = predict(name, estimator, x[masks["test"]])
        metrics["models"][name] = evaluate(labels[masks["test"]].to_numpy(), score,
                                           validation[name]["threshold"])
    cat = tenders.set_index("tender_id").category.reindex(xt.index)
    bundle = {"name": selected, "estimator": estimators[selected],
              "threshold": validation[selected]["threshold"],
              "reference": xt.median().to_dict(),
              "category_reference": xt.groupby(cat).median().to_dict("index")}
    return bundle, metrics, x.index[masks["test"]]

