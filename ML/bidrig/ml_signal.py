"""ML signal of a lot: the cartel-screen boosting model applied to trios of bidders.

The model (bidrig.benchmark, HistGradientBoosting) is trained on labelled cartel periods from Switzerland,
Japan and Italy (Mendeley x8jwmbcpgn.1). Its unit is a coalition of three firms: price screens (variation,
skewness, relative distance, spread, ...) are computed on every tender the three firms bid in together and
summarised by min / max / mean / median.

For a lot we take every trio of its admitted bidders that has at least ML_MIN_LOTS joint lots with a real
price contrast (not identical bids), score the trio, and keep the trio with the highest probability.
A lot without such a trio has no ML signal ("na"): it is never treated as zero risk (bidrig.rules.combine).
Every signal carries TreeSHAP contributions (log-odds), so the inspector sees which screens drove it.
"""
from __future__ import annotations

from collections import defaultdict
from itertools import combinations

import numpy as np
import pandas as pd

from .benchmark import FEATURES
from .coalitions import model_outputs, screens, summarize

ML_MIN_LOTS = 3          # joint lots with a price contrast a trio needs before the model is applied
FLAT = 1e-4              # relative price range below which a book counts as flat (no contrast)

SCREEN_NAMES = {
    "cvbid": ("разброс ставок (коэффициент вариации)", "takliflar tarqoqligi (variatsiya koeffitsiyenti)"),
    "skew1": ("асимметрия ставок", "takliflar asimmetriyasi"),
    "RD1": ("разрыв между двумя лучшими ставками к разбросу остальных", "ikki eng yaxshi taklif orasidagi farq"),
    "RDnorm": ("разрыв между двумя лучшими ставками к среднему шагу", "eng yaxshi ikki taklif farqi o‘rtacha qadamga"),
    "RDalter": ("разрыв к шагу проигравших", "yutqazganlar qadamiga nisbatan farq"),
    "Diffperc": ("разрыв между двумя лучшими ставками, %", "eng yaxshi ikki taklif farqi, %"),
    "Spread": ("размах ставок к минимальной", "takliflar oralig‘i eng kichigiga nisbatan"),
    "Kolmo_stat": ("отклонение ставок от равномерного шага", "takliflarning tekis qadamdan og‘ishi"),
}
STAT_NAMES = {"min": ("минимум", "minimum"), "max": ("максимум", "maksimum"),
              "mean": ("среднее", "o‘rtacha"), "median": ("медиана", "mediana")}


def feature_name(feature: str) -> dict:
    """Plain-language name of a benchmark feature such as 'median3cvbid' in ru and uz."""
    stat, screen = feature.split("3", 1)
    ru, uz = SCREEN_NAMES.get(screen, (screen, screen))
    return {"ru": f"{ru}: {STAT_NAMES[stat][0]} по совместным лотам",
            "uz": f"{uz}: qo‘shma lotlar bo‘yicha {STAT_NAMES[stat][1]}"}


def lot_signals(bids: pd.DataFrame, model, min_lots: int = ML_MIN_LOTS) -> dict:
    """bids: tender_id, company_stir, bid_price_uzs, is_disqualified (optional).
    Returns {tender_id: {score, members, n_lots, base_log_odds, top_shap, remaining_log_odds}}."""
    if model is None or bids is None or bids.empty:
        return {}
    b = bids[["tender_id", "company_stir", "bid_price_uzs"]].copy()
    if "is_disqualified" in bids:
        b = b[~bids["is_disqualified"].astype(str).str.lower().isin(["true", "1"])]
    b = b.dropna(subset=["bid_price_uzs"])
    b = b[b.bid_price_uzs > 0]
    b["tender_id"], b["company_stir"] = b.tender_id.astype(str), b.company_stir.astype(str)
    b = b.drop_duplicates(["tender_id", "company_stir"])

    books, trio_lots = {}, defaultdict(list)
    for tid, book in b.groupby("tender_id", sort=True):
        prices = book.set_index("company_stir").bid_price_uzs.sort_index()
        if len(prices) < 3:
            continue
        books[tid] = (prices / prices.max()).to_dict()
        for trio in combinations(prices.index, 3):
            p = [books[tid][m] for m in trio]
            if np.ptp(p) / min(p) > FLAT:
                trio_lots[trio].append(tid)
    usable = {k: v for k, v in trio_lots.items() if len(v) >= min_lots}
    if not usable:
        return {}

    keys, rows = [], []
    ids = {trio: i for i, trio in enumerate(usable)}
    for trio, tids in usable.items():
        for tid in tids:
            keys.append(ids[trio])
            rows.append([books[tid][m] for m in trio])
    values = screens(rows)
    matrix = summarize(values, pd.Series(keys, index=values.index))
    matrix = matrix.reindex(columns=FEATURES)
    outputs = model_outputs(model, matrix)

    best = {}
    for trio, gid in ids.items():
        out = outputs[gid]
        for tid in usable[trio]:
            if tid not in best or out["score"] > best[tid]["score"]:
                best[tid] = {"score": out["score"], "members": list(trio), "n_lots": len(usable[trio]),
                             "base_log_odds": out["shap_base_log_odds"],
                             "remaining_log_odds": out["remaining_log_odds"],
                             "top_shap": [{"feature": s["feature"], "value": s["value"],
                                           "contribution": s["contribution"], "name": feature_name(s["feature"])}
                                          for s in out["top_shap"]]}
    return best


