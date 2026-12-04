"""Единый источник правды для страницы «Как работает UzBrias»: шкала, модели, покрытие данных.

Шкала (проверки, баллы, стадии, уровни, вес ML) берётся из ``bidrig/rules.py``, метрики моделей —
из ``metrics.json`` пайплайна. Если числа нет, в ответе ``None`` (интерфейс пишет «нет данных», а не 0).
Метрики, посчитанные на синтетических метках, сюда не попадают: показываются только метрики бенчмарка
на открытых размеченных данных Mendeley.
"""
from __future__ import annotations

from typing import Any

from bidrig import benchmark, ml_signal, rules

GROUPS = {
    "A": {"ru": "Процедура закупки", "uz": "Xarid tartibi"},
    "B": {"ru": "Цена и договор", "uz": "Narx va shartnoma"},
    "C": {"ru": "Связи участников", "uz": "Ishtirokchilar aloqalari"},
    "D": {"ru": "Победитель", "uz": "G‘olib"},
}
SOURCES = {
    "bids": {"ru": "Заявки и протокол лота", "uz": "Takliflar va lot bayonnomasi"},
    "owners": {"ru": "Учредители, руководители, состав комиссии", "uz": "Ta’sischilar, rahbarlar, komissiya tarkibi"},
    "deadlines": {"ru": "Даты объявления и подачи заявок", "uz": "E’lon va takliflar muddati sanalari"},
    "contacts": {"ru": "Телефоны, адреса, e-mail, IP участников", "uz": "Ishtirokchilar telefoni, manzili, e-mail, IP"},
    "spec": {"ru": "Техническое задание", "uz": "Texnik topshiriq"},
    "documents": {"ru": "Файлы заявок (автор, текст)", "uz": "Taklif fayllari (muallif, matn)"},
    "market": {"ru": "Рыночные цены", "uz": "Bozor narxlari"},
    "registry": {"ru": "Реестр юрлиц: дата регистрации, уставный фонд", "uz": "Yuridik shaxslar reyestri"},
    "tax": {"ru": "Список налоговых рисков", "uz": "Soliq xavfi ro‘yxati"},
    "activity": {"ru": "Виды деятельности (ОКЭД)", "uz": "Faoliyat turlari (IFUT)"},
    "capacity": {"ru": "Выручка и договоры фирмы", "uz": "Firma tushumi va shartnomalari"},
    "history": {"ru": "История лотов и решения инспекторов", "uz": "Lotlar tarixi va inspektor qarorlari"},
    "award": {"ru": "Итоги закупок заказчика", "uz": "Buyurtmachi xaridlari natijalari"},
    "contract": {"ru": "Договор и доп. соглашения", "uz": "Shartnoma va qo‘shimcha kelishuvlar"},
    "subcontracts": {"ru": "Договоры субподряда", "uz": "Subpudrat shartnomalari"},
    "communications": {"ru": "Ответы оператора связи (только законная проверка)",
                       "uz": "Aloqa operatori javoblari (faqat qonuniy tekshiruv)"},
}
PHASES = {rules.DURING: {"ru": "До подписания договора", "uz": "Shartnoma imzolanguncha"},
          rules.AFTER: {"ru": "После подписания", "uz": "Imzolangandan keyin"}}
COUNTRIES = {"Switzerland": {"ru": "Швейцария", "uz": "Shveytsariya"},
             "Japan": {"ru": "Япония", "uz": "Yaponiya"},
             "Italy": {"ru": "Италия", "uz": "Italiya"}}
METHODS = {
    "gradient_boosting": {"ru": "Градиентный бустинг (используется)", "uz": "Gradient busting (ishlatiladi)"},
    "logistic_regression": {"ru": "Логистическая регрессия", "uz": "Logistik regressiya"},
    "rule_based": {"ru": "Базовое правило Imhof (CV < 6 %, RD > 1)", "uz": "Imhof bazaviy qoidasi (CV < 6 %, RD > 1)"},
}
METRIC_KEYS = ("roc_auc", "pr_auc", "precision_at_50", "precision_at_100")


