"""UzBrias pipeline: downloaded public data -> two 0-100 scores per lot -> artifacts the API serves.

    python -m bidrig.sources.shaffof_results catalog|results|cards|build   # download (data/external, not in git)
    python -m bidrig.sources.xarid_registers                               # registers for D4
    python -m bidrig.pipeline                                              # this module -> artifacts_real/

With no downloaded data the pipeline still writes valid empty artifacts, so the API and the web app start
empty. Artifacts are git-ignored: they hold real tax IDs and names from the portals.
"""
from __future__ import annotations

import json
import threading
from collections import defaultdict
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from . import criteria, rules
from .sources import EXTERNAL
from .sources.shaffof_results import OUT as SHAFFOF

TENDER_COLS = ["tender_id", "lot_number", "title", "customer_name", "customer_stir", "region", "category",
               "object_type", "published_date", "bid_deadline", "award_date", "starting_price_uzs",
               "winning_price_uzs", "winner_stir", "portal_bidders", "bid_coverage", "contract_price_final",
               "n_agreements", "term_extended", "source_url"]
BID_COLS = ["tender_id", "company_stir", "company_name", "bid_price_uzs", "total_score", "is_winner", "is_reserve",
            "is_disqualified", "submitted_at"]
PAIR_MIN_SHARED = 4        # a pair is a candidate when the two firms met in at least 4 lots ...
PAIR_MIN_WIN_SHARE = .75   # ... and one of them won at least 75% of those lots
PAIR_MAX = 300


def _read(path, cols, ids):
    if not Path(path).exists():
        return pd.DataFrame(columns=cols)
    return pd.read_csv(path, dtype={c: str for c in ids})


STATE_BODIES = ("AGENTLIG", "VAZIRLIG", "HOKIMLIG", "DAVLAT", "RESPUBLIKA", "QO`MITA", "QO'MITA", "АГЕНТСТВ",
                "МИНИСТЕРСТВ", "ХОКИМИЯТ", "ГОСУДАРСТВ")
CONSTRUCTION_OKED = ("41", "42", "43", "71")   # building, civil engineering, specialised works, architecture/engineering


def _person(name):
    n = " ".join(str(name or "").upper().replace("`", "'").replace("‘", "'").replace("’", "'").split())
    return n if len(n) >= 8 and not any(w in n for w in STATE_BODIES) else None


def _company_facts(cards):
    """orginfo cards -> the fields the checks need (C1 persons, C2 contacts, D1 registration, D2 activity)."""
    out = {}
    for inn, c in (cards or {}).items():
        if not c.get("found"):
            continue
        persons = {x for x in [_person(c.get("director"))] + [_person(f.get("name")) for f in c.get("founders") or []] if x}
        phone = "".join(ch for ch in str(c.get("phone") or "") if ch.isdigit())[-9:]
        addr = " ".join(str(c.get("address") or "").lower().split())
        contacts = {}
        if len(phone) == 9:
            contacts["telefon"] = phone
        if len(addr) >= 12 and any(ch.isdigit() for ch in addr):   # a district alone is not an address
            contacts["manzil"] = addr
        reg = None
        try:
            d, m, y = str(c.get("registered")).split(".")
            reg = f"{y}-{m}-{d}"
        except ValueError:
            pass
        cap = str(c.get("charter_capital") or "").replace(" ", "").replace(" ", "").split(",")[0]
        oked = str(c.get("oked") or "").strip()[:2]
        out[str(inn)] = {"persons": persons, "contacts": contacts, "registered": reg,
                         "capital": float(cap) if cap.isdigit() else None,
                         "construction": oked.startswith(CONSTRUCTION_OKED) if oked.isdigit() else None}
    return out


