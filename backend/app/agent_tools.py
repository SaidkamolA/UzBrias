"""Инструменты чата инспектора: компактные ответы из тех же данных, что у API (`app.data.load_store`).

Каждый инструмент — чистая функция над таблицами пайплайна. Ответы короткие (до 50 строк): у модели 8B
мало контекста. Произвольного SQL нет — только заранее заданные выборки и агрегаты.
"""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

import pandas as pd

from app.data import INSUFFICIENT, clean, load_store
from bidrig import privacy, rules

log = logging.getLogger("uzbrias.agent")
MAX_ROWS = 50
ML_ID = "C9"     # в чате ML-сигнал модели ставок называется признаком C9

LEVEL_RU = {k: v[0] for k, v in rules.LEVEL_NAMES.items()}
LEVEL_UZ = {k: v[1] for k, v in rules.LEVEL_NAMES.items()}
LEVEL_ALIASES = {
    "urgent": "urgent", "срочно": "urgent", "срочный": "urgent", "shoshilinch": "urgent",
    "high": "high", "высокий": "high", "yuqori": "high",
    "medium": "medium", "средний": "medium", "o‘rta": "medium", "o'rta": "medium", "orta": "medium",
    "low": "low", "низкий": "low", "past": "low",
    "insufficient_data": INSUFFICIENT, "нет данных": INSUFFICIENT,
}


class ToolError(ValueError):
    """Ошибка аргументов инструмента: уходит модели как {"error": …}."""


# --------------------------------------------------------------------------------------- данные и мелочи

def store():
    s = load_store()
    if not s.ok:
        raise ToolError("Данные не загружены: сначала запустите python -m bidrig.pipeline")
    return s


def _v(x: Any) -> Any:
    x = clean(x)
    if isinstance(x, float) and x.is_integer():
        return int(x)
    if isinstance(x, float):
        return round(x, 4)
    if isinstance(x, str) and len(x) >= 10 and x[4] == "-" and "T00:00:00" in x:
        return x[:10]
    return x


def _compact(d: dict) -> dict:
    """Без пустых полей: короче для модели."""
    return {k: _v(v) for k, v in d.items() if v is not None and not (isinstance(v, float) and pd.isna(v))
            and v != "" and v != []}


def _date(v: Any) -> str | None:
    if v is None or (not isinstance(v, str) and pd.isna(v)):
        return None
    return str(v)[:10]


def lot_url(t: dict) -> str:
    """Протокол или карточка лота на площадке; если ссылки нет — карточка лота в UzBrias."""
    for k in ("protocol_url", "source_url"):
        v = t.get(k)
        if isinstance(v, str) and v.startswith("http"):
            return v
    return f"/tenders/{t.get('tender_id')}"


def norm_tender_id(raw: Any) -> str:
    """SYN-000748, MC-293439, номер лота или номер без префикса → tender_id из данных."""
    tid = str(raw or "").strip().upper().replace(" ", "")
    s = store()
    t = s.tenders
    if (t["tender_id"] == tid).any():
        return tid
    if "lot_number" in t and (t["lot_number"].astype(str).str.upper() == tid).any():
        return str(t.loc[t["lot_number"].astype(str).str.upper() == tid, "tender_id"].iloc[0])
    m = re.fullmatch(r"(?:([A-Z]+)-?)?(\d+)", tid)
    if m:   # номер без префикса — по цифрам; с префиксом (MC-1) — только лоты с тем же префиксом
        prefix, digits = m.group(1), m.group(2)
        parts = t["tender_id"].str.rsplit("-", n=1)
        ok = parts.str[-1].str.lstrip("0") == digits.lstrip("0")
        if prefix:
            ok &= parts.str[0] == prefix
        hit = t.loc[ok, "tender_id"]
        if len(hit):
            return str(hit.iloc[0])
    return tid


def _level(lvl: Any) -> dict | None:
    if not isinstance(lvl, str):
        return None
    if lvl == INSUFFICIENT:
        return {"id": lvl, "ru": "нет данных", "uz": "ma’lumot yo‘q"}
    return {"id": lvl, "ru": LEVEL_RU.get(lvl), "uz": LEVEL_UZ.get(lvl)}


def parse_levels(v: Any) -> list[str]:
    if not v:
        return []
    items = v if isinstance(v, list) else re.split(r"[,;|]", str(v))
    out = []
    for x in items:
        k = LEVEL_ALIASES.get(str(x).strip().lower())
        if k and k not in out:
            out.append(k)
    return out


def _contains(series: pd.Series, value: Any) -> pd.Series:
    return series.astype(str).str.contains(str(value).strip(), case=False, regex=False, na=False)


def _firm(s, fid: Any) -> dict:
    return {"inn": str(fid), "name": s.company_name(str(fid))} if fid not in (None, "") else {}


# --------------------------------------------------------------------------------------- балл лота

def _checks(s, tid: str) -> list[dict]:
    return s.checks.get(tid, [])


