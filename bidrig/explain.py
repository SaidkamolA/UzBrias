"""Signed top-five TreeSHAP explanations in the selected model's native units."""
import numpy as np
import shap

from .features import FEATURES

LABELS = {
    "bid_cv": "Коэффициент вариации цен", "bid_kurtosis": "Эксцесс цен",
    "bid_skewness": "Асимметрия распределения цен", "bid_spread": "Размах цен к минимуму",
    "relative_distance": "Разрыв двух минимальных цен в стандартных отклонениях проигравших",
    "rd_available": "Возможность рассчитать относительную дистанцию",
    "winning_price_ratio": "Цена победителя к начальной цене",
    "price_estimate_available": "Наличие начальной цены", "first_second_gap": "Разрыв двух минимальных цен",
    "n_bidders": "Число участников", "shared_director_share": "Доля участников с общим директором",
    "shared_address_share": "Доля участников с общим адресом",
    "shared_phone_share": "Доля участников с общим телефоном",
    "affiliated_share": "Доля участников с совпадением реквизитов",
    "submission_span_minutes": "Интервал между первой и последней заявками",
    "min_submission_gap_minutes": "Кратчайший интервал между заявками",
    "winner_prior_win_rate": "Историческая доля побед победителя со сглаживанием",
    "mean_prior_win_rate": "Средняя историческая доля побед участников со сглаживанием",
    "max_pair_frequency": "Наибольшая доля совместных торгов пары со сглаживанием",
    "chronic_loser_share": "Доля участников с редкими победами в прошлых торгах",
    "market_rotation": "Частота чередования победителей у заказчика в категории",
    "absent_regular_frequency": "Прежняя частота участия самого активного из отсутствующих поставщиков",
}
PERCENT = {"bid_cv", "bid_spread", "winning_price_ratio", "first_second_gap", "affiliated_share",
           "shared_director_share", "shared_address_share", "shared_phone_share", "winner_prior_win_rate",
           "mean_prior_win_rate", "max_pair_frequency", "chronic_loser_share", "market_rotation",
           "absent_regular_frequency"}


def display(key, value):
    if key in PERCENT:
        return f"{value:.1%}"
    if key.endswith("_minutes"):
        return f"{value:.0f} мин"
    if key.endswith("_available"):
        return "да" if value >= .5 else "нет"
    if key == "n_bidders":
        return f"{value:g}"
    return f"{value:.2f}"


def contributions(bundle, x):
    model = bundle["estimator"]
    if bundle["name"] == "rule_based":
        model = model.shap_model()
    values = np.asarray(shap.TreeExplainer(model).shap_values(x))
    # Shorter expected paths mean higher isolation risk.
    if bundle["name"] == "isolation_forest":
        values = -values
    return values


def explanations(bundle, x, categories, values):
    output = {}
    for i, (tid, row) in enumerate(x.iterrows()):
        category = categories.get(tid)
        ref = bundle["category_reference"].get(category)
        scope = "по категории" if ref is not None else "по всем категориям"
        ref = bundle["reference"] if ref is None else ref
        items = []
        for j in np.argsort(-np.abs(values[i]), kind="stable")[:5]:
            key = FEATURES[j]
            value, effect = float(row[key]), float(values[i, j])
            direction = "повышает" if effect > 0 else "снижает" if effect < 0 else "не меняет"
            detail = f"{LABELS[key]} — {display(key, value)} (медиана {scope} на обучении {display(key, ref[key])})"
            if key == "winning_price_ratio" and not row.price_estimate_available:
                detail = "Начальная цена отсутствует, подставлена медиана обучения"
            if key == "relative_distance" and not row.rd_available:
                detail = "Относительная дистанция не определена из-за числа или совпадения цен проигравших"
            items.append(dict(feature=key, value=value, contribution=effect,
                              text=f"{detail}. Признак {direction} оценку риска."))
        output[tid] = items
    return output

