"""Retrospective triage of the 2026 catalog; dated history uses strictly earlier awards."""
import numpy as np
import pandas as pd

from . import scoreboard
from .coalitions import build_coalitions, finite
from .real import ALIASES, BID_ALIASES, eligible_ids, enrich_bids

WEIGHTS = {"coalition_score": .44, "cover_at_start": .18, "group_repeat": .12, "winner_rotation": .08,
           "rel_distance_vs_history": .07, "winner_customer_repeat": .08, "outside_winner_share": .03}
MEDIUM, HIGH = .30, .60


def score_catalog(tenders, bids, companies, model):
    enriched = enrich_bids(tenders, bids, companies)
    eligible = set(eligible_ids(tenders, enriched))
    scored = tenders[tenders.tender_id.isin(eligible)].copy()
    books = enriched[enriched.tender_id.isin(eligible)]
    groups, shift = build_coalitions(scored, books, model)
    by_lot = {}
    for g in groups:
        for lot in g["shared_tenders"]:
            # On incidental larger fields a retrospective group is weaker evidence.
            relevance = 1 if lot["exact_field"] or lot["directed_cover"] else .25
            score = g["score"] * relevance
            tid = lot["tender_id"]
            if tid not in by_lot or score > by_lot[tid][0]:
                by_lot[tid] = score, g, relevance
    lots = scored.set_index("tender_id")
    company_regions = companies.set_index("company_stir").region
    lots["winner_region"] = lots.winner_stir.map(company_regions)
    lots["outside"] = (lots.winner_region != lots.region).astype(float).where(
        lots.winner_region.notna() & lots.region.notna())
    observed = {}
    for tid, book in books.groupby("tender_id"):
        r = lots.loc[tid]
        admitted = book[~book.is_disqualified]
        reserve = admitted[admitted.is_reserve]
        observed[tid] = dict(field=tuple(sorted(book.company_stir)),
                             gap=(reserve.bid_amount.item() / r.winning_price_uzs - 1) if len(reserve) == 1 else np.nan,
                             cover=int((~admitted.is_winner & admitted.bid_amount.gt(r.winning_price_uzs)
                                        & np.isclose(admitted.bid_amount, r.starting_price_uzs, atol=.01, rtol=0)).any()),
                             discount=1-r.winning_price_uzs/r.starting_price_uzs,
                             cv_bids=admitted.bid_amount.std(ddof=0)/admitted.bid_amount.mean(),
                             discount_limit=book.discount_limit.iloc[0], floor_price_uzs=book.floor_price_uzs.iloc[0])
    rows, explanations = [], {}
    for r in tenders.itertuples():
        tid = r.tender_id
        url = r.protocol_url if pd.notna(r.protocol_url) else r.source_url
        if tid not in eligible:
            why = ("Проверочный лот вне когорты 2026 года." if r.cohort == "reference_2024"
                   else "Нет подтверждённого полного комплекта заявок и результата для этой когорты.")
            rows.append(dict(tender_id=tid, risk_level="insufficient_data", risk_score=np.nan,
                             top_reasons=f"{why} {url}"))
            explanations[tid] = []
            continue
        obs = observed[tid]
        prior = lots[lots.customer_stir.eq(r.customer_stir) & lots.award_date.lt(r.award_date)]
        segment = prior[prior.category.eq(r.category) & prior.lot_type.eq(r.lot_type)]
        same = segment.loc[[t for t in segment.index if observed[t]["field"] == obs["field"]]].sort_values("award_date")
        k = len(obs["field"])
        rotation = np.nan
        if k > 1 and len(same) >= k-1:
            tail = same.tail(k-1)
            # Do not break same-day ties arbitrarily at the window boundary either.
            boundary = same[same.award_date.eq(tail.award_date.iloc[0])]
            if tail.award_date.is_unique and boundary.winner_stir.nunique() == 1:
                rotation = int(len(set(tail.winner_stir) | {r.winner_stir}) == k)
        gaps = [observed[t]["gap"] for t in segment.index if np.isfinite(observed[t]["gap"])]
        baseline = float(np.median(gaps)) if len(gaps) >= 5 else np.nan
        excess = obs["gap"] - baseline
        wins = int(prior.winner_stir.eq(r.winner_stir).sum())
        outside = lots.at[tid, "outside"]
        share = prior.outside.mean()
        group_value, g, relevance = by_lot.get(tid, (0., None, 0.))
        support = [] if not g else g["shared_tenders"]
        group_text = (f"Группа {g['group_id']} встречалась в {len(support)} лотах. "
                      f"Одинаковые роли победителя и участника на старте — в {len(g['cover_lots'])}, "
                      f"полный состав у одного заказчика — в {g['exact_buyer_count']}."
                      if g else "")
        group_id = g["group_id"] if g else None
        signals = [
            ("coalition_score", group_value, group_value,
             group_text),
            ("cover_at_start", obs["cover"], obs["cover"], "Допущенная проигравшая заявка равна стартовой цене при более дешёвой победной."),
            ("group_repeat", len(same), min(len(same)/3, 1), f"Этот состав встречался ранее у того же заказчика в {len(same)} лотах сегмента."),
            ("winner_rotation", rotation, 1 if rotation == 1 else 0, "В последовательных результатах каждый участник состава выиграл один раз."),
            ("rel_distance_vs_history", excess, np.clip(excess/.05, 0, 1) if pd.notna(excess) else 0,
             f"Разрыв между резервом и победителем выше медианы предыдущих лотов сегмента на {100*excess:.2f} п. п."),
            ("winner_customer_repeat", wins, min(wins/3, 1), f"Компания уже выигрывала у заказчика в {wins} предыдущих лотах выборки."),
            ("outside_winner_share", share, float(share) if outside == 1 and wins and pd.notna(share) else 0,
             f"Победитель из другого региона повторно выиграл у заказчика, доля приезжих среди прежних победителей с известным регионом {100*share:.0f}%.")]
        parts = {f: float(WEIGHTS[f] * strength) for f, _, strength, _ in signals}
        reasons = [dict(feature=f, value=finite(value), contribution=parts[f], text=f"{message} {url}",
                        protocol_url=r.protocol_url if pd.notna(r.protocol_url) else None, source_url=r.source_url)
                   for f, value, strength, message in signals if strength > 0]
        reasons.sort(key=lambda e: -e["contribution"])
        if g and g["ml"] and parts["coalition_score"] > 0:
            reason = next(x for x in reasons if x["feature"] == "coalition_score")
            reason.update(group_id=group_id, ml=g["ml"],
                          ml_contribution_to_risk=WEIGHTS["coalition_score"] * relevance * g["components"]["ml"])
        risk = sum(parts.values())
        top = reasons[:5]
        explanations[tid] = top
        rows.append(dict(tender_id=tid, risk_level="high" if risk >= HIGH else "medium" if risk >= MEDIUM else "low",
                         risk_score=risk, top_reasons=" | ".join(e["text"] for e in top) or f"Положительных вкладов нет. {url}",
                         coalition_group_id=group_id, coalition_score=group_value, cover_at_start=obs["cover"],
                         group_repeat=len(same), winner_rotation=rotation, rel_distance=obs["gap"],
                         rel_distance_baseline=baseline, rel_distance_vs_history=excess, winner_customer_repeat=wins,
                         outside_winner_share=share, prior_known_winner_regions=int(prior.outside.count()),
                         winner_region=lots.at[tid, "winner_region"], winner_outside_region=outside,
                         cv_bids=obs["cv_bids"], discount=obs["discount"], discount_limit=obs["discount_limit"],
                         floor_price_uzs=obs["floor_price_uzs"], **{"contribution_"+k: v for k, v in parts.items()}))
    scores = tenders.merge(pd.DataFrame(rows), on="tender_id", validate="one_to_one")
    # The deck's 0-100 scoreboard v1.1 replaces the 0..1 priority; the old value stays as ml_risk_score.
    scores = scores.rename(columns={c: "legacy_" + c for c in scores.columns if c.startswith("contribution_")})
    scores, explanations = scoreboard.apply(scores, enriched, legacy=explanations)
    for orig, alias in ALIASES.items():
        scores[alias] = scores[orig]
    return scores, groups, explanations, enriched, shift