def _fired(checks: list[dict]) -> list[dict]:
    out = []
    for c in sorted((c for c in checks if c.get("status") == "fired"), key=lambda c: (-c.get("points", 0), c["id"])):
        meta = rules.CHECKS.get(c["id"])
        out.append(_compact({"id": c["id"], "stage": "до подписания" if c.get("phase") == "during" else "после подписания",
                             "title": meta.title_ru if meta else c.get("title_ru"), "points": c.get("points"),
                             "max": c.get("max"), "law": c.get("law"), "reason": c.get("reason")}))
    return out


def _not_computed(checks: list[dict]) -> list[dict]:
    from app.methodology import SOURCES
    out = []
    for c in checks:
        if c.get("status") != "na":
            continue
        meta = rules.CHECKS.get(c["id"])
        out.append(_compact({"id": c["id"], "title": meta.title_ru if meta else c.get("title_ru"),
                             "need": (SOURCES.get(c.get("source")) or {}).get("ru"), "why": c.get("why")}))
    return out


def _ml_feature(s, t: dict, tid: str) -> dict:
    """Признак C9: сигнал модели ставок (бустинг, SHAP) или «не посчитан» с причиной."""
    from bidrig import ml_signal
    sig = s.ml.get(tid)
    note = ("Модель обучена на данных Швейцарии, Японии и Италии; для узбекских лотов — справочно.")
    if not sig:
        return {"id": ML_ID, "status": "na", "max_points": rules.ML_POINTS,
                "why": f"нет тройки участников с {ml_signal.ML_MIN_LOTS}+ совместными лотами с разными ценами",
                "note": note}
    top = sorted(sig.get("top_shap") or [], key=lambda x: -abs(x.get("contribution") or 0))[:5]
    return _compact({
        "id": ML_ID, "status": "computed", "probability": sig.get("score"), "points": t.get("ml_points"),
        "max_points": rules.ML_POINTS, "trio": [_firm(s, m) for m in sig.get("members", [])],
        "joint_lots": sig.get("n_lots"),
        "top_shap": [_compact({"feature": (x.get("name") or {}).get("ru") or x.get("feature"),
                               "value": x.get("value"), "shap": x.get("contribution")}) for x in top],
        "note": note,
    })


def _score(s, t: dict) -> dict:
    tid = str(t["tender_id"])
    checks = _checks(s, tid)
    na = _not_computed(checks)
    out = {
        "final_score": t.get("risk_score"), "level": _level(t.get("risk_level")),
        "score_1_before_signing": t.get("score_during"), "score_2_after_signing": t.get("score_after"),
        "rules_points": t.get("rules_points"),
        "coverage": f"посчитано {len(checks) - len(na)} из {len(rules.CHECKS)} проверок" if checks else None,
        "fired": _fired(checks),
        "not_computed": na,
        "ml": _ml_feature(s, t, tid),
    }
    c8 = next((c for c in checks if c["id"] == "C8"), None)
    if c8:
        out["C8_contacts"] = _compact({
            "status": c8.get("status"), "points": c8.get("points"), "reason": c8.get("reason") or c8.get("why"),
            "note": "Данные о контактах запрашиваются только в рамках законной проверки; в демо — синтетические."})
    return _compact(out)


# --------------------------------------------------------------------------------------- инструменты

def get_lot(tender_id: str) -> dict:
    s = store()
    tid = norm_tender_id(tender_id)
    t = s.tender(tid)
    if t is None:
        return {"found": False, "tender_id": tid, "message": f"Лот {tid} не найден в данных"}
    bids = s.tender_bids(tid)
    start = t.get("starting_price_uzs")
    rows = []
    for b in bids.to_dict("records"):
        r = {"inn": b.get("bidder_id"), "name": b.get("bidder_name") or s.company_name(b.get("bidder_id")),
             "bid_uzs": b.get("bid_amount"), "winner": bool(b.get("is_winner")) or None,
             "disqualified": bool(b.get("is_disqualified")) or None, "submitted_at": b.get("submitted_at")}
        if start and pd.notna(start) and pd.notna(b.get("bid_amount")):
            r["discount_pct"] = round(100 * (1 - b["bid_amount"] / start), 2)
        rows.append(_compact(r))
    url = lot_url(t)
    return {
        "found": True,
        "lot": _compact({
            "tender_id": tid, "lot_number": t.get("lot_number"), "title": t.get("title"),
            "customer": t.get("customer_name"), "customer_inn": t.get("customer_stir"), "region": t.get("region"),
            "category": t.get("category"), "published": _date(t.get("published_date")),
            "award_date": _date(t.get("award_date")), "start_price_uzs": start,
            "winning_price_uzs": t.get("winning_price_uzs"), "winner": _firm(s, t.get("winner_id") or t.get("winner_stir")),
            "n_bidders": t.get("n_bidders"), "url": url}),
        "bids": rows[:MAX_ROWS],
        "score": _score(s, t),
        "sources": [url],
    }


def get_check_details(tender_id: str, check_id: str, lang: str = "ru") -> dict:
    from app.check_details import as_plain, check_details
    tid = norm_tender_id(tender_id)
    d = check_details(store(), tid, check_id)
    if d is None:
        return {"found": False, "message": f"Проверка {check_id} лота {tid} не найдена"}
    return {"found": True, **as_plain(d, "uz" if lang == "uz" else "ru"), "sources": [f"/tenders/{tid}"]}