# ------------------------------------------------------------------------------------------ explanation in points
# What each screen measures, in plain words, and which direction is typical for cartels in the training data
# (the direction itself is read from the training medians, these texts only describe the screen).
SCREEN_HELP = {
    "cvbid": ("насколько сильно различаются ставки участников",
              "ishtirokchilar takliflari bir-biridan qanchalik farq qilishi"),
    "skew1": ("насколько несимметрично расположены ставки", "takliflar qanchalik nosimmetrik joylashgani"),
    "RD1": ("разрыв между победителем и вторым участником по сравнению с разбросом остальных ставок",
            "g‘olib va ikkinchi ishtirokchi orasidagi farq qolgan takliflar tarqoqligiga nisbatan"),
    "RDnorm": ("разрыв между двумя лучшими ставками по сравнению со средним шагом между ставками",
               "eng yaxshi ikki taklif orasidagi farq takliflar orasidagi o‘rtacha qadamga nisbatan"),
    "RDalter": ("разрыв между двумя лучшими ставками по сравнению с шагом между проигравшими",
                "eng yaxshi ikki taklif orasidagi farq yutqazganlar orasidagi qadamga nisbatan"),
    "Diffperc": ("на сколько процентов вторая ставка выше победной", "ikkinchi taklif g‘olib taklifdan necha foiz yuqori"),
    "Spread": ("разница между самой высокой и самой низкой ставкой", "eng yuqori va eng past taklif orasidagi farq"),
    "Kolmo_stat": ("насколько ставки отходят от равномерного шага", "takliflar tekis qadamdan qanchalik chetga chiqishi"),
}


def feature_reference(training: pd.DataFrame) -> dict:
    """Medians of every model feature among cartel and competitive coalitions of the training data."""
    out = {}
    for f in FEATURES:
        cartel = training.loc[training.cartelperiod == 1, f].dropna()
        honest = training.loc[training.cartelperiod == 0, f].dropna()
        out[f] = {"cartel_median": float(cartel.median()) if len(cartel) else None,
                  "competitive_median": float(honest.median()) if len(honest) else None}
    return out


def _sigmoid(x: float) -> float:
    return float(1 / (1 + np.exp(-x)))


def _fmt(x) -> str:
    if x is None:
        return "—"
    return f"{x:,.2f}".replace(",", " ").replace(".", ",")


def ml_criteria(signal: dict, points_max: float, reference: dict | None = None) -> dict:
    """The ML points of a lot split by criterion (feature), so the rows add up exactly to the ML points.

    TreeSHAP is additive in log-odds: p = sigmoid(base + sum(phi)). The model's starting value sigmoid(base)
    gives points_max * sigmoid(base) points; the rest, points_max * (p - sigmoid(base)), is split between
    the features in proportion to their SHAP values (the top features one by one, the others together)."""
    reference = reference or {}
    p = float(signal["score"])
    p0 = _sigmoid(signal["base_log_odds"])
    phis = [s["contribution"] for s in signal["top_shap"]] + [signal["remaining_log_odds"]]
    total = sum(phis)
    delta = points_max * (p - p0)

    def share(phi):
        return delta * phi / total if abs(total) > 1e-9 else 0.0

    rows = []
    for s in signal["top_shap"]:
        f = s["feature"]
        screen = f.split("3", 1)[1]
        ref = reference.get(f) or {}
        cm, hm, v = ref.get("cartel_median"), ref.get("competitive_median"), s.get("value")
        closer = None
        if v is not None and cm is not None and hm is not None and cm != hm:
            closer = "cartel" if abs(v - cm) < abs(v - hm) else "competitive"
        up = s["contribution"] > 0
        why_ru = (f"Показатель — {SCREEN_HELP.get(screen, ('', ''))[0]}. Значение у этой тройки {_fmt(v)}"
                  + (f"; у картелей в обучающих данных обычно {_fmt(cm)}, на честных торгах {_fmt(hm)}" if closer else "")
                  + (". Ближе к картелям — поэтому повышает балл." if closer == "cartel" and up else
                     ". Ближе к честным торгам — поэтому понижает балл." if closer == "competitive" and not up else
                     ". Модель повышает балл с учётом других показателей." if up else
                     ". Модель понижает балл с учётом других показателей."))
        why_uz = (f"Ko‘rsatkich — {SCREEN_HELP.get(screen, ('', ''))[1]}. Bu uchlikdagi qiymat {_fmt(v)}"
                  + (f"; o‘quv ma’lumotlarida kartellarda odatda {_fmt(cm)}, halol savdolarda {_fmt(hm)}" if closer else "")
                  + (". Kartellarga yaqinroq — shuning uchun ballni oshiradi." if closer == "cartel" and up else
                     ". Halol savdolarga yaqinroq — shuning uchun ballni pasaytiradi." if closer == "competitive" and not up else
                     ". Model boshqa ko‘rsatkichlarni hisobga olib ballni oshiradi." if up else
                     ". Model boshqa ko‘rsatkichlarni hisobga olib ballni pasaytiradi."))
        rows.append({"feature": f, "name": s["name"], "value": v, "cartel_median": cm, "competitive_median": hm,
                     "closer_to": closer, "shap": s["contribution"], "points": round(share(s["contribution"]), 2),
                     "why": {"ru": why_ru, "uz": why_uz}})
    return {
        "points_max": points_max,
        "points": round(points_max * p, 2),
        "base_points": round(points_max * p0, 2),
        "other_points": round(share(signal["remaining_log_odds"]), 2),
        "n_other_features": len(FEATURES) - len(signal["top_shap"]),
        "criteria": rows,
    }
