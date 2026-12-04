"""Subset screens, contextual coalition evidence, and tree explanations."""
from collections import Counter, defaultdict
from itertools import combinations

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from .benchmark import FEATURES, SCREENS, STATS

SCREEN_RU = {"cvbid": "коэффициент вариации", "skew1": "асимметрия", "D": "абсолютный разрыв",
             "RD1": "разрыв к отклонению проигравших", "RDnorm": "разрыв к среднему шагу",
             "RDalter": "разрыв к шагу проигравших", "Diffperc": "разрыв к минимуму, %",
             "Spread": "размах к минимуму", "Kolmo_stat": "статистика Колмогорова по авторам"}
STAT_RU = {"min": "минимум", "max": "максимум", "mean": "среднее", "median": "медиана"}


def screens(prices):
    """Vectorized rows of two or three floor-normalized bids. Undefined ratios stay missing."""
    b = np.sort(np.asarray(prices, dtype=float), axis=1)
    n = b.shape[1]
    if n not in (2, 3):
        raise ValueError("Поддерживаются пары и тройки")
    sd, mean = b.std(axis=1, ddof=1), b.mean(axis=1)
    gap, span = b[:, 1] - b[:, 0], b[:, -1] - b[:, 0]
    # Exactly identical binary floats can nevertheless yield a nonzero machine SD.
    sd[span == 0] = 0
    with np.errstate(invalid="ignore", divide="ignore"):
        z = (b - mean[:, None]) / sd[:, None]
        skew = n / ((n - 1) * (n - 2)) * (z ** 3).sum(axis=1) if n > 2 else np.nan
        ks = np.abs(b / sd[:, None] - np.arange(1, n + 1) / (n + 1)).max(axis=1)
        rd = gap / b[:, 1:].std(axis=1, ddof=1) if n > 2 else np.nan
        alt = gap * (n - 2) / (b[:, -1] - b[:, 1]) if n > 2 else np.nan
        frame = pd.DataFrame(dict(cvbid=100 * sd / mean, skew1=skew, D=gap, RD1=rd,
                                  RDnorm=(n - 1) * gap / span, RDalter=alt, Diffperc=100 * gap / b[:, 0],
                                  Spread=span / b[:, 0], Kolmo_stat=ks))
    return frame.replace([np.inf, -np.inf], np.nan)


def summarize(frame, keys):
    agg = frame.groupby(keys, sort=False)[SCREENS].agg(STATS)
    agg.columns = [s + "3" + f for f, s in agg.columns]
    return agg


def model_outputs(model, matrix):
    import shap  # лениво: shap тянет sklearn (~5 с), а API импортирует модуль только ради summarize/screens
    with threadpool_limits(limits=1):
        scores = model.predict_proba(matrix[FEATURES])[:, 1]
        explainer = shap.TreeExplainer(model)
        phi = explainer.shap_values(matrix[FEATURES], check_additivity=False)
        base = float(np.asarray(explainer.expected_value).item())
        if not np.allclose(model.decision_function(matrix[FEATURES]), base + phi.sum(axis=1), atol=1e-6):
            raise ValueError("Вклады TreeSHAP не воспроизводят выход модели")
    result = {}
    for key, prob, values, (_, observed) in zip(matrix.index, scores, phi, matrix.iterrows()):
        top = []
        for j in np.argsort(-np.abs(values))[:5]:
            f = FEATURES[j]
            stat, screen = f.split("3", 1)
            top.append(dict(feature=f, value=finite(observed[f]), contribution=float(values[j]),
                            text=f"{STAT_RU[stat].capitalize()} по совместным лотам — {SCREEN_RU[screen]}"))
        result[key] = dict(score=float(prob), shap_base_log_odds=base, top_shap=top,
                           remaining_log_odds=float(values.sum() - sum(x["contribution"] for x in top)))
    return result


def finite(value):
    return float(value) if pd.notna(value) and np.isfinite(value) else None