def get_risk(tender_id: str | None = None, stirs: list[str] | None = None, group_id: str | None = None) -> dict:
    s = store()
    out: dict[str, Any] = {
        "scale": (f"Балл 1 — до подписания договора ({len(rules.PHASE_CHECKS[rules.DURING])} проверок, "
                  f"{sum(c.points for c in rules.PHASE_CHECKS[rules.DURING])} баллов, не больше 100), "
                  f"Балл 2 — после подписания ({len(rules.PHASE_CHECKS[rules.AFTER])} проверки, "
                  f"{sum(c.points for c in rules.PHASE_CHECKS[rules.AFTER])} баллов, не больше 100). "
                  + ("Отключены: " + ", ".join(c.id for c in rules.CHECKS.values() if not c.enabled) + ". "
                     if any(not c.enabled for c in rules.CHECKS.values()) else "")
                  + f"Итоговый балл = больший из двух × {(100 - rules.ML_POINTS) / 100:.2f}".replace(".", ",")
                  + f" + {ML_ID} (ML) × {rules.ML_POINTS}. Уровни: "
                  + ", ".join(f"{LEVEL_RU[n]} ≥ {low}" for n, low in rules.LEVELS) + "."),
        "note": "Балл — повод для проверки, а не доказательство сговора.",
    }
    sources = []
    if tender_id:
        tid = norm_tender_id(tender_id)
        t = s.tender(tid)
        if t is None:
            out["tender"] = {"tender_id": tid, "message": "Лот не найден"}
        else:
            out["tender"] = {"tender_id": tid, "title": t.get("title"), **_score(s, t), "url": lot_url(t)}
            sources.append(lot_url(t))
    if stirs or group_id:
        target = {str(x).strip() for x in stirs or []}
        hits = [g for g in s.groups if (group_id and g["group_id"] == str(group_id))
                or (target and target <= set(g["members"]))]
        out["groups"] = [_compact({"group_id": g["group_id"], "members": [_firm(s, m) for m in g["members"]],
                                   "shared_lots": g.get("n_shared_tenders"), "score": g.get("score"),
                                   "evidence": g.get("evidence")}) for g in hits[:10]]
        if not hits:
            out["groups_message"] = "Группа с такими участниками не найдена"
    out["sources"] = sources
    return out


def find_lots_with_companies(stirs: list[str], exact: bool = False) -> dict:
    s = store()
    stirs = sorted({str(x).strip() for x in (stirs or []) if str(x).strip()})
    if len(stirs) < 2:
        raise ToolError("Нужно минимум два ИНН")
    b = s.bids
    unknown = [x for x in stirs if not (b["bidder_id"] == x).any()]
    by_lot = b[b["bidder_id"].isin(stirs)].groupby("tender_id")["bidder_id"].nunique()
    shared = set(by_lot[by_lot == len(stirs)].index)
    sizes = b[b["tender_id"].isin(shared)].groupby("tender_id")["bidder_id"].nunique()
    only = {tid for tid in shared if sizes.get(tid) == len(stirs)}
    picked = only if exact else shared
    lots = s.tenders[s.tenders["tender_id"].isin(picked)].sort_values("published_date")
    wins = {x: 0 for x in stirs}
    other = 0
    rows = []
    for t in lots.to_dict("records"):
        w = t.get("winner_id")
        if w in wins:
            wins[w] += 1
        elif isinstance(w, str):
            other += 1
        lb = b[b["tender_id"] == t["tender_id"]].set_index("bidder_id")["bid_amount"]
        rows.append(_compact({"tender_id": t["tender_id"], "date": _date(t.get("published_date")),
                              "customer": t.get("customer_name"), "start_price_uzs": t.get("starting_price_uzs"),
                              "bids_uzs": {x: _v(lb.get(x)) for x in stirs}, "winner_inn": w,
                              "final_score": t.get("risk_score"), "url": lot_url(t)}))
    return {
        "companies": [_firm(s, x) for x in stirs], "unknown_inn": unknown,
        "n_lots_together_any_composition": len(shared), "n_lots_only_this_group": len(only),
        "wins_by_company": wins, "wins_by_others": other,
        "lots": rows[:MAX_ROWS], "truncated": len(rows) > MAX_ROWS,
        "note": "Совместное участие — наблюдение для проверки, а не доказательство сговора.",
        "sources": [r["url"] for r in rows[:10]],
    }


