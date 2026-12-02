"""Generate, train and publish the contract artifacts for the dashboard."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
import numpy as np

from .features import FEATURES, feature_table
from .graph import build_graph, company_scores, find_groups
from .io import load_data
from .model import train_benchmark
from .scoring import score_features
from .synth import DEFAULT_SEED, write_data


def save_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8")


def run_pipeline(data="data", out="artifacts", regen=False, n_tenders=3000, n_companies=150,
                 seed=DEFAULT_SEED, mapping=None):
    data, out = Path(data), Path(out)
    inputs = [data / f"{name}.csv" for name in ["tenders", "bids", "companies"]]
    if regen or not any(p.exists() for p in inputs):
        write_data(data, n_tenders=n_tenders, n_companies=n_companies, seed=seed)
    tenders, bids, companies = load_data(data, mapping=mapping)
    x, events = feature_table(bids, tenders, companies)
    bundle, metrics, test_ids = train_benchmark(x, tenders, events, seed)
    scores, shap_values = score_features(bundle, x, tenders)
    importance = np.abs(shap_values[x.index.isin(test_ids)]).mean(axis=0)
    metrics["feature_importance"] = dict(sorted(zip(FEATURES, importance), key=lambda it: -it[1]))
    metrics["importance_method"] = "mean_absolute_TreeSHAP_on_test"
    metrics["seed"] = seed
    groups = find_groups(build_graph(events, companies), events, seed)
    firms = company_scores(bids, companies, scores, groups)
    reasons = scores.set_index("tender_id").explanation.to_dict()
    # Persist unlabeled observed outcomes for as-of scoring. The benchmark above
    # is already complete and neither estimator nor threshold is refit.
    bundle.update(history=events, companies=companies)
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out) as stage:
        stage = Path(stage)
        scores.drop(columns="explanation").to_csv(stage / "tender_scores.csv", index=False)
        firms.to_csv(stage / "company_scores.csv", index=False)
        save_json(stage / "cartel_groups.json", groups)
        save_json(stage / "explanations.json", reasons)
        joblib.dump(bundle, stage / "model.joblib", compress=3)
        save_json(stage / "metrics.json", metrics)
        for name in ["model.joblib", "cartel_groups.json", "explanations.json", "company_scores.csv",
                     "tender_scores.csv", "metrics.json"]:
            (stage / name).replace(out / name)
    return metrics


def run_real_pipeline(data="Uzbek_BRIAS_Data", out="artifacts_real", seed=DEFAULT_SEED):
    from . import benchmark
    from .real import load_real
    from . import rules
    from .real_scoring import WEIGHTS, company_table, score_catalog

    tables = load_real(data)
    training = benchmark.load_benchmark(Path(data) / "data/raw/benchmark")
    model, metrics = benchmark.train_benchmark(training, seed)
    scores, groups, reasons, bids, triple_screens = score_catalog(*tables, model)
    firms = company_table(tables[2], bids, scores, groups)
    metrics["distribution_shift"] = benchmark.distribution_shift(training, triple_screens)
    metrics["uzbekistan"] = dict(labels_available=False, performance=None,
                                 note="На узбекских данных меток сговора нет. Балл задаёт очередь проверки.",
                                 n_catalog=len(scores), n_scored=int(scores.risk_score.count()),
                                 risk_levels=scores.risk_level.value_counts().to_dict(),
                                 n_bids=len(bids), groups_by_type={kind: sum(g["type"] == kind for g in groups)
                                                                  for kind in ["pair", "triple"]},
                                 ml_triples=sum(g["ml"] is not None for g in groups),
                                 mode="retrospective", scale="UzBrias v1.1, 0-100", group_caps=rules.GROUP_CAPS,
                                 thresholds=dict(medium=25, high=50), critical=["C1", "D3", "D6"],
                                 checks_fired=scores.checks_fired.str.split(",").explode().replace("", None).dropna()
                                 .value_counts().to_dict(),
                                 legacy_weights=WEIGHTS)
    bundle = dict(source="real", estimator=model, features=benchmark.FEATURES, catalog=tables)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out) as tmp:
        stage = Path(tmp)
        for name, frame in [("tender_scores", scores), ("company_scores", firms), ("bids_enriched", bids)]:
            frame.to_csv(stage / f"{name}.csv", index=False)
        for name, obj in [("cartel_groups", groups), ("explanations", reasons), ("metrics", metrics)]:
            save_json(stage / f"{name}.json", obj)
        joblib.dump(bundle, stage / "model.joblib", compress=3)
        for path in sorted(stage.iterdir()):
            path.replace(out / path.name)
    return metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=["real", "synth"], default="real")
    parser.add_argument("--data", help="Корень Uzbek_BRIAS_Data либо папка синтетических CSV")
    parser.add_argument("--out", help="Для real по умолчанию artifacts_real, для synth — artifacts")
    parser.add_argument("--regen", action="store_true")
    parser.add_argument("--n-tenders", type=int, default=3000)
    parser.add_argument("--n-companies", type=int, default=150)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--mapping", type=Path, help="JSON со словарями имён колонок исходных CSV")
    args = vars(parser.parse_args())
    if args.pop("source") == "real":
        if args["regen"] or args["mapping"]:
            parser.error("--regen и --mapping применяются только с --source synth")
        metrics = run_real_pipeline(args["data"] or "Uzbek_BRIAS_Data", args["out"] or "artifacts_real", args["seed"])
        for country, row in metrics["leave_one_country_out"].items():
            print(f"Leave-one-country-out {country}: ROC-AUC {row['models']['gradient_boosting']['roc_auc']:.3f}")
        print(metrics["uzbekistan"]["note"])
        return
    args["data"] = args["data"] or "data"
    args["out"] = args["out"] or "artifacts"
    if args["mapping"]:
        args["mapping"] = json.loads(args["mapping"].read_text(encoding="utf-8"))
    metrics = run_pipeline(**args)
    print("Модель, выбранная на валидации:", metrics["best_model"])
    print("Метод                ROC-AUC   PR-AUC     P@50    P@100       F1")
    for name, row in metrics["models"].items():
        print(f"{name:19} " + " ".join(f"{row[key]:8.3f}" for key in
              ["roc_auc", "pr_auc", "precision_at_50", "precision_at_100", "f1"]))


if __name__ == "__main__":
    main()