def load_inputs(root=SHAFFOF, registers=EXTERNAL):
    root = Path(root)
    tenders = _read(root / "tenders.csv", TENDER_COLS, ["tender_id", "lot_number", "customer_stir", "winner_stir"])
    bids = _read(root / "bids.csv", BID_COLS, ["tender_id", "company_stir"])
    for col in ("is_winner", "is_reserve", "is_disqualified"):
        if col in bids:
            bids[col] = bids[col].astype(str).str.lower().isin(["true", "1"])
    risky_path = Path(registers) / "risky_vendors.jsonl"
    risky = ([json.loads(x)["inn"] for x in risky_path.read_text(encoding="utf-8").splitlines() if x.strip()]
             if risky_path.exists() else None)
    from .sources import orginfo
    cards = orginfo.load() if Path(registers) == EXTERNAL else _read_cards(Path(registers) / "orginfo.jsonl")
    return tenders, bids, risky, _company_facts(cards)


def _read_cards(path):
    if not path.exists():
        return {}
    return {str(json.loads(x)["inn"]): json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()}


def _v(x):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) or x is pd.NA else x


def to_lots(tenders, bids, firms=None):
    books = {t: b for t, b in bids.groupby("tender_id", sort=False)}
    lots = []
    for r in tenders.to_dict("records"):
        r = {k: _v(v) for k, v in r.items()}
        book = books.get(r["tender_id"])
        term = r.get("term_extended")
        lots.append({
            "lot_id": r["tender_id"], "source": "shaffof", "method": "construction",
            "buyer_id": r.get("customer_stir"), "winner_id": r.get("winner_stir"), "category": r.get("category"),
            "subject": r.get("title"), "start_price": r.get("starting_price_uzs"), "win_price": r.get("winning_price_uzs"),
            "n_bidders": r.get("portal_bidders"), "published": r.get("published_date"),
            "bid_deadline": r.get("bid_deadline"), "award_date": r.get("award_date"),
            "contract_price_final": r.get("contract_price_final"), "n_agreements": r.get("n_agreements"),
            "term_extended": None if term is None else str(term).lower() in ("true", "1"),
            **_firm_fields(r.get("winner_stir"), book, firms or {}),
            "bids": [] if book is None else [
                {"bidder_id": b["company_stir"], "price": _v(b.get("bid_price_uzs")), "is_winner": bool(b["is_winner"]),
                 "is_disqualified": bool(b["is_disqualified"]), "submitted_at": _v(b.get("submitted_at"))}
                for b in book.to_dict("records")],
        })
    return lots


def _firm_fields(winner, book, firms):
    """Company facts for C1, C2 (all bidders) and D1, D2 (winner); missing cards leave the checks na."""
    out = {}
    w = firms.get(str(winner)) if winner else None
    if w:
        out.update(winner_registered=w["registered"], winner_charter_capital=w["capital"],
                   winner_activity_matches=w["construction"])
    if book is not None:
        ids = [str(x) for x in book.company_stir]
        out["persons"] = {i: firms[i]["persons"] for i in ids if i in firms}
        out["contacts"] = {i: firms[i]["contacts"] for i in ids if i in firms}
    return out


def _code(fired):
    return ";".join(f"{f['id']}:{f['points']}" for f in fired)


def _all_checks(res):
    out = []
    for phase in (rules.DURING, rules.AFTER):
        fired = {f["id"]: f for f in res[phase]["fired"]}
        for c in rules.PHASE_CHECKS[phase]:
            f = fired.get(c.id)
            status = "fired" if f else ("na" if c.id in res[phase]["not_computable"] else "clear")
            out.append({"id": c.id, "phase": phase, "status": status, "points": f["points"] if f else 0,
                        "max": c.points, "title_uz": c.title_uz, "title_ru": c.title_ru, "law": c.law,
                        "source": c.source, "reason": f["reason"] if f else None,
                        "why": res[phase]["not_computable"].get(c.id)})
    return out


CHECK_META = ("id", "phase", "max", "title_uz", "title_ru", "law", "source")
STATUSES = ("clear", "fired", "na")