def get_company(stir_or_name: str) -> dict:
    s = store()
    q = str(stir_or_name or "").strip()
    c = s.companies[s.companies["company_id"] == q]
    if c.empty and q:
        c = s.companies[_contains(s.companies["name"], q)] if "name" in s.companies else c
    if c.empty:
        if s.bids is None or not (s.bids["bidder_id"] == q).any():
            return {"found": False, "query": q, "message": "Компания не найдена в данных"}
        c = pd.DataFrame([{"company_id": q}])
    if len(c) > 1:
        return {"found": False, "query": q, "message": "Найдено несколько компаний, уточните ИНН",
                "candidates": [_compact({"inn": r.get("company_id"), "name": r.get("name"), "region": r.get("region")})
                               for r in c.head(20).to_dict("records")]}
    p = c.iloc[0].to_dict()
    fid = str(p["company_id"])
    b = s.bids[s.bids["bidder_id"] == fid].merge(
        s.tenders[["tender_id", "customer_name", "region", "published_date", "starting_price_uzs", "risk_score",
                   "risk_level", "source_url"]], on="tender_id", how="left", suffixes=("", "_lot"))
    b = b.sort_values("published_date")
    partners = (s.bids[s.bids["tender_id"].isin(b["tender_id"]) & (s.bids["bidder_id"] != fid)]
                .groupby("bidder_id")["tender_id"].nunique().sort_values(ascending=False).head(10))
    hist = [_compact({"tender_id": r["tender_id"], "date": _date(r.get("published_date")),
                      "customer": r.get("customer_name"), "bid_uzs": r.get("bid_amount"),
                      "winner": bool(r.get("is_winner")) or None, "final_score": r.get("risk_score"),
                      "url": lot_url(r)}) for r in b.to_dict("records")]
    wins = b[b["is_winner"] == 1]
    return {
        "found": True,
        "profile": _compact({"inn": fid, "name": p.get("name"), "region": p.get("region"),
                             "registered": _date(p.get("registration_date")), "status": p.get("status"),
                             "charter_capital_uzs": p.get("charter_capital_uzs")}),
        "n_bids": len(b), "n_wins": len(wins), "win_rate_pct": round(100 * len(wins) / len(b), 1) if len(b) else None,
        "wins_by_customer": {str(k): int(v) for k, v in wins["customer_name"].value_counts().head(10).items()},
        "frequent_co_bidders": [{**_firm(s, k), "joint_lots": int(v)} for k, v in partners.items()],
        "groups": [g["group_id"] for g in s.company_groups(fid)][:10],
        "history": hist[-30:], "history_truncated": len(hist) > 30,
        "sources": [h["url"] for h in hist[-10:]],
    }


def _pairs(bids: pd.DataFrame) -> pd.DataFrame:
    x = bids[["tender_id", "bidder_id"]].drop_duplicates()
    m = x.merge(x, on="tender_id")
    m = m[m["bidder_id_x"] < m["bidder_id_y"]]
    return (m.groupby(["bidder_id_x", "bidder_id_y"])["tender_id"].agg(list).reset_index()
            .rename(columns={"bidder_id_x": "a", "bidder_id_y": "b", "tender_id": "lots"}))


def top_pairs(limit: int = 10, customer: str | None = None) -> dict:
    s = store()
    limit = max(1, min(int(limit or 10), MAX_ROWS))
    lots = s.tenders
    if customer:
        q = str(customer).strip()
        lots = lots[(lots["customer_stir"].astype(str) == q) | _contains(lots["customer_name"], q)]
        if lots.empty:
            return {"pairs": [], "message": f"Заказчик «{q}» не найден"}
    b = s.bids[s.bids["tender_id"].isin(lots["tender_id"])]
    p = _pairs(b)
    p["n"] = p["lots"].map(len)
    p = p.sort_values(["n", "a", "b"], ascending=[False, True, True]).head(limit)
    winners = lots.set_index("tender_id")["winner_id"]
    meta = lots.set_index("tender_id")
    pairs = []
    for r in p.itertuples():
        pairs.append({"company_a": _firm(s, r.a), "company_b": _firm(s, r.b), "joint_lots": r.n,
                      "wins_a": int(sum(winners.get(t) == r.a for t in r.lots)),
                      "wins_b": int(sum(winners.get(t) == r.b for t in r.lots)),
                      "lots": [{"tender_id": t, "url": lot_url({"tender_id": t, **meta.loc[t].to_dict()})}
                               for t in r.lots[:5]]})
    return {"customers": sorted(lots["customer_name"].dropna().unique().tolist())[:5] if customer else None,
            "n_lots": len(lots), "pairs": pairs,
            "note": "Частое совместное участие — повод для проверки, а не доказательство.",
            "sources": [x["url"] for pr in pairs[:5] for x in pr["lots"][:1]]}


def _filter(df: pd.DataFrame, region=None, category=None, customer=None, date_from=None, date_to=None,
            risk_level=None, min_bidders=None, max_bidders=None, query=None, min_price=None, max_price=None):
    applied = {}
    if region:
        df, applied["region"] = df[_contains(df["region"], region)], region
    if category:
        df, applied["category"] = df[_contains(df["category"], category)], category
    if customer:
        df = df[(df["customer_stir"].astype(str) == str(customer).strip()) | _contains(df["customer_name"], customer)]
        applied["customer"] = customer
    if query:
        df, applied["query"] = df[_contains(df["title"], query)], query
    pub = pd.to_datetime(df["published_date"], errors="coerce")
    if date_from:
        df, applied["date_from"] = df[pub >= pd.Timestamp(str(date_from))], str(date_from)
        pub = pub[df.index]
    if date_to:
        end = pd.Timestamp(str(date_to))
        if len(str(date_to)) <= 7:   # 2026 или 2026-05 — до конца периода
            end = end + (pd.offsets.YearEnd(0) if len(str(date_to)) == 4 else pd.offsets.MonthEnd(0))
        df, applied["date_to"] = df[pub <= end], str(date_to)
    levels = parse_levels(risk_level)
    if levels:
        df, applied["risk_level"] = df[df["risk_level"].isin(levels)], levels
    nb = pd.to_numeric(df.get("n_bidders"), errors="coerce")
    if min_bidders is not None:
        df, applied["min_bidders"] = df[nb >= int(min_bidders)], int(min_bidders)
        nb = nb[df.index]
    if max_bidders is not None:
        df, applied["max_bidders"] = df[nb <= int(max_bidders)], int(max_bidders)
    price = pd.to_numeric(df.get("starting_price_uzs"), errors="coerce")
    if min_price is not None:
        df, applied["min_price"] = df[price >= float(min_price)], float(min_price)
        price = price[df.index]
    if max_price is not None:
        df, applied["max_price"] = df[price <= float(max_price)], float(max_price)
    return df, applied