def company_table(companies, bids, scores, groups):
    data = bids.merge(scores[["tender_id", "risk_score"]], on="tender_id", validate="many_to_one")
    stats = data.groupby("company_stir").agg(n_bids=("tender_id", "size"), n_wins=("is_winner", "sum"),
                                            n_scored=("risk_score", "count"), risk_score=("risk_score", "mean"))
    out = companies[["company_stir", "company_name", "region"]].join(stats, on="company_stir")
    out = out.rename(columns={"company_stir": "company_id", "company_name": "name"})
    for count in ["n_bids", "n_wins", "n_scored"]:
        out[count] = out[count].fillna(0).astype(int)
    out["win_rate"] = out.n_wins.div(out.n_bids.where(out.n_bids > 0))
    best = {}
    for g in groups:
        for member in g["members"]:
            best.setdefault(member, g["group_id"])
    out["group_id"] = out.company_id.map(best)
    return out


def score_batch(bundle, bids, tenders=None, companies=None):
    """Replace the supplied books in the snapshot and rescore the requested lots."""
    def canonical(frame, aliases):
        frame = frame.copy()
        for raw, alias in aliases.items():
            if raw not in frame and alias in frame:
                frame[raw] = frame[alias]
        return frame

    bids = canonical(bids, BID_ALIASES)
    archive_t, archive_b, archive_c = bundle["catalog"]
    if bids.empty:
        bids = archive_b.iloc[0:0].copy()
    if not {"tender_id", "company_stir", "bid_price_uzs", "is_winner"} <= set(bids):
        raise ValueError("Требуются ID лота, ИНН участника, цена и признак победителя")
    bids["tender_id"] = bids.tender_id.astype(str)
    bids["company_stir"] = bids.company_stir.astype("string")
    for flag in ("is_winner", "is_reserve", "is_disqualified"):
        if flag not in bids:
            bids[flag] = False
        flagvals = bids[flag].astype(str).str.lower().map({"true": True, "1": True, "false": False, "0": False})
        if flagvals.isna().any():
            raise ValueError(f"Неизвестное значение {flag}")
        bids[flag] = flagvals
    bids["bid_price_uzs"] = pd.to_numeric(bids.bid_price_uzs, errors="raise")
    # Like the original batch API, a full metadata table can accompany just a few bid books.
    tids = bids.tender_id.unique().tolist()
    if not tids and tenders is not None:
        tids = tenders.tender_id.astype(str).tolist()
    current = archive_t.set_index("tender_id").reindex(tids)
    if tenders is not None:
        patch = canonical(tenders, ALIASES).set_index("tender_id")
        patch.index = patch.index.astype(str)
        ids = current.index.intersection(patch.index)
        cols = current.columns.intersection(patch.columns)
        current.loc[ids, cols] = patch.loc[ids, cols]
    catalog = pd.concat([archive_t[~archive_t.tender_id.isin(tids)], current.reset_index()], ignore_index=True)
    merged = pd.concat([archive_b[~archive_b.tender_id.isin(tids)], bids.reindex(columns=archive_b.columns)],
                       ignore_index=True)
    if companies is not None:
        patch = canonical(companies, {"company_stir": "company_id", "company_name": "name"}).set_index("company_stir")
        firms = patch.combine_first(archive_c.set_index("company_stir")).reset_index()
    else:
        firms = archive_c
    result, _, reasons, _, _ = score_catalog(catalog, merged, firms, bundle["estimator"])
    result = result[result.tender_id.isin(tids)].copy()
    result["explanation"] = result.tender_id.map(reasons)
    return result.reset_index(drop=True)