def compact_checks(checks: dict) -> dict:
    """checks.json без повторов: постоянные поля 18 проверок один раз (meta), по лоту — только
    [статус, баллы, причина, почему не посчитано] в порядке meta. 72 000 лотов: ~40 МБ вместо ~380 МБ;
    полный вид восстанавливает expand_checks (app.data отдаёт его по запросу лота)."""
    order = [(p, c) for p in (rules.DURING, rules.AFTER) for c in rules.PHASE_CHECKS[p]]
    meta = [[c.id, p, c.points, c.title_uz, c.title_ru, c.law, c.source] for p, c in order]
    code = {s: i for i, s in enumerate(STATUSES)}
    lots = {}
    for tid, rows in checks.items():
        by = {(r["id"], r["phase"]): r for r in rows}
        lots[tid] = [[code[r["status"]], r["points"], r["reason"], r["why"]] for r in (by[(c.id, p)] for p, c in order)]
    return {"format": "compact-1", "meta_fields": list(CHECK_META), "meta": meta, "lots": lots}


def expand_checks(meta: list, row: list) -> list[dict]:
    """Строка лота из compact_checks -> список проверок в прежнем виде (как _all_checks)."""
    return [{"id": m[0], "phase": m[1], "status": STATUSES[r[0]], "points": r[1], "max": m[2], "title_uz": m[3],
             "title_ru": m[4], "law": m[5], "source": m[6], "reason": r[2], "why": r[3]} for m, r in zip(meta, row)]


def pairs(bids, tenders):
    """Candidate pairs: two firms that meet often and keep winning between themselves."""
    winners = dict(zip(tenders.tender_id, tenders.winner_stir)) if len(tenders) else {}
    by_pair = defaultdict(list)
    admitted = bids[~bids.is_disqualified] if len(bids) else bids
    for tid, book in admitted.groupby("tender_id", sort=False):
        firms = sorted(set(book.company_stir))
        if len(firms) > 12:          # very large lots tell little about a pair
            continue
        for a, b in combinations(firms, 2):
            by_pair[(a, b)].append(tid)
    groups = []
    for (a, b), lots in by_pair.items():
        if len(lots) < PAIR_MIN_SHARED:
            continue
        won = [t for t in lots if winners.get(t) in (a, b)]
        if len(won) / len(lots) < PAIR_MIN_WIN_SHARE:
            continue
        wins_a = sum(winners.get(t) == a for t in lots)
        wins_b = sum(winners.get(t) == b for t in lots)
        groups.append({
            "type": "pair", "members": [a, b], "n_shared_tenders": len(lots),
            # Share of their joint lots that one of the two won: firms that meet often and keep winning.
            "score": round(len(won) / len(lots), 3),
            "shared_tenders": [{"tender_id": t, "winner_id": winners.get(t)} for t in lots],
            "evidence": [f"{len(lots)} ta lotda birga qatnashgan, {len(won)} tasini ulardan biri yutgan "
                         f"({wins_a} / {wins_b})."]})
    groups.sort(key=lambda g: (-(g["score"] * g["n_shared_tenders"]), -g["n_shared_tenders"], g["members"]))
    groups = groups[:PAIR_MAX]
    for i, g in enumerate(groups, 1):
        g["group_id"] = f"P{i:04d}"
    return groups


def build(out="ML/artifacts_real", root=SHAFFOF, metrics_extra=None, registers=EXTERNAL, model=None):
    tenders, bids, risky, facts = load_inputs(root, registers)
    lots = to_lots(tenders, bids, facts)
    return write_artifacts(out, tenders, bids, lots, risky=risky, metrics_extra=metrics_extra, model=model,
                           dataset="real", registers={"tax_risk": risky is not None, "company_cards": len(facts)},
                           source="Shaffof Qurilish (tender.mc.uz) + реестры xarid.uzex.uz, data/external")


_WRITE = threading.Lock()   # one scoring at a time: the pipeline in the API process (rescore) and its readers