def _num(x: Any) -> float | None:
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def _metric_row(vals: dict | None, n_test: int | None) -> dict:
    vals = vals or {}
    row = {k: _num(vals.get(k)) for k in METRIC_KEYS}
    # precision@k при n_test < k равна доле картелей во всей выборке — это не метрика ранжирования
    for k in (50, 100):
        if n_test is not None and n_test < k:
            row[f"precision_at_{k}"] = None
    return row


def scale(metrics: dict) -> dict:
    uz = (metrics or {}).get("uzbekistan") or {}
    stats = uz.get("checks") or {}
    checks = []
    for c in rules.CHECKS.values():
        st = stats.get(c.id) or {}
        computed = st.get("computed")
        checks.append({
            "id": c.id, "group": c.id[0], "phase": c.phase, "points": c.points, "enabled": c.enabled,
            "title": {"ru": c.title_ru, "uz": c.title_uz}, "law": c.law,
            "source": c.source, "source_name": SOURCES.get(c.source, {"ru": c.source, "uz": c.source}),
            "computed": computed, "fired": st.get("fired"), "rate": _num(st.get("rate")),
            "status": "off" if not c.enabled else (
                None if computed is None else ("works" if computed > 0 else "waits_for_data")),
        })
    return {
        "checks": checks,
        "groups": GROUPS,
        "phases": {p: {**PHASES[p], "n_checks": len(rules.PHASE_CHECKS[p]),
                       "points": sum(c.points for c in rules.PHASE_CHECKS[p])} for p in PHASES},
        "levels": [{"id": name, "min": low, "name": dict(zip(("ru", "uz"), rules.LEVEL_NAMES[name]))}
                   for name, low in rules.LEVELS],
        "ml_points": rules.ML_POINTS,
        "formula": {
            "ru": (f"Балл лота = больший из двух баллов по правилам × {(100 - rules.ML_POINTS) / 100:.2f}".replace(".", ",")
                   + f" + ML-сигнал × {rules.ML_POINTS}. Если ML-сигнала нет — только правила."),
            "uz": (f"Lot bali = qoidalar bo‘yicha ikki balldan kattasi × {(100 - rules.ML_POINTS) / 100:.2f}".replace(".", ",")
                   + f" + ML signali × {rules.ML_POINTS}. ML signali bo‘lmasa — faqat qoidalar."),
        },
        "dataset": uz.get("dataset"),
        "customized": bool(uz.get("criteria_customized")),
    }


def n_enabled() -> int:
    return sum(len(v) for v in rules.PHASE_CHECKS.values())