def search_lots(region: str | None = None, category: str | None = None, customer: str | None = None,
                query: str | None = None, min_price: float | None = None, max_price: float | None = None,
                risk_level: str | None = None, date_from: str | None = None, date_to: str | None = None,
                limit: int = 20) -> dict:
    s = store()
    df, applied = _filter(s.tenders, region=region, category=category, customer=customer, query=query,
                          min_price=min_price, max_price=max_price, risk_level=risk_level,
                          date_from=date_from, date_to=date_to)
    limit = max(1, min(int(limit or 20), MAX_ROWS))
    page = df.sort_values(["risk_score", "tender_id"], ascending=[False, True], na_position="last").head(limit)
    rows = [_compact({"tender_id": t["tender_id"], "title": t.get("title"), "customer": t.get("customer_name"),
                      "region": t.get("region"), "published": _date(t.get("published_date")),
                      "start_price_uzs": t.get("starting_price_uzs"), "n_bidders": t.get("n_bidders"),
                      "final_score": t.get("risk_score"), "level": (_level(t.get("risk_level")) or {}).get("ru"),
                      "url": lot_url(t)}) for t in page.to_dict("records")]
    return {"filters": applied, "total": len(df), "lots": rows, "truncated": len(df) > limit,
            "sorted_by": "итоговый балл, по убыванию", "sources": [r["url"] for r in rows[:10]]}


STAT_METRICS = {
    "count": "число лотов",
    "sum_start_price": "сумма стартовых цен, сум",
    "sum_win_price": "сумма цен победителей, сум",
    "mean_discount": "средняя скидка победителя от стартовой цены, %",
    "median_discount": "медианная скидка победителя от стартовой цены, %",
    "share": "доля лотов группы среди отобранных, %",
    "mean_score": "средний итоговый балл",
}
STAT_GROUPS = ("region", "category", "customer", "month", "risk_level")


def get_stats(metric: str = "count", group_by: str | None = None, filters: dict | None = None) -> dict:
    s = store()
    metric = (metric or "count").strip()
    if metric not in STAT_METRICS:
        raise ToolError(f"metric должен быть одним из: {', '.join(STAT_METRICS)}")
    group_by = (group_by or "").strip() or None
    if group_by in ("null", "none"):
        group_by = None
    if group_by and group_by not in STAT_GROUPS:
        raise ToolError(f"group_by должен быть одним из: {', '.join(STAT_GROUPS)} или null")
    f = {k: v for k, v in (filters or {}).items() if v not in (None, "", [])}
    allowed = {"region", "category", "customer", "date_from", "date_to", "risk_level", "min_bidders", "max_bidders"}
    bad = set(f) - allowed
    if bad:
        raise ToolError(f"Неизвестные фильтры: {', '.join(sorted(bad))}; допустимы: {', '.join(sorted(allowed))}")
    df, applied = _filter(s.tenders, **f)
    df = df.copy()
    start = pd.to_numeric(df["starting_price_uzs"], errors="coerce")
    win = pd.to_numeric(df["winning_price_uzs"], errors="coerce")
    df["_discount"] = 100 * (1 - win / start)
    df["_score"] = pd.to_numeric(df["risk_score"], errors="coerce")
    df["_start"], df["_win"] = start, win
    keys = {"region": df["region"], "category": df["category"], "customer": df["customer_name"],
            "month": pd.to_datetime(df["published_date"], errors="coerce").dt.strftime("%Y-%m"),
            "risk_level": df["risk_level"]}
    total = len(df)

    def agg(g: pd.DataFrame) -> float | None:
        if metric == "count":
            return len(g)
        if metric == "share":
            return round(100 * len(g) / total, 1) if total else None
        col = {"sum_start_price": "_start", "sum_win_price": "_win", "mean_discount": "_discount",
               "median_discount": "_discount", "mean_score": "_score"}[metric]
        x = g[col].dropna()
        if x.empty:
            return None
        if metric.startswith("sum"):
            return float(x.sum())
        v = x.median() if metric == "median_discount" else x.mean()
        return round(float(v), 2)

    if group_by:
        rows = [{"group": (LEVEL_RU.get(k, k) if group_by == "risk_level" else k), "value": _v(agg(g)), "n_lots": len(g)}
                for k, g in df.groupby(keys[group_by].fillna("нет данных"))]
        if group_by == "month":
            rows.sort(key=lambda r: r["group"])
        else:
            rows.sort(key=lambda r: (r["value"] is None, -(r["value"] or 0)))
    else:
        rows = [{"group": "все отобранные лоты", "value": _v(agg(df)), "n_lots": total}]
    truncated = len(rows) > MAX_ROWS
    desc = (f"Метрика: {STAT_METRICS[metric]}"
            + (f"; группировка: {group_by}" if group_by else "; без группировки")
            + (f"; фильтры: {json.dumps(applied, ensure_ascii=False)}" if applied else "; без фильтров")
            + f". Отобрано лотов: {total} из {len(s.tenders)}."
            + (" Скидка = 1 − цена победителя / стартовая цена; лоты без цены победителя не учитываются."
               if "discount" in metric else ""))
    return {"metric": metric, "group_by": group_by, "filters": applied, "n_lots": total, "rows": rows[:MAX_ROWS],
            "truncated": truncated, "description": desc, "sources": ["/tenders"]}