def write_artifacts(out, tenders, bids, lots, risky=None, decisions=None, metrics_extra=None, dataset="real",
                    registers=None, source=None, model=None, ml=None):
    """Score the lots and write the artifacts the API serves. dataset: "real" or "synthetic".
    model: the benchmark boosting model; when given, each lot gets an ML signal (bidrig.ml_signal) that enters
    the final score with ML_POINTS (bidrig.rules.combine). ml: signals already computed (rescore), instead of model.
    The checks, points and thresholds come from criteria.json in `out` (bidrig.criteria; none = the defaults)."""
    with _WRITE:
        return _write_artifacts(out, tenders, bids, lots, risky, decisions, metrics_extra, dataset, registers,
                                source, model, ml)


def _write_artifacts(out, tenders, bids, lots, risky, decisions, metrics_extra, dataset, registers, source, model,
                     ml):
    from . import ml_signal

    out = Path(out)
    criteria.apply_from(out)
    results = rules.score_lots(lots, risky=risky, decisions=decisions)
    if ml is None:
        ml = ml_signal.lot_signals(bids, model) if model is not None and len(bids) else {}
    rows, expl, checks = [], {}, {}
    for t, res in zip(tenders.to_dict("records"), results):
        d, a = res[rules.DURING], res[rules.AFTER]
        tid = t["tender_id"]
        fired = d["fired"] + a["fired"]
        expl[tid] = [{"feature": f["id"], "check": f["id"], "phase": f["phase"], "contribution": f["points"],
                      "max": f["max"], "title": f["title_ru"], "title_uz": f["title_uz"], "law": f["law"],
                      "value": f["evidence"] or None, "text": f"{f['id']} · {f['title_uz']}. {f['reason']} ({f['law']})",
                      "source_url": t.get("source_url")} for f in fired]
        checks[tid] = _all_checks(res)
        sig = ml.get(str(tid))
        final, rules_part, ml_part = rules.combine(d["score"], a["score"], sig["score"] if sig else None)
        rows.append({**{k: t.get(k) for k in TENDER_COLS}, "winner_id": t.get("winner_stir"),
                     "n_bidders": t.get("portal_bidders"),
                     "score_during": d["score"], "score_after": a["score"],
                     "computed_during": len(d["computed"]), "computed_after": len(a["computed"]),
                     "checks_during": _code(d["fired"]), "checks_after": _code(a["fired"]),
                     "ml_score": sig["score"] if sig else None, "ml_points": ml_part, "rules_points": rules_part,
                     "risk_score": final,
                     "risk_level": rules.level(final) if (d["computed"] or a["computed"]) else "insufficient_data",
                     "top_reasons": " | ".join(e["text"] for e in expl[tid][:5])})
    scores = pd.DataFrame(rows, columns=[*TENDER_COLS, "winner_id", "n_bidders", "score_during", "score_after",
                                         "computed_during", "computed_after", "checks_during", "checks_after",
                                         "ml_score", "ml_points", "rules_points",
                                         "risk_score", "risk_level", "top_reasons"])
    scores = scores.sort_values(["risk_score", "score_during"], ascending=False, kind="stable")
    groups = pairs(bids, tenders)

    b = bids.merge(tenders[["tender_id", "starting_price_uzs"]], on="tender_id", how="left") if len(bids) else bids
    b = b.assign(bidder_id=b.get("company_stir"), bid_amount=b.get("bid_price_uzs"), bidder_name=b.get("company_name"))
    if len(b):
        per = b.merge(scores[["tender_id", "score_during", "score_after", "risk_score"]], on="tender_id", how="left")
        firms = per.groupby("company_stir").agg(
            name=("company_name", "first"), n_bids=("tender_id", "size"), n_wins=("is_winner", "sum"),
            risk_score=("risk_score", "mean"), max_score=("risk_score", "max"),
            after_score=("score_after", "mean")).reset_index().rename(columns={"company_stir": "company_id"})
        firms["n_scored"] = firms.n_bids
        firms["win_rate"] = firms.n_wins / firms.n_bids
        first_group = {}
        for g in groups:
            for m in g["members"]:
                first_group.setdefault(m, g["group_id"])
        firms["group_id"] = firms.company_id.map(first_group)
        firms = firms.sort_values("risk_score", ascending=False)
    else:
        firms = pd.DataFrame(columns=["company_id", "name", "n_bids", "n_wins", "risk_score", "max_score",
                                      "after_score", "n_scored", "win_rate", "group_id"])

    fired_counts = defaultdict(int)
    computed_counts = defaultdict(int)
    for res in results:
        for phase in (rules.DURING, rules.AFTER):
            for f in res[phase]["fired"]:
                fired_counts[f["id"]] += 1
            for c in res[phase]["computed"]:
                computed_counts[c] += 1
    dates = pd.to_datetime(tenders.get("award_date", pd.Series(dtype=str)), errors="coerce").dropna()
    metrics = {**(metrics_extra or {}), "uzbekistan": {
        "dataset": dataset, "source": source,
        "generated_at": pd.Timestamp.now(tz="Asia/Tashkent").isoformat(timespec="seconds"),
        "period": [str(dates.min().date()), str(dates.max().date())] if len(dates) else None,
        "labels_available": False,
        "scale": "final 0-100 = max(during, after) rules, blended with the ML signal; levels in bidrig.rules.LEVELS",
        "levels": scores.risk_level.value_counts().to_dict(),
        "ml": {"lots_with_signal": len(ml), "min_joint_lots": ml_signal.ML_MIN_LOTS, "points": rules.ML_POINTS,
               "model_applied": model is not None or bool(ml)},
        "note": ("Синтетический демо-набор: все фирмы, лица и лоты выдуманы." if dataset == "synthetic" else
                 "Меток сговора по Узбекистану нет: балл задаёт очередь проверки, а не вероятность."),
        "n_catalog": len(scores), "n_bids": len(bids), "n_companies": len(firms), "n_groups": len(groups),
        "registers": registers or {},
        "checks": {c: {"phase": rules.CHECKS[c].phase, "points": rules.CHECKS[c].points,
                       "enabled": rules.CHECKS[c].enabled,
                       "computed": computed_counts[c], "fired": fired_counts[c],
                       "rate": round(fired_counts[c] / computed_counts[c], 4) if computed_counts[c] else None}
                   for c in rules.CHECKS},
        "thresholds": {"C7_minutes": rules.C7_MINUTES, "A1_max_bidders": rules.A1_MAX_BIDDERS,
                       "D5_share": rules.D5_SHARE},
        "criteria": criteria.snapshot(), "criteria_customized": criteria.path(out).exists()}}

    out.mkdir(parents=True, exist_ok=True)
    # Staged, then moved in one by one (metrics.json last): a reader never sees half-written files.
    with TemporaryDirectory(dir=out, prefix=".stage-") as stage:
        stage = Path(stage)
        scores.to_csv(stage / "tender_scores.csv", index=False)
        firms.to_csv(stage / "company_scores.csv", index=False)
        b.to_csv(stage / "bids_enriched.csv", index=False)
        names = ["tender_scores.csv", "company_scores.csv", "bids_enriched.csv"]
        for name, obj in [("cartel_groups", groups), ("explanations", expl), ("checks", compact_checks(checks)),
                          ("ml_signals", ml), ("metrics", metrics)]:
            (stage / f"{name}.json").write_text(json.dumps(obj, ensure_ascii=False, default=str), encoding="utf-8")
            names.append(f"{name}.json")
        for name in names:
            (stage / name).replace(out / name)
    return metrics