def bid_model(metrics: dict) -> dict | None:
    loco = (metrics or {}).get("leave_one_country_out") or {}
    if not loco:
        return None
    uz = metrics.get("uzbekistan") or {}
    params = {**benchmark.BOOSTING_DEFAULTS, **benchmark.BOOSTING_PARAMS}  # без импорта sklearn
    countries = []
    for country, info in loco.items():
        n_test = info.get("n_test")
        within = (metrics.get("group_kfold") or {}).get(country) or {}
        countries.append({
            "country": country, "name": COUNTRIES.get(country, {"ru": country, "uz": country}),
            "n_rows": n_test, "positives": info.get("positives"), "prevalence": _num(info.get("prevalence")),
            "n_train": info.get("n_train"),
            "methods": {m: _metric_row(v, n_test) for m, v in (info.get("models") or {}).items()},
            "within_country": None if within.get("status") != "evaluated" else {
                "n_test": within.get("n_test"),
                "methods": {m: _metric_row(v, within.get("n_test")) for m, v in (within.get("models") or {}).items()}},
            "within_country_reason": within.get("reason"),
        })
    n_rows = sum(c["n_rows"] or 0 for c in countries)
    positives = sum(c["positives"] or 0 for c in countries)
    ml = uz.get("ml") or {}
    return {
        "id": "bid_screens",
        "name": {"ru": "Модель ставок", "uz": "Takliflar modeli"},
        "task": {"ru": "Находит тройки участников, чьи ставки по форме похожи на ставки доказанных картелей.",
                 "uz": "Takliflari isbotlangan kartellar takliflariga o‘xshash ishtirokchilar uchligini topadi."},
        "algorithm": {
            "name": "HistGradientBoostingClassifier (scikit-learn)",
            "params": {k: params.get(k) for k in ("max_iter", "max_leaf_nodes", "l2_regularization", "learning_rate")},
            "features": len(benchmark.FEATURES),
            "feature_names": [{"id": f, **ml_signal.feature_name(f)} for f in benchmark.FEATURES],
            "explain": "TreeSHAP",
        },
        "data": {
            "source": metrics.get("source"), "label": metrics.get("label"), "unit": metrics.get("unit"),
            "n_rows": n_rows or None, "positives": positives or None,
            "countries": [c["country"] for c in countries], "period": None,
        },
        "validation": {
            "method": "leave_one_country_out",
            "aggregation": metrics.get("aggregation"),
            "group_kfold": metrics.get("group_kfold_method"),
        },
        "macro": {m: _metric_row(v, None) for m, v in (metrics.get("models") or {}).items()},
        "countries": countries,
        "methods": METHODS,
        "deployment_model": metrics.get("deployment_model"),
        "effect": {"points": rules.ML_POINTS, "min_joint_lots": ml.get("min_joint_lots", ml_signal.ML_MIN_LOTS),
                   "lots_with_signal": ml.get("lots_with_signal"), "n_lots": uz.get("n_catalog"),
                   "applied": ml.get("model_applied")},
    }


def coverage(store) -> dict:
    uz = (store.metrics or {}).get("uzbekistan") or {}
    t = store.tenders
    computed = None
    if {"computed_during", "computed_after"} <= set(t.columns) and len(t):
        computed = float(((t.computed_during.fillna(0) + t.computed_after.fillna(0)) / max(1, n_enabled())).mean())
    return {
        "dataset": uz.get("dataset"), "source": uz.get("source"),
        "n_lots": len(t), "n_bids": len(store.bids) if store.bids is not None else None,
        "n_companies": len(store.companies), "period": uz.get("period"), "generated_at": uz.get("generated_at"),
        "checks_computed_share": computed, "n_checks": n_enabled(),
        "labels_available": bool(uz.get("labels_available", False)),
    }


