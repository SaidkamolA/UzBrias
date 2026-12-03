"""Обучение классификатора намерений и метрики на отложенной выборке.

    python -m app.intents.train

Сохраняет ML/artifacts/intent_model.joblib и ML/artifacts/intent_metrics.json (accuracy, macro-F1, матрица ошибок).
"""

from __future__ import annotations

import json
import sys

from app.intents import HERE, INTENTS, MODEL_PATH, make_pipeline, read_csv


def main() -> int:
    import joblib
    from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score

    x_train, y_train = read_csv(HERE / "train.csv")
    x_test, y_test = read_csv(HERE / "test.csv")
    m = make_pipeline().fit(x_train, y_train)
    pred = m.predict(x_test)
    labels = [c for c in INTENTS if c in set(y_train) | set(y_test)]
    metrics = {
        "n_train": len(x_train), "n_test": len(x_test), "classes": labels,
        "accuracy": round(float(accuracy_score(y_test, pred)), 4),
        "macro_f1": round(float(f1_score(y_test, pred, average="macro")), 4),
        "confusion_matrix": {"labels": labels, "rows_true_cols_pred": confusion_matrix(y_test, pred, labels=labels).tolist()},
        "per_class": {k: {mk: round(float(mv), 4) for mk, mv in v.items()}
                      for k, v in classification_report(y_test, pred, labels=labels, output_dict=True,
                                                        zero_division=0).items() if k in labels},
        "errors": [{"text": t, "true": a, "pred": b} for t, a, b in zip(x_test, y_test, pred) if a != b][:30],
    }
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(m, MODEL_PATH)
    out = MODEL_PATH.parent / "intent_metrics.json"
    out.write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"accuracy={metrics['accuracy']:.3f} macro-F1={metrics['macro_f1']:.3f} "
          f"(train {len(x_train)}, test {len(x_test)}) -> {MODEL_PATH}, {out}")
    for e in metrics["errors"]:
        print(f"  ошибка: {e['text']!r}: {e['true']} -> {e['pred']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