def get_knowledge(query: str = "", check_id: str | None = None) -> dict:
    from app import knowledge
    return knowledge.get_knowledge(query, check_id)


def get_methodology() -> dict:
    from app.methodology import build
    s = store()
    m = build(s)
    sc = m["scale"]
    models = []
    for mod in m["models"]:
        macro = mod.get("macro") or {}
        models.append(_compact({
            "id": ML_ID, "name": mod["name"]["ru"], "task": mod["task"]["ru"], "algorithm": mod["algorithm"]["name"],
            "features": mod["algorithm"]["features"], "explain": mod["algorithm"]["explain"],
            "training_data": f"{mod['data'].get('source')}; страны: {', '.join(mod['data'].get('countries') or [])}",
            "validation": "leave-one-country-out (обучение на двух странах, проверка на третьей)",
            "metrics_macro": {k: {mk: _v(mv) for mk, mv in v.items() if mv is not None} for k, v in macro.items()},
            "metrics_by_country": {c["name"]["ru"]: {k: {mk: _v(mv) for mk, mv in v.items() if mv is not None}
                                                     for k, v in c["methods"].items()} for c in mod["countries"]},
            "effect": f"до {rules.ML_POINTS} баллов из 100; считается при {mod['effect']['min_joint_lots']}+ "
                      f"совместных лотах тройки; лотов с сигналом: {mod['effect'].get('lots_with_signal')}",
            "note": "Модель обучена на данных Швейцарии, Японии и Италии; для узбекских лотов — справочно.",
        }))
    return {
        "checks": [{"id": c["id"], "stage": "1" if c["phase"] == "during" else "2", "points": c["points"],
                    "title": c["title"]["ru"], "law": c["law"]} for c in sc["checks"]],
        "stages": {"1": "до подписания договора, 100 баллов", "2": "после подписания договора, 100 баллов"},
        "levels": [{"level": lv["name"]["ru"], "uz": lv["name"]["uz"], "min_score": lv["min"]} for lv in sc["levels"]],
        "formula": sc["formula"]["ru"],
        "models": models,
        "coverage": _compact({k: m["coverage"].get(k) for k in ("dataset", "n_lots", "n_bids", "n_companies", "period",
                                                                 "checks_computed_share")}),
        "labels_available": m["limitations"]["labels_available"],
        "sources": ["/how"],
    }


# --------------------------------------------------------------------------------------- описание для модели

_S = {"type": "string"}
_FILTERS = {"type": "object", "description": "Фильтры (все необязательные)", "properties": {
    "region": _S, "category": _S, "customer": {"type": "string", "description": "ИНН или часть названия заказчика"},
    "date_from": {"type": "string", "description": "ГГГГ-ММ-ДД, ГГГГ-ММ или ГГГГ"},
    "date_to": {"type": "string", "description": "ГГГГ-ММ-ДД, ГГГГ-ММ или ГГГГ"},
    "risk_level": {"type": "string", "description": "urgent, high, medium, low (можно через запятую)"},
    "min_bidders": {"type": "integer"}, "max_bidders": {"type": "integer"}}}

