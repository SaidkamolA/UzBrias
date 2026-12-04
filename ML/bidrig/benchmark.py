"""Country transfer of coalition screens (Mendeley x8jwmbcpgn.1).

scipy / scikit-learn импортируются внутри функций: API берёт отсюда только FEATURES и параметры
бустинга, а импорт sklearn+scipy занимал ~5 с при каждом старте сервера."""
from pathlib import Path

import numpy as np
import pandas as pd

FILES = {"Switzerland": "Swissdata.csv", "Japan": "Japanesedata.csv", "Italy": "Italiandata.csv"}
SCREENS = ["cvbid", "skew1", "D", "RD1", "RDnorm", "RDalter", "Diffperc", "Spread", "Kolmo_stat"]
STATS = ["min", "max", "mean", "median"]
# D has local-currency units in Mendeley and dimensionless units after floor normalization in UZ.
FEATURES = [s + "3" + f for f in SCREENS if f != "D" for s in STATS]


def load_benchmark(root):
    frames = []
    for country, filename in FILES.items():
        df = pd.read_csv(Path(root) / filename, dtype={"idfirm_": str})
        df = df.dropna(subset=["cartelperiod"]).copy()
        if not df.cartelperiod.isin([0, 1]).all():
            raise ValueError(f"Некорректные метки {country}")
        frames.append(df.assign(country=country, cartelperiod=df.cartelperiod.astype(int)))
    return pd.concat(frames, ignore_index=True)


BOOSTING_PARAMS = dict(max_iter=90, max_leaf_nodes=12, l2_regularization=2, early_stopping=False)
# learning_rate по умолчанию у HistGradientBoostingClassifier — для страницы методики без импорта sklearn
BOOSTING_DEFAULTS = dict(learning_rate=0.1)


def boosting(seed):
    from sklearn.ensemble import HistGradientBoostingClassifier
    return HistGradientBoostingClassifier(**BOOSTING_PARAMS, random_state=seed)


def predict_methods(train, test, seed):
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import QuantileTransformer
    x, y = train[FEATURES], train.cartelperiod
    logistic = make_pipeline(SimpleImputer(strategy="median"),
                             QuantileTransformer(n_quantiles=min(100, len(x)), random_state=seed),
                             LogisticRegression(max_iter=500))
    result = {}
    for name, model in [("gradient_boosting", boosting(seed)), ("logistic_regression", logistic)]:
        result[name] = model.fit(x, y).predict_proba(test[FEATURES])[:, 1]
    # Adapt the published Swiss CV < 6%, RD > 1 rule to medians of coalition tenders.
    result["rule_based"] = (test.median3cvbid.lt(6).astype(float) + test.median3RD1.gt(1)) / 2
    return pd.DataFrame(result, index=test.index)


def evaluate(test, predictions):
    from sklearn.metrics import average_precision_score, f1_score, roc_auc_score
    y = test.cartelperiod
    result = {}
    for name, p in predictions.items():
        # Expected precision under a random ordering of ties at the cutoff.
        def precision_at(k):
            k = min(len(y), k)
            cutoff = p.nlargest(k).iloc[-1]
            above, tied = p.gt(cutoff), p.eq(cutoff)
            return float((y[above].sum() + (k - above.sum()) * y[tied].mean()) / k)
        result[name] = dict(roc_auc=float(roc_auc_score(y, p)) if y.nunique() == 2 else None,
                            pr_auc=float(average_precision_score(y, p)) if y.any() else None,
                            f1=float(f1_score(y, p >= (1 if name == "rule_based" else .5), zero_division=0)),
                            precision_at_50=precision_at(50), precision_at_100=precision_at(100))
    return {"n_test": len(y), "positives": int(y.sum()), "prevalence": float(y.mean()), "models": result}


def firm_folds(data, seed):
    """Hold out whole firms. Omit cross-boundary triples and opaque group identifiers."""
    from sklearn.model_selection import GroupKFold
    parsed = data.idfirm_.str.extract(r"^\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)$").dropna()
    firms = np.unique(parsed.values)
    if len(firms) < 6:
        return
    # Two folds retain more within-fold triples than five. Assignment uses identifiers only.
    shuffled = np.random.default_rng(seed).permutation(firms)
    codes = {firm: i for i, firm in enumerate(shuffled)}
    groups = [codes[f] for f in firms]
    for _, held_idx in GroupKFold(n_splits=2).split(firms, groups=groups):
        held = parsed.isin(firms[held_idx])
        yield data.loc[held.index[~held.any(axis=1)]], data.loc[held.index[held.all(axis=1)]]


def train_benchmark(data, seed=2026):
    from threadpoolctl import threadpool_limits
    loco, within = {}, {}
    with threadpool_limits(limits=1):
        for country, local in data.groupby("country", sort=False):
            train = data[data.country != country]
            loco[country] = evaluate(local, predict_methods(train, local, seed))
            loco[country].update(n_train=len(train), train_countries=sorted(train.country.unique()))
            folds, predictions = [], []
            for train, test in firm_folds(local, seed):
                if train.cartelperiod.nunique() < 2 or test.empty:
                    continue
                p = predict_methods(train, test, seed)
                folds.append(dict(n_train=len(train), **evaluate(test, p)))
                predictions.append(p)
            if predictions:
                p = pd.concat(predictions)
                within[country] = dict(status="evaluated", folds=folds, **evaluate(local.loc[p.index], p))
            else:
                within[country] = dict(status="unavailable", n_test=0, models=None, folds=[],
                                       reason="Состав фирм не опубликован. В Италии все конкурентные строки имеют idfirm_=0.")
        final = boosting(seed).fit(data[FEATURES], data.cartelperiod)
    macro = {m: {k: float(np.mean([r["models"][m][k] for r in loco.values()]))
                 for k in values} for m, values in next(iter(loco.values()))["models"].items()}
    metrics = dict(best_model=max(macro, key=lambda m: macro[m]["pr_auc"]),
                   selection_metric="macro_LOCO_average_precision", deployment_model="gradient_boosting",
                   deployment_rationale="Бустинг фиксирован для переноса и объяснений TreeSHAP.", models=macro, aggregation="unweighted_LOCO_country_macro",
                   leave_one_country_out=loco, group_kfold=within, seed=seed, features=FEATURES,
                   group_kfold_method="Два фолда по фирмам. Смешанные тройки и непрозрачные ID исключены.",
                   source="https://data.mendeley.com/datasets/x8jwmbcpgn/1",
                   label="cartelperiod", unit="three-firm coalition in a period")
    return final, metrics


def distribution_shift(benchmark, uz):
    """Descriptive effect sizes only: overlapping coalitions are dependent."""
    from scipy.stats import ks_2samp
    result = {}
    for country, ref in benchmark.groupby("country"):
        comparison = {}
        for col in [*FEATURES, "number_project"]:
            x, y = ref[col].dropna(), uz[col].dropna()
            lo, hi = x.quantile([.05, .95])
            comparison[col] = dict(reference_median=float(x.median()), reference_p05=float(lo),
                                   reference_p95=float(hi), uz_n=len(y),
                                   uz_median=float(y.median()) if len(y) else None,
                                   ks=float(ks_2samp(x, y, method="asymp").statistic) if len(y) else None,
                                   outside_p05_p95=float((y.lt(lo) | y.gt(hi)).mean()) if len(y) else None)
        result[country] = comparison
    return result