def build_coalitions(tenders, bids, model):
    lots = tenders.set_index("tender_id").to_dict("index")
    books = {}
    shared = defaultdict(list)
    for tid, book in bids.groupby("tender_id", sort=True):
        rows = book[~book.is_disqualified].set_index("company_stir").sort_index()
        books[tid] = (rows.bid_to_floor.to_dict(), len(book), set(rows.index[
            np.isclose(rows.bid_amount, rows.starting_price_uzs, rtol=0, atol=.01)
            & ~rows.is_winner & rows.bid_amount.gt(lots[tid]["winning_price_uzs"])]))
        for size in (2, 3):
            for members in combinations(rows.index, size):
                shared[members].append(tid)

    groups, shift_rows = [], []
    for size in (2, 3):
        keys, prices = [], []
        candidates = {key: tids for key, tids in shared.items() if len(key) == size and len(tids) >= size}
        for key, tids in candidates.items():
            for tid in tids:
                keys.append(key)
                prices.append([books[tid][0][member] for member in key])
        if not keys:
            continue
        values = screens(prices)
        # Factorize tuples explicitly: grouping by a list of tuples is ambiguous in pandas.
        ids = {key: i for i, key in enumerate(candidates)}
        index = pd.Series([ids[key] for key in keys], index=values.index)
        all_screens = summarize(values, index)
        # Near-flat books (including ties at the legal floor) have no usable price contrast.
        informative = np.ptp(prices, axis=1) > .0001
        counts = index[informative].value_counts()
        ml_outputs, all_predictions = {}, {}
        if size == 3:
            for key, gid in ids.items():
                shift_rows.append(dict(all_screens.loc[gid], number_project=len(candidates[key])))
            # Direct benchmark transfer on all joint auctions, retained for audit only.
            # The operational ML component below requires repeated price contrast.
            varying = all_screens.loc[all_screens.index.isin(counts.index)]
            if not varying.empty:
                with threadpool_limits(limits=1):
                    all_predictions = dict(zip(varying.index, model.predict_proba(varying[FEATURES])[:, 1]))
            usable = summarize(values[informative], index[informative])
            usable = usable.loc[usable.index.isin(counts[counts >= 3].index)]
            if not usable.empty:
                ml_outputs = model_outputs(model, usable)
        for key, tids in candidates.items():
            gid = ids[key]
            # Repeated directed roles must involve the observed winner and the same start-price bidder
            # at the same customer. Dilute ambiguous co-occurrences in larger fields.
            roles, exact, wins = Counter(), Counter(), Counter()
            role_lots = defaultdict(list)
            for tid in tids:
                row = lots[tid]
                buyer, winner = row["customer_stir"], row["winner_stir"]
                if pd.isna(buyer):
                    continue
                _, n_bids, at_start = books[tid]
                if n_bids == size:
                    exact[buyer] += 1
                    wins[(buyer, winner)] += 1
                if winner in key:
                    for bidder in at_start.intersection(key):
                        role = buyer, winner, bidder
                        roles[role] += 1 / (n_bids - 1)
                        role_lots[role].append(tid)
            role, mass = roles.most_common(1)[0] if roles else (None, 0.)
            supporting = role_lots.get(role, [])
            exact_n, win_n = max(exact.values(), default=0), max(wins.values(), default=0)
            n_info = int(counts.get(gid, 0))
            ml = ml_outputs.get(gid)
            def repeat(x):
                return float(np.clip((x - 1) / 4, 0, 1))
            components = dict(directed_cover=.50 * repeat(mass), exact_buyer=.25 * repeat(exact_n),
                              exact_winner=.10 * repeat(win_n),
                              ml=.15 * ml["score"] * n_info / len(tids) if ml else 0.)
            score = sum(components.values())
            url = lots[(supporting or tids)[0]]["protocol_url"]
            evidence = [f"Совместных лотов с допущенными ставками — {len(tids)}. {url}"]
            if supporting:
                evidence.append(f"У одного заказчика {role[1]} выигрывал, а {role[2]} подавал стартовую цену "
                                f"в {len(supporting)} лотах. {url}")
            if exact_n:
                buyer = exact.most_common(1)[0][0]
                matched = next(t for t in tids if lots[t]["customer_stir"] == buyer and books[t][1] == size)
                evidence.append(f"Только этот состав у одного заказчика — {exact_n} лот(а). {lots[matched]['protocol_url']}")
            if ml:
                example = next(t for t in tids if np.ptp([books[t][0][m] for m in key]) > .0001)
                evidence.append(f"В {n_info} совместных лотах есть ценовой разброс. Скор бустинга по ним "
                                f"{ml['score']:.3f}, вклад в балл группы {components['ml']:.3f}. "
                                f"{lots[example]['protocol_url']}")
            records = [dict(tender_id=t, protocol_url=lots[t]["protocol_url"], source_url=lots[t]["source_url"],
                            directed_cover=t in supporting, exact_field=books[t][1] == size) for t in tids]
            groups.append(dict(members=list(key), type="pair" if size == 2 else "triple", score=score,
                               coalition_score=score, benchmark_score_all_lots=finite(all_predictions.get(gid)),
                               ml=ml, components=components, n_shared_tenders=len(tids),
                               n_informative=n_info, shared_tenders=records, evidence=evidence,
                               cover_lots=supporting, exact_buyer_count=exact_n, exact_winner_count=win_n,
                               screens={k.replace("3", str(size), 1): finite(v)
                                        for k, v in all_screens.loc[gid].items()}))
    groups.sort(key=lambda g: (-g["score"], -g["n_shared_tenders"], g["members"]))
    for i, g in enumerate(groups, 1):
        g["group_id"] = f"G{i:04d}"
    return groups, pd.DataFrame(shift_rows, columns=[*FEATURES, "number_project"])