TOOLS: list[dict] = [
    {"name": "get_lot",
     "description": "Карточка лота: заказчик, цены, победитель, все заявки участников, баллы и сработавшие признаки. "
                    "Пример: «Кто участвовал в SYN-000748 и кто выиграл?»",
     "input_schema": {"type": "object", "properties": {
         "tender_id": {"type": "string", "description": "Номер лота: SYN-000748, MC-293439 или только цифры"}},
         "required": ["tender_id"]}},
    {"name": "get_check_details",
     "description": "Полные исходные данные одной проверки лота: что именно нашли и в каких записях. C8 — звонки и "
                    "сообщения пары участников (ответ оператора, период, номер запроса, основание); C6 — файлы заявок и "
                    "их автор; C7 — время подачи; B3/B5 — допсоглашения; C4 — субподряды; C2 — общие реквизиты; A1 — "
                    "заявки. triggered_by — значения, из-за которых проверка сработала. Пример: «Объясни C8 в лоте SYN-000457»",
     "input_schema": {"type": "object", "properties": {
         "tender_id": {"type": "string", "description": "Номер лота"},
         "check_id": {"type": "string", "description": "ID проверки: A1…D8"},
         "lang": {"type": "string", "enum": ["ru", "uz"], "description": "Язык подписей = язык вопроса"}},
         "required": ["tender_id", "check_id"]}},
    {"name": "get_risk",
     "description": "Почему лот в очереди: Балл 1 и Балл 2, итоговый балл и уровень, сработавшие признаки с баллами и "
                    "статьями, ML-признак C9 с SHAP, что не посчитано. Для группы — по ИНН участников. "
                    "Пример: «Почему лот SYN-000748 в очереди?»",
     "input_schema": {"type": "object", "properties": {
         "tender_id": _S, "stirs": {"type": "array", "items": _S, "description": "ИНН участников группы"},
         "group_id": _S}}},
    {"name": "find_lots_with_companies",
     "description": "Лоты, где вместе участвовали все указанные фирмы (ИНН), их ставки и победители. exact=true — "
                    "только лоты ровно с этой группой. Пример: «Где ещё вместе участвовали 928195150 и 973379556?»",
     "input_schema": {"type": "object", "properties": {
         "stirs": {"type": "array", "items": _S, "description": "ИНН фирм (2 и больше)"},
         "exact": {"type": "boolean", "default": False}}, "required": ["stirs"]}},
    {"name": "get_company",
     "description": "Профиль фирмы по ИНН или части названия: заявки, победы, заказчики, частые соучастники, история "
                    "лотов. Пример: «Где ещё участвовала фирма 928195150?»",
     "input_schema": {"type": "object", "properties": {"stir_or_name": _S}, "required": ["stir_or_name"]}},
    {"name": "top_pairs",
     "description": "Самые частые пары фирм, подававших заявки в одних лотах, с победами каждой. С customer — только "
                    "лоты этого заказчика. Пример: «Самые частые пары у заказчика Sirdaryo?»",
     "input_schema": {"type": "object", "properties": {
         "limit": {"type": "integer", "default": 10},
         "customer": {"type": "string", "description": "ИНН или часть названия заказчика"}}}},
    {"name": "search_lots",
     "description": "Список лотов по фильтрам (регион, категория, заказчик, слова в названии, цена, уровень, период), "
                    "самые высокие баллы первыми. Пример: «Покажи срочные лоты в Ташкентской области»",
     "input_schema": {"type": "object", "properties": {
         "region": _S, "category": _S, "customer": _S, "query": {"type": "string", "description": "Слово из названия"},
         "min_price": {"type": "number"}, "max_price": {"type": "number"},
         "risk_level": {"type": "string", "description": "urgent, high, medium, low"},
         "date_from": _S, "date_to": _S, "limit": {"type": "integer", "default": 20}}}},
    {"name": "get_stats",
     "description": "Готовые сводки по лотам: число, суммы цен, скидки, доля, средний балл — с группировкой по региону, "
                    "категории, заказчику, месяцу или уровню. Пример: «Сколько лотов с 2 участниками по регионам "
                    "за 2026 год?» → metric=count, group_by=region, filters={max_bidders: 2, date_from: 2026, date_to: 2026}",
     "input_schema": {"type": "object", "properties": {
         "metric": {"type": "string", "enum": list(STAT_METRICS)},
         "group_by": {"type": ["string", "null"], "enum": [*STAT_GROUPS, None]},
         "filters": _FILTERS}, "required": ["metric"]}},
    {"name": "get_knowledge",
     "description": "Справочник: что значит проверка (A1…D8, C9), её порог, статья закона и что проверить; способы "
                    "закупки и сроки подачи; законы; уровни риска; порядок действий инспектора; схемы сговора. "
                    "Пример: «Что такое проверка A3 и какая статья?», «Сколько дней даётся на подачу заявок?»",
     "input_schema": {"type": "object", "properties": {
         "query": {"type": "string", "description": "Вопрос пользователя или ключевые слова"},
         "check_id": {"type": "string", "description": "Номер проверки, например C1"}}}},
    {"name": "get_methodology",
     "description": "Как устроен балл: все признаки с весами и статьями, две стадии, пороги уровней, модель ставок и её "
                    "метрики. Пример: «Какие модели использует UzBrias и насколько они точны?»",
     "input_schema": {"type": "object", "properties": {}}},
]

TOOL_FUNCS = {"get_lot": get_lot, "get_check_details": get_check_details, "get_risk": get_risk, "find_lots_with_companies": find_lots_with_companies,
              "get_company": get_company, "top_pairs": top_pairs, "search_lots": search_lots,
              "get_stats": get_stats, "get_methodology": get_methodology, "get_knowledge": get_knowledge}


def openai_tools() -> list[dict]:
    return [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                              "parameters": t["input_schema"]}} for t in TOOLS]


# --------------------------------------------------------------------------------------- запуск