def rescore(out, data=None):
    """Score every lot again with the current criteria.json of `out`, without retraining anything: the ML signals
    (ml_signals.json) and the benchmark metrics are reused, so the final scores keep their ML part.
    data: the source tables (synthetic / committee); real data is read from data/external."""
    out = Path(out)
    metrics = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
    uz = metrics.get("uzbekistan") or {}
    dataset = uz.get("dataset", "real")
    extra = {k: v for k, v in metrics.items() if k != "uzbekistan"}
    ml_path = out / "ml_signals.json"
    ml = json.loads(ml_path.read_text(encoding="utf-8")) if ml_path.exists() else {}
    registers = uz.get("registers") or {}
    if dataset in ("synthetic", "committee"):
        from . import synthetic
        data = Path(data or (synthetic.DATA if dataset == "synthetic" else out / "tables"))
        _, tenders, bids, lots, risky, decisions = synthetic.inputs(data)
        if dataset != "synthetic":
            for lot in lots:
                lot["source"] = dataset
    else:
        tenders, bids, risky, facts = load_inputs()
        lots, decisions = to_lots(tenders, bids, facts), None
    # The ML signals and groups belong to the lots of the last full run: on other source data they would be mixed
    # with the wrong lots, so the scores are not touched until the pipeline is run again.
    old = pd.read_csv(out / "tender_scores.csv", usecols=["tender_id"], dtype=str).tender_id
    if set(old) != set(tenders.tender_id.astype(str)):
        raise RuntimeError("данные изменились после последнего расчёта — сначала запустите python -m bidrig.pipeline")
    return write_artifacts(out, tenders, bids, lots, risky=risky, decisions=decisions, metrics_extra=extra,
                           dataset=dataset, registers=registers, source=uz.get("source"), ml=ml)


