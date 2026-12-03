"""Build the artifacts the API and the web app serve.

    python -m bidrig.pipeline                  # synthetic demo set data/synthetic -> artifacts_synthetic/ (default)
    python -m bidrig.pipeline --source real    # downloaded open data (data/external) -> artifacts_real/
    python -m bidrig.pipeline --source synth   # old ML generator for tests -> artifacts/
    python -m bidrig.pipeline --source committee --data data/committee [--mapping map.json]
                                               # real export in the data/synthetic contract -> artifacts_committee/
                                               # (first: python -m bidrig.normalize data/committee -- preflight)

Default paths are relative to the repository root, so the commands work from any folder.
"""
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

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "data/Uzbek_BRIAS_Data/data/raw/benchmark"


def _benchmark(seed):
    """The bid-screen model trained on the public cartel benchmark (none when the files are missing)."""
    from . import benchmark, ml_signal
    if not BENCH.exists():
        print(f"ВНИМАНИЕ: нет {BENCH}: ML-сигнала не будет, балл только по правилам")
        return None, {}
    training = benchmark.load_benchmark(BENCH)
    model, extra = benchmark.train_benchmark(training, seed)
    extra["feature_reference"] = ml_signal.feature_reference(training)
    return model, extra


def save_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8")


def run_pipeline(data="data", out="ML/artifacts", regen=False, n_tenders=3000, n_companies=150,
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


def run_real_pipeline(data="data/Uzbek_BRIAS_Data", out="ML/artifacts_real", seed=DEFAULT_SEED):
    """Score the downloaded public data (bidrig.sources -> data/external) with the presentation's two
    0-100 scores. The cartel benchmark (Swiss/Japanese/Italian public research data) is kept only for the
    /metrics endpoint; it is not used for the Uzbek scores."""
    from . import benchmark, ml_signal, uzbrias

    extra, model = {}, None
    bench = Path(data) / "data/raw/benchmark"
    if bench.exists():
        training = benchmark.load_benchmark(bench)
        model, extra = benchmark.train_benchmark(training, seed)
        extra["feature_reference"] = ml_signal.feature_reference(training)
    return uzbrias.build(out, metrics_extra=extra, model=model)


def run_synthetic_pipeline(data=None, out=ROOT / "ML/artifacts_synthetic", seed=DEFAULT_SEED):
    """Score the synthetic demo set (all 18 checks) + the ML signal of the benchmark model."""
    from . import synthetic

    model, extra = _benchmark(seed)
    return synthetic.build(out, data or synthetic.DATA, metrics_extra=extra, model=model)


def run_committee_pipeline(data, out=ROOT / "ML/artifacts_committee", seed=DEFAULT_SEED, mapping=None):
    """A real export in the data/synthetic contract (bidrig.normalize normalizes it). Same checks and model;
    the artifacts are marked dataset=committee, so the web app and the chat never call the data made up."""
    from . import synthetic

    model, extra = _benchmark(seed)
    return synthetic.build(out, data, metrics_extra=extra, model=model, dataset="committee", mapping=mapping)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=["synthetic", "committee", "real", "synth"], default="synthetic")
    parser.add_argument("--data", help="Корень Uzbek_BRIAS_Data либо папка синтетических CSV")
    parser.add_argument("--out", help="По умолчанию artifacts_synthetic / artifacts_real / artifacts")
    parser.add_argument("--regen", action="store_true")
    parser.add_argument("--n-tenders", type=int, default=3000)
    parser.add_argument("--n-companies", type=int, default=150)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--mapping", type=Path, help="JSON со словарями имён колонок исходных CSV")
    args = vars(parser.parse_args())
    src = args.pop("source")
    if src == "committee":
        if not args["data"]:
            parser.error("--source committee требует --data ПАПКА с выгрузкой (проверка: python -m bidrig.normalize ПАПКА)")
        mapping = json.loads(args["mapping"].read_text(encoding="utf-8")) if args["mapping"] else None
        metrics = run_committee_pipeline(args["data"], args["out"] or ROOT / "ML/artifacts_committee", args["seed"],
                                         mapping)
        uz = metrics["uzbekistan"]
        print(f"Lots: {uz['n_catalog']}, bids: {uz['n_bids']}, firms: {uz['n_companies']}, pairs: {uz['n_groups']}")
        if uz.get("criteria_customized"):
            print("Критерии: изменённые настройки из criteria.json (сброс — страница «Критерии» или удалить файл)")
        for w in uz["registers"].get("warnings", []):
            print("  ! " + w)
        return
    if src in ("real", "synthetic"):
        if args["regen"] or args["mapping"]:
            parser.error("--regen и --mapping применяются только с --source synth")
        if src == "real":
            metrics = run_real_pipeline(args["data"] or ROOT / "data/Uzbek_BRIAS_Data",
                                        args["out"] or ROOT / "ML/artifacts_real", args["seed"])
        else:
            metrics = run_synthetic_pipeline(args["data"], args["out"] or ROOT / "ML/artifacts_synthetic", args["seed"])
        for country, row in metrics.get("leave_one_country_out", {}).items():
            print(f"Leave-one-country-out {country}: ROC-AUC {row['models']['gradient_boosting']['roc_auc']:.3f}")
        uz = metrics["uzbekistan"]
        print(f"Lots: {uz['n_catalog']}, bids: {uz['n_bids']}, firms: {uz['n_companies']}, pairs: {uz['n_groups']}")
        if uz.get("criteria_customized"):
            print("Критерии: изменённые настройки из criteria.json (сброс — страница «Критерии» или удалить файл)")
        return
    args["data"] = args["data"] or "data"
    args["out"] = args["out"] or "ML/artifacts"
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