def _mask(result: dict) -> dict:
    """UZBRIAS_PUBLIC_DEMO=1: ИНН и названия фирм → псевдонимы (bidrig/privacy.py) до отправки в модель."""
    key = privacy._key()
    s = store()
    names = {}
    if "name" in s.companies:
        names = {str(n): str(i) for i, n in zip(s.companies["company_id"], s.companies["name"])
                 if isinstance(n, str) and len(n) > 3 and not str(n).startswith("F-")}

    def walk(x):
        if isinstance(x, str):
            return privacy.mask_text(x, key, names)
        if isinstance(x, list):
            return [walk(v) for v in x]
        if isinstance(x, dict):
            return {k: walk(v) for k, v in x.items()}
        return x
    return walk(result)


def run_tool(name: str, args: dict | None) -> dict:
    """Выполняет инструмент. В лог — только имя, время и размер ответа (без ИНН и содержимого)."""
    fn = TOOL_FUNCS.get(name)
    t0 = time.perf_counter()
    if fn is None:
        res: dict = {"error": f"Неизвестный инструмент {name}. Доступны: {', '.join(TOOL_FUNCS)}"}
    elif not isinstance(args, dict):
        res = {"error": "Аргументы должны быть объектом JSON"}
    else:
        try:
            res = clean(fn(**{k: v for k, v in args.items() if not k.startswith("_")}))
            if privacy.enabled():
                res = _mask(res)
        except (TypeError, ToolError) as e:
            res = {"error": f"Неверные аргументы: {e}"}
        except Exception as e:  # noqa: BLE001 — ошибка инструмента уходит модели как текст
            res = {"error": f"{type(e).__name__}: {e}"}
    size = len(json.dumps(res, ensure_ascii=False, default=str))
    log.info("tool=%s ms=%d bytes=%d error=%s", name, (time.perf_counter() - t0) * 1000, size, "error" in res)
    return res


def status_text(name: str, args: dict | None, lang: str = "ru") -> str:
    """Что сейчас делается — для строки статуса в чате."""
    a = args or {}
    lot = a.get("tender_id") or ""
    ru = {"get_lot": f"Ищу лот {lot}…", "get_risk": f"Смотрю баллы и признаки {lot}…".replace("  ", " "),
          "find_lots_with_companies": "Ищу общие лоты фирм…", "get_company": "Собираю профиль фирмы…",
          "top_pairs": "Ищу частые пары участников…", "search_lots": "Подбираю лоты по фильтрам…",
          "get_stats": "Считаю статистику…", "get_methodology": "Открываю методику…",
          "get_knowledge": "Смотрю справочник по законам и проверкам…",
          "get_check_details": f"Открываю полные данные проверки {a.get('check_id', '')} лота {lot}…"}
    uz = {"get_lot": f"{lot} lotini qidiryapman…", "get_risk": f"{lot} ballari va belgilarini ko‘ryapman…",
          "find_lots_with_companies": "Firmalarning umumiy lotlarini qidiryapman…",
          "get_company": "Firma ma’lumotlarini yig‘yapman…", "top_pairs": "Tez-tez birga qatnashgan juftlarni qidiryapman…",
          "search_lots": "Filtrlar bo‘yicha lotlarni tanlayapman…", "get_stats": "Statistikani hisoblayapman…",
          "get_methodology": "Metodikani ochyapman…", "get_knowledge": "Qonunlar va tekşiruvlar ma’lumotnomasini kóryapman…",
          "get_check_details": f"{lot} lotidagi {a.get('check_id', '')} tekshiruvining to‘liq ma’lumotlarini ochyapman…"}
    return ((uz if lang == "uz" else ru).get(name) or ("Ishlayapman…" if lang == "uz" else "Работаю с данными…")).strip()


def summarize(name: str, res: dict) -> str:
    """Короткий итог вызова для свёрнутого списка инструментов."""
    if "error" in res:
        return f"ошибка: {res['error']}"
    if name == "get_check_details":
        return (f"{res['tender_id']} · {res['id']}: {res.get('status')}, записей {sum(len(t.get('rows', [])) for t in res.get('tables', []))}"
                if res.get("found") else res.get("message", "не найдена"))
    if name == "get_lot":
        return (f"{res['lot']['tender_id']}: заявок {len(res['bids'])}, балл {res['score'].get('final_score')}"
                if res.get("found") else res.get("message", "не найден"))
    if name == "get_risk":
        t = res.get("tender") or {}
        return f"{t.get('tender_id', '')}: балл {t.get('final_score')}".strip() if t else f"групп: {len(res.get('groups', []))}"
    if name == "find_lots_with_companies":
        return f"вместе: {res['n_lots_together_any_composition']}, только эта группа: {res['n_lots_only_this_group']}"
    if name == "get_company":
        return (f"{res['profile'].get('name') or res['profile']['inn']}: заявок {res['n_bids']}, побед {res['n_wins']}"
                if res.get("found") else res.get("message", "не найдена"))
    if name == "top_pairs":
        return f"пар: {len(res.get('pairs', []))}"
    if name == "search_lots":
        return f"найдено лотов: {res['total']}"
    if name == "get_stats":
        return f"строк: {len(res['rows'])}, лотов: {res['n_lots']}"
    if name == "get_knowledge":
        return "карточек: " + str(len(res.get("cards", []))) + " (" + ", ".join(c["id"] for c in res.get("cards", [])) + ")"
    if name == "get_methodology":
        return f"признаков: {len(res['checks'])}, моделей: {len(res['models'])}"
    return "ok"