def limitations(metrics: dict) -> dict:
    uz = (metrics or {}).get("uzbekistan") or {}
    ml = uz.get("ml") or {}
    shift = metrics.get("distribution_shift")
    shift_summary = None
    if isinstance(shift, dict) and shift:
        shift_summary = {}
        for country, cols in shift.items():
            ks = sorted(v["ks"] for v in cols.values() if isinstance(v, dict) and _num(v.get("ks")) is not None)
            shift_summary[country] = {"median_ks": ks[len(ks) // 2] if ks else None, "n_features": len(ks)}
    return {"labels_available": bool(uz.get("labels_available", False)),
            "training_countries": list(((metrics or {}).get("leave_one_country_out") or {}).keys()),
            "distribution_shift": shift_summary,
            "lots_with_ml": ml.get("lots_with_signal"), "n_lots": uz.get("n_catalog"),
            "dataset": uz.get("dataset")}


def build(store) -> dict:
    m = store.metrics or {}
    model = bid_model(m)
    return {"scale": scale(m), "models": [model] if model else [], "coverage": coverage(store),
            "limitations": limitations(m)}


def _fmt(x: float | None, pct: bool = False) -> str:
    if x is None:
        return "нет данных"
    return f"{100 * x:.1f} %".replace(".", ",") if pct else f"{x:.2f}".replace(".", ",")


def model_card_md(payload: dict) -> str:
    """Model card в Markdown из того же ответа /methodology (числа не дублируются вручную)."""
    sc, cov, lim = payload["scale"], payload["coverage"], payload["limitations"]
    lines = ["# UzBrias — карточка модели (model card)", "",
             f"Данные: {cov.get('source') or 'нет данных'}. Сборка: {cov.get('generated_at') or 'нет данных'}.", "",
             "## Назначение", "",
             "Очередь проверки государственных закупок для инспекторов Комитета по развитию конкуренции. "
             "Балл — повод для проверки инспектором, а не доказательство сговора.", "",
             "## Как считается балл", "", sc["formula"]["ru"], "",
             "Уровни: " + ", ".join(f"{lv['name']['ru']} — от {lv['min']}" for lv in sc["levels"]) + ".", "",
             "Частота срабатывания посчитана на текущем наборе: "
             + {"synthetic": "демо-набор, выдуманные данные.", "committee": "данные Комитета."}.get(
                 cov.get("dataset"), "открытые данные площадки."),
             "", "| ID | Проверка | Баллы | Стадия | Данные | Срабатывает |", "|---|---|---|---|---|---|"]
    for c in sc["checks"]:
        if not c.get("enabled", True):
            lines.append(f"| {c['id']} | {c['title']['ru']} | отключена | {PHASES[c['phase']]['ru']} | — | — |")
            continue
        lines.append(f"| {c['id']} | {c['title']['ru']} | {c['points']} | {PHASES[c['phase']]['ru']} | "
                     f"{c['source_name']['ru']} | {_fmt(c['rate'], pct=True)} |")
    for mdl in payload["models"]:
        d = mdl["data"]
        lines += ["", f"## {mdl['name']['ru']}", "", mdl["task"]["ru"], "",
                  f"- Алгоритм: {mdl['algorithm']['name']}, параметры {mdl['algorithm']['params']}, "
                  f"{mdl['algorithm']['features']} признаков, объяснения {mdl['algorithm']['explain']}.",
                  f"- Данные обучения: {d['source']} — {d['n_rows']} коалиций (из них картелей {d['positives']}), "
                  f"страны: {', '.join(COUNTRIES.get(c, {'ru': c})['ru'] for c in d['countries'])}.",
                  "- Проверка: leave-one-country-out — модель учится на двух странах и проверяется на третьей.",
                  f"- Влияние на балл: до {mdl['effect']['points']} баллов из 100; сигнал есть у "
                  f"{mdl['effect']['lots_with_signal']} из {mdl['effect']['n_lots']} лотов.", "",
                  "| Тестовая страна | Метод | ROC-AUC | PR-AUC | Precision@50 | Precision@100 |",
                  "|---|---|---|---|---|---|"]
        for c in mdl["countries"]:
            for method, row in c["methods"].items():
                lines.append(f"| {c['name']['ru']} | {METHODS.get(method, {'ru': method})['ru']} | "
                             + " | ".join(_fmt(row[k]) for k in METRIC_KEYS) + " |")
    lines += ["", "## Ограничения", "",
              "- В Узбекистане нет подтверждённых меток сговора: качество на узбекских данных не измерено.",
              "- Модель ставок обучена на картелях " + ", ".join(
                  COUNTRIES.get(c, {"ru": c})["ru"] for c in lim["training_countries"]) + ".",
              "- Из-за законного предела скидки ставки часто одинаковые — у таких лотов ML-сигнала нет.",
              "- Поэтому основа балла — проверки по закону; ML — один из сигналов. "
              "Модель будет дообучаться на решениях инспекторов."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":   # python -m app.methodology -> ML/MODEL_CARD.md из текущих артефактов
    from pathlib import Path

    from app.data import clean, load_store

    target = Path(__file__).resolve().parents[2] / "ML" / "MODEL_CARD.md"
    target.write_bytes(model_card_md(clean(build(load_store()))).encode("utf-8"))
    print(f"written {target}")