def score_upload(bids, tenders=None):
    """Score uploaded bid books (API /score) with the same two scores; no archive is needed."""
    b = bids.copy()
    alias = {"bidder_id": "company_stir", "bid_amount": "bid_price_uzs", "bidder_name": "company_name"}
    for src, dst in alias.items():
        if dst not in b and src in b:
            b[dst] = b[src]
    for col in ("is_winner", "is_reserve", "is_disqualified"):
        b[col] = b[col].astype(str).str.lower().isin(["true", "1"]) if col in b else False
    if "submitted_at" not in b:
        b["submitted_at"] = None
    b["tender_id"], b["company_stir"] = b.tender_id.astype(str), b.company_stir.astype(str)
    t = pd.DataFrame({"tender_id": b.tender_id.unique()})
    if tenders is not None and "tender_id" in tenders:
        extra = tenders.copy()
        extra["tender_id"] = extra.tender_id.astype(str)
        t = t.merge(extra, on="tender_id", how="left")
    for col in TENDER_COLS:
        if col not in t:
            t[col] = None
    win = b[b.is_winner & ~b.is_disqualified]
    t["winner_stir"] = t.winner_stir.fillna(t.tender_id.map(win.groupby("tender_id").company_stir.first()))
    t["winning_price_uzs"] = t.winning_price_uzs.fillna(t.tender_id.map(win.groupby("tender_id").bid_price_uzs.first()))
    t["portal_bidders"] = t.portal_bidders.fillna(t.tender_id.map(b.groupby("tender_id").size()))
    import os
    if os.environ.get("BIDRIG_SOURCE", "synthetic").strip().lower() == "real":   # registers of the open data
        _, _, risky, firms = load_inputs()
    else:   # synthetic demo: never touch the downloaded registers (they hold real names and personal data)
        risky, firms = None, {}
    results = rules.score_lots(to_lots(t, b, firms), risky=risky)
    out = []
    for tid, r in zip(t.tender_id, results):
        fired = r[rules.DURING]["fired"] + r[rules.AFTER]["fired"]
        final, _, _ = rules.combine(r[rules.DURING]["score"], r[rules.AFTER]["score"])   # no ML: too few lots
        out.append({"tender_id": tid, "score_during": r[rules.DURING]["score"], "score_after": r[rules.AFTER]["score"],
                    "risk_score": final, "risk_level": rules.level(final),
                    "top_reasons": [f"{f['id']} · {f['title_uz']}. {f['reason']}" for f in fired],
                    "explanation": [{"feature": f["id"], "contribution": f["points"],
                                     "text": f"{f['id']} · {f['title_uz']}. {f['reason']} ({f['law']})"} for f in fired],
                    "checks": _all_checks(r)})
    out.sort(key=lambda x: (-x["risk_score"], -x["score_during"]))
    return out
