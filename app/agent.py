"""LLM-агент инспектора: вопросы о лотах, фирмах и заказчиках, ответы по таблицам с подтверждением.

Агент — цикл вызова инструментов (tool use). Модель работает ЛОКАЛЬНО — на этом компьютере, на домашнем
сервере или на сервере Комитета — через OpenAI-совместимый /v1/chat/completions (Ollama, LM Studio, vLLM,
llama.cpp). Облачных API нет: данные закупок не покидают локальную сеть. Инструменты — чистый pandas
поверх таблиц (STIR и ID — строки).

Настройки окружения (можно положить в .env в корне, он в .gitignore):
  BIDRIG_LLM_URL          адрес сервера модели, по умолчанию http://localhost:11434/v1 (Ollama);
                          LM Studio — http://localhost:1234/v1; домашний сервер — http://192.168.x.x:11434/v1
  BIDRIG_LLM_MODEL        модель на сервере (например qwen3:8b); по умолчанию — первая, которую он отдаёт
  BIDRIG_LLM_API_KEY      ключ, если сервер запущен с ним (vLLM --api-key); Ollama и LM Studio без ключа
  BIDRIG_LLM_ALLOW_REMOTE 1 — разрешить адрес вне локальной сети (только для своего сервера)
  BIDRIG_LLM_TEMPERATURE, BIDRIG_LLM_MAX_TOKENS, BIDRIG_LLM_TIMEOUT, BIDRIG_LLM_TOOL_CHARS — тонкая настройка
  BIDRIG_REAL_DATA        папка с таблицами (по умолчанию — те, что пишет пайплайн рядом с баллами)
  BIDRIG_RISK_ARTIFACTS   папка с баллами (по умолчанию — как у API)
"""

from __future__ import annotations

import ipaddress
import json
import math
import os
import socket
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import urlparse

import httpx
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
MAX_TURNS = 12
MAX_ROWS = 50  # ограничение строк в ответе инструмента, чтобы не раздувать контекст


class AgentConfigError(RuntimeError):
    """Агент не может работать: сервер локальной модели не запущен или адрес не локальный."""


# --- данные --------------------------------------------------------------------------------

def _synthetic() -> bool:
    from app.data import source
    return source() == "synthetic"


def data_dir() -> Path:
    """synthetic (default): the lot and bid tables the pipeline writes next to the scores (artifacts_synthetic);
    real: the downloaded tables (data/external/shaffof)."""
    default = (ROOT / "artifacts_synthetic" if _synthetic()
               else ROOT / "Uzbek_BRIAS_Data" / "data" / "external" / "shaffof")
    return Path(os.environ.get("BIDRIG_REAL_DATA", default))


def risk_dir() -> Path:
    from app.data import artifacts_dir
    return Path(os.environ.get("BIDRIG_RISK_ARTIFACTS", artifacts_dir()))


@dataclass
class Store:
    tenders: pd.DataFrame
    bids: pd.DataFrame
    companies: pd.DataFrame
    links: pd.DataFrame
    features: pd.DataFrame
    names: dict[str, str] = field(default_factory=dict)


def _num(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    for c in cols:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def _bool(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    for c in cols:
        if c in df.columns:
            df[c] = df[c].astype(str).str.lower().eq("true")
    return df


@lru_cache(maxsize=1)
def store() -> Store:
    d = data_dir()
    if not (d / "tenders.csv").exists():
        raise FileNotFoundError(f"Не найдены таблицы реальных данных в {d}")
    read = lambda name: pd.read_csv(d / name, dtype=str, keep_default_na=False, na_values=[""])  # noqa: E731
    tenders = _num(read("tenders.csv"), ["starting_price_uzs", "winning_price_uzs", "portal_bidders"])
    bids = _bool(_num(read("bids.csv"), ["bid_price_uzs"]), ["is_winner", "is_reserve", "is_disqualified"])
    # Downloaded data (bidrig.sources) has no separate company and link tables: derive them from the bids.
    companies = (read("companies.csv") if (d / "companies.csv").exists() else
                 bids.groupby("company_stir", as_index=False).agg(company_name=("company_name", "first")))
    links = (_num(read("company_links.csv"), ["joint_tender_count"]) if (d / "company_links.csv").exists() else
             pd.DataFrame(columns=["company_a_stir", "company_b_stir", "link_type", "joint_tender_count"]))
    features = (pd.read_parquet(d / "features.parquet") if (d / "features.parquet").exists()
                else pd.DataFrame(columns=["tender_id"]))
    # Columns of the old snapshot that the downloaded tables do not have: keep the tools working.
    for col, val in {"protocol_url": None, "cohort": "catalog", "status": None}.items():
        if col not in tenders:
            tenders[col] = val
    if "submitted_date" not in bids and "submitted_at" in bids:
        bids["submitted_date"] = bids["submitted_at"].str[:10]
    for col in ("address", "region", "registry_verified"):
        if col not in companies:
            companies[col] = None
    names = dict(zip(companies["company_stir"], companies["company_name"]))
    return Store(tenders, bids, companies, links, features, names)


def _clean(v: Any) -> Any:
    """Приводит значения pandas/numpy к JSON: NaN → None, целые суммы → int."""
    if isinstance(v, dict):
        return {k: _clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_clean(x) for x in v]
    if v is None or v is pd.NA or v is pd.NaT:
        return None
    if hasattr(v, "item") and not isinstance(v, (str, bytes)):
        v = v.item()
    if isinstance(v, float):
        if math.isnan(v):
            return None
        if v.is_integer():
            return int(v)
        return round(v, 6)
    return v


def _rows(df: pd.DataFrame, cols: list[str] | None = None) -> list[dict]:
    if cols:
        df = df[[c for c in cols if c in df.columns]]
    return [_clean(r) for r in df.to_dict(orient="records")]


def _norm_tender_id(tid: str) -> str:
    tid = str(tid).strip().upper()
    if tid.isdigit():
        s = store()
        hit = s.tenders.loc[s.tenders["lot_number"] == tid, "tender_id"]  # публичный номер лота
        if not len(hit):  # номер без префикса: MC-293439 или синтетический SYN-001436
            hit = s.tenders.loc[s.tenders["tender_id"].str.split("-").str[-1] == tid, "tender_id"]
        return hit.iloc[0] if len(hit) else f"MC-{tid}"
    if tid.startswith(("MC-", "SYN-")):
        return tid
    return f"MC-{tid.removeprefix('MC')}"


def _company_label(stir: str | None) -> dict:
    s = store()
    return {"stir": stir, "name": s.names.get(stir)} if stir else {"stir": None, "name": None}


# --- инструменты ---------------------------------------------------------------------------

LOT_COLS = ["tender_id", "lot_number", "title", "customer_stir", "customer_name", "region", "category",
            "starting_price_uzs", "published_date", "award_date", "winner_stir", "winning_price_uzs",
            "portal_bidders", "status", "cohort", "bid_coverage", "source_url", "protocol_url"]
FEATURE_COLS = ["observed_bids", "n_bidders", "cv_bids", "rel_distance", "rel_distance_vs_history",
                "discount", "group_repeat", "winner_rotation", "linked_bidders"]


def get_lot(tender_id: str) -> dict:
    s = store()
    tid = _norm_tender_id(tender_id)
    lot = s.tenders[s.tenders["tender_id"] == tid]
    if lot.empty:
        return {"found": False, "tender_id": tid, "message": f"Лот {tid} не найден в tenders.csv"}
    card = _rows(lot, LOT_COLS)[0]
    card["winner_name"] = s.names.get(card.get("winner_stir"))
    bids = s.bids[s.bids["tender_id"] == tid].sort_values("bid_price_uzs")
    start = card.get("starting_price_uzs")
    bid_rows = []
    for r in _rows(bids, ["company_stir", "bid_price_uzs", "is_winner", "is_reserve", "is_disqualified",
                          "submitted_date"]):
        r["company_name"] = s.names.get(r["company_stir"])
        if start and r.get("bid_price_uzs") is not None:
            r["discount_vs_start"] = round(1 - r["bid_price_uzs"] / start, 4)
        bid_rows.append(r)
    feat = s.features[s.features["tender_id"] == tid]
    notes = []
    if card.get("bid_coverage") != "complete":
        notes.append(
            f"В архиве нет снимка результатов (bid_coverage={card.get('bid_coverage')}): заявки, цены "
            f"участников и победитель не известны. portal_bidders={card.get('portal_bidders')} — число "
            "участников по данным площадки, сами заявки в архиве отсутствуют.")
    if not card.get("protocol_url"):
        notes.append("Ссылка на протокол (protocol_url) отсутствует — сверять по source_url.")
    return {
        "found": True,
        "lot": card,
        "bids": bid_rows,
        "n_bids_in_archive": len(bid_rows),
        "features": _rows(feat, FEATURE_COLS)[0] if not feat.empty else None,
        "data_notes": notes,
        "sources": [u for u in (card.get("protocol_url"), card.get("source_url")) if u],
    }


def find_lots_with_companies(stirs: list[str], exact: bool = False, complete_only: bool = True) -> dict:
    s = store()
    stirs = sorted({str(x).strip() for x in stirs if str(x).strip()})
    if len(stirs) < 2:
        return {"error": "Нужно минимум два STIR"}
    unknown = [x for x in stirs if x not in set(s.bids["company_stir"])]
    by_lot = s.bids.groupby("tender_id")["company_stir"].apply(set)
    target = set(stirs)
    all_shared = sorted(t for t, v in by_lot.items() if target <= v)
    exact_shared = [t for t in all_shared if by_lot[t] == target]
    lots = s.tenders.set_index("tender_id")
    picked = exact_shared if exact else all_shared
    if complete_only:
        picked = [t for t in picked if t in lots.index
                  and lots.at[t, "cohort"] == "catalog_2026" and lots.at[t, "bid_coverage"] == "complete"]
    wins = {x: 0 for x in stirs}
    wins_other = 0
    out = []
    for tid in sorted(picked, key=lambda t: (str(lots.at[t, "award_date"]) if t in lots.index else "", t)):
        lot = lots.loc[tid] if tid in lots.index else None
        start = _clean(lot["starting_price_uzs"]) if lot is not None else None
        lb = s.bids[s.bids["tender_id"] == tid]
        prices = {r.company_stir: _clean(r.bid_price_uzs) for r in lb.itertuples()}
        winner = lot["winner_stir"] if lot is not None and isinstance(lot["winner_stir"], str) else None
        if winner in wins:
            wins[winner] += 1
        elif winner:
            wins_other += 1
        out.append({
            "tender_id": tid,
            "customer_name": _clean(lot["customer_name"]) if lot is not None else None,
            "award_date": _clean(lot["award_date"]) if lot is not None else None,
            "starting_price_uzs": start,
            "n_bidders_in_archive": len(lb),
            "bids_of_group": {x: prices.get(x) for x in stirs},
            "bid_at_starting_price": [x for x in stirs if start and prices.get(x) == start],
            "winner_stir": winner,
            "winning_price_uzs": _clean(lot["winning_price_uzs"]) if lot is not None else None,
            "protocol_url": _clean(lot["protocol_url"]) if lot is not None else None,
            "source_url": _clean(lot["source_url"]) if lot is not None else None,
        })
    return {
        "companies": [_company_label(x) for x in stirs],
        "unknown_stirs": unknown,
        "filters": {"exact": exact, "complete_only": complete_only},
        "n_lots": len(out),
        "n_lots_together_any_composition": len(all_shared),
        "n_lots_only_this_group": len(exact_shared),
        "wins_by_company": wins,
        "wins_by_other_participants": wins_other,
        "lots": out[:MAX_ROWS],
        "truncated": len(out) > MAX_ROWS,
        "note": "Совместное участие (co_bid) — наблюдение для проверки, а не доказательство сговора.",
        "sources": [u for r in out[:MAX_ROWS] for u in (r["protocol_url"] or r["source_url"],) if u],
    }


def get_company(stir_or_name: str) -> dict:
    s = store()
    q = str(stir_or_name).strip()
    c = s.companies[s.companies["company_stir"] == q]
    if c.empty:
        mask = s.companies["company_name"].str.contains(q, case=False, regex=False, na=False)
        c = s.companies[mask]
    if c.empty:
        in_bids = s.bids[s.bids["company_stir"] == q]
        if in_bids.empty:
            return {"found": False, "query": q, "message": "Компания не найдена в companies.csv/bids.csv"}
        c = pd.DataFrame([{"company_stir": q}])
    if len(c) > 1:
        return {"found": False, "query": q, "message": "Найдено несколько компаний, уточните STIR",
                "candidates": _rows(c, ["company_stir", "company_name", "region"])[:20]}
    prof = _rows(c, ["company_stir", "company_name", "region", "address", "location_status", "location_notes",
                     "registry_verified", "location_source_url"])[0]
    stir = prof["company_stir"]
    b = s.bids[s.bids["company_stir"] == stir].merge(
        s.tenders[["tender_id", "customer_name", "region", "starting_price_uzs", "award_date", "protocol_url",
                   "source_url"]], on="tender_id", how="left", suffixes=("", "_lot"))
    b = b.sort_values("award_date")
    wins_all = s.tenders[s.tenders["winner_stir"] == stir]
    links = s.links[(s.links["company_a_stir"] == stir) | (s.links["company_b_stir"] == stir)].copy()
    links["partner"] = links["company_a_stir"].where(links["company_b_stir"] == stir, links["company_b_stir"])
    links = links.sort_values("joint_tender_count", ascending=False).head(10)
    history = _rows(b, ["tender_id", "award_date", "customer_name", "region", "starting_price_uzs",
                        "bid_price_uzs", "is_winner", "is_disqualified", "protocol_url", "source_url"])
    lot_regions = b["region"].dropna()
    return {
        "found": True,
        "profile": prof,
        "n_bids": len(b),
        "n_wins": int(b["is_winner"].sum()),
        "win_rate": round(float(b["is_winner"].mean()), 3) if len(b) else None,
        "n_wins_in_tenders_csv": len(wins_all),
        "wins_by_customer": _clean(wins_all["customer_name"].value_counts().head(10).to_dict()),
        "lot_regions": _clean(lot_regions.value_counts().to_dict()),
        "top_co_bidders": [{"stir": r.partner, "name": s.names.get(r.partner),
                            "joint_tender_count": _clean(r.joint_tender_count),
                            "first_seen": r.first_seen, "last_seen": r.last_seen} for r in links.itertuples()],
        "history": history[:MAX_ROWS],
        "history_truncated": len(history) > MAX_ROWS,
        "data_notes": [
            "Регион/адрес — из публичных каталогов, registry_verified=False: актуальность на дату закупки не подтверждена."
        ] if str(prof.get("registry_verified")).lower() != "true" else [],
        "sources": [u for u in [prof.get("location_source_url")] + [h.get("protocol_url") or h.get("source_url")
                                                                    for h in history[:10]] if u],
    }


def top_pairs(limit: int = 10, customer: str | None = None) -> dict:
    s = store()
    limit = max(1, min(int(limit or 10), MAX_ROWS))
    if not customer:
        df = s.links.sort_values(["joint_tender_count", "company_a_stir"], ascending=[False, True]).head(limit)
        pairs = [{"company_a": _company_label(r.company_a_stir), "company_b": _company_label(r.company_b_stir),
                  "joint_tender_count": _clean(r.joint_tender_count), "first_seen": r.first_seen,
                  "last_seen": r.last_seen} for r in df.itertuples()]
        return {"source_table": "company_links.csv (co_bid)", "pairs": pairs,
                "note": "Частое совместное участие — повод для проверки, не доказательство.",
                "sources": ["https://tender.mc.uz/tender-list"]}
    q = str(customer).strip()
    lots = s.tenders[(s.tenders["customer_stir"] == q)
                     | s.tenders["customer_name"].str.contains(q, case=False, regex=False, na=False)]
    if lots.empty:
        return {"pairs": [], "message": f"Заказчик «{q}» не найден"}
    b = s.bids[s.bids["tender_id"].isin(lots["tender_id"])]
    winners = lots.set_index("tender_id")["winner_stir"]
    counts: dict[tuple[str, str], list[str]] = {}
    for tid, grp in b.groupby("tender_id"):
        members = sorted(set(grp["company_stir"]))
        for i, a in enumerate(members):
            for bb in members[i + 1:]:
                counts.setdefault((a, bb), []).append(tid)
    ranked = sorted(counts.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:limit]
    pairs = []
    for (a, bb), tids in ranked:
        pairs.append({"company_a": _company_label(a), "company_b": _company_label(bb),
                      "joint_tender_count": len(tids), "tender_ids": tids[:20],
                      "wins_a": int(sum(winners.get(t) == a for t in tids)),
                      "wins_b": int(sum(winners.get(t) == bb for t in tids))})
    return {"customers": sorted(lots["customer_name"].dropna().unique().tolist())[:5],
            "n_customer_lots": len(lots), "n_customer_lots_with_bids": int(b["tender_id"].nunique()),
            "pairs": pairs, "note": "Подсчёт только по лотам с заявками в архиве (bids.csv).",
            "sources": lots.loc[lots["tender_id"].isin(b["tender_id"]), "protocol_url"].dropna().head(10).tolist()}


def search_lots(region: str | None = None, category: str | None = None, customer: str | None = None,
                query: str | None = None, min_price: float | None = None, max_price: float | None = None,
                complete_only: bool = False, limit: int = 20) -> dict:
    s = store()
    df = s.tenders
    contains = lambda col, v: df[col].str.contains(str(v), case=False, regex=False, na=False)  # noqa: E731
    if region:
        df = df[contains("region", region)]
    if category:
        df = df[contains("category", category)]
    if customer:
        df = df[(df["customer_stir"] == str(customer)) | contains("customer_name", customer)]
    if query:
        df = df[contains("title", query)]
    if min_price is not None:
        df = df[df["starting_price_uzs"] >= float(min_price)]
    if max_price is not None:
        df = df[df["starting_price_uzs"] <= float(max_price)]
    if complete_only:
        df = df[df["bid_coverage"] == "complete"]
    limit = max(1, min(int(limit or 20), MAX_ROWS))
    page = df.sort_values(["award_date", "tender_id"], ascending=False).head(limit)
    return {
        "total": len(df),
        "n_with_complete_bids": int((df["bid_coverage"] == "complete").sum()),
        "lots": _rows(page, ["tender_id", "title", "customer_name", "region", "category", "starting_price_uzs",
                             "award_date", "winner_stir", "winning_price_uzs", "portal_bidders",
                             "bid_coverage", "protocol_url", "source_url"]),
        "truncated": len(df) > limit,
        "sources": [r for r in page["protocol_url"].fillna(page["source_url"]).tolist() if r],
    }


def _risk_reasons(v: Any) -> list[str]:
    return [r.strip() for r in str(v or "").split("|") if r.strip()]


def get_risk(tender_id: str | None = None, stirs: list[str] | None = None, group_id: str | None = None) -> dict:
    d = risk_dir()
    ts_path, gr_path = d / "tender_scores.csv", d / "cartel_groups.json"
    if not ts_path.exists() and not gr_path.exists():
        return {"available": False,
                "message": f"Скор риска пока недоступен: артефакты {d.name}/ ещё не построены. "
                           "Отвечай по фактам из таблиц."}
    out: dict[str, Any] = {"available": True, "artifacts": d.name,
                           "note": ("Два отдельных балла 0–100: score_during — во время тендера (14 проверок), "
                                    "score_after — после тендера (4 проверки). Уровней нет. "
                                    "Балл — приоритет для проверки, не доказательство сговора.")}
    if tender_id:
        tid = _norm_tender_id(tender_id)
        if ts_path.exists():
            ts = pd.read_csv(ts_path, dtype={"tender_id": str})
            row = ts[ts["tender_id"] == tid]
            if row.empty:
                out["tender"] = {"tender_id": tid, "message": "Лот отсутствует в tender_scores.csv"}
            else:
                r = _clean(row.iloc[0].to_dict())
                out["tender"] = {k: r.get(k) for k in ("tender_id", "score_during", "score_after", "checks_during",
                                                       "checks_after", "protocol_url", "source_url")}
                for k in ("checks_during", "checks_after"):   # пусто = проверки посчитаны, ни одна не сработала
                    if not out["tender"][k]:
                        out["tender"][k] = "ни одна проверка не сработала"
                checks_path = d / "checks.json"
                if checks_path.exists():
                    rows = json.loads(checks_path.read_text(encoding="utf-8")).get(tid, [])
                    out["tender"]["not_computed"] = [c["id"] for c in rows if c.get("status") == "na"]
                out["tender"]["top_reasons"] = _risk_reasons(r.get("top_reasons"))
        exp_path = d / "explanations.json"
        if exp_path.exists():
            out["explanation"] = json.loads(exp_path.read_text(encoding="utf-8")).get(tid, [])
    if (stirs or group_id) and gr_path.exists():
        groups = json.loads(gr_path.read_text(encoding="utf-8"))
        target = {str(x) for x in stirs or []}
        hits = [g for g in groups if (group_id and str(g.get("group_id")) == str(group_id))
                or (target and target <= {str(m) for m in g.get("members", [])})]
        out["groups"] = hits[:10]
        if not hits:
            out["groups_message"] = "Группа с такими участниками не найдена в cartel_groups.json"
    return _clean(out)


# --- описание инструментов для модели -------------------------------------------------------

_STR = {"type": "string"}
TOOLS: list[dict] = [
    {
        "name": "get_lot",
        "description": "Карточка лота из tenders.csv (заказчик, регион, стартовая цена, победитель, покрытие данных, "
                       "protocol_url/source_url), все заявки из bids.csv с названиями компаний и скидкой от стартовой "
                       "цены, признаки из features.parquet. data_notes перечисляет пропуски данных. "
                       "Принимает tender_id вида SYN-001335 (синтетический набор) или MC-293439 (открытые данные), номер без префикса или lot_number.",
        "input_schema": {"type": "object", "properties": {"tender_id": _STR}, "required": ["tender_id"]},
    },
    {
        "name": "find_lots_with_companies",
        "description": "Лоты, где одновременно подавали заявки все указанные компании (STIR). exact=true — только лоты, "
                       "где участвовала ровно эта группа и никто больше. complete_only=true (по умолчанию) — только "
                       "полные лоты catalog_2026 с bid_coverage=complete. Возвращает цены каждой компании, победителя, "
                       "ставки на стартовой цене, ссылки, а также счётчики: всего совместных лотов при любом составе и "
                       "лотов только с этой группой.",
        "input_schema": {"type": "object", "properties": {
            "stirs": {"type": "array", "items": _STR, "description": "STIR (ИНН) компаний, строки"},
            "exact": {"type": "boolean", "default": False},
            "complete_only": {"type": "boolean", "default": True},
        }, "required": ["stirs"]},
    },
    {
        "name": "get_company",
        "description": "Профиль компании по STIR или части названия: регион и адрес (с качеством источника), число "
                       "заявок и побед, победы по заказчикам, частые соучастники (company_links), история участия "
                       "со ссылками. Если найдено несколько — вернёт кандидатов.",
        "input_schema": {"type": "object", "properties": {"stir_or_name": _STR}, "required": ["stir_or_name"]},
    },
    {
        "name": "top_pairs",
        "description": "Самые частые пары совместного участия (co_bid). Без customer — по всей выборке из "
                       "company_links.csv; с customer (STIR или часть названия заказчика) — пары внутри лотов этого "
                       "заказчика, с числом побед каждой стороны.",
        "input_schema": {"type": "object", "properties": {
            "limit": {"type": "integer", "default": 10}, "customer": _STR}},
    },
    {
        "name": "search_lots",
        "description": "Поиск лотов в tenders.csv по региону, категории, заказчику, словам в названии и диапазону "
                       "стартовой цены (сумы). complete_only=true — только лоты с полными заявками. Возвращает total и "
                       "первые limit лотов (свежие первыми).",
        "input_schema": {"type": "object", "properties": {
            "region": _STR, "category": _STR, "customer": _STR,
            "query": {"type": "string", "description": "Подстрока названия лота"},
            "min_price": {"type": "number"}, "max_price": {"type": "number"},
            "complete_only": {"type": "boolean", "default": False},
            "limit": {"type": "integer", "default": 20},
        }},
    },
    {
        "name": "get_risk",
        "description": "Скор риска и причины из артефактов модели (artifacts_real): для лота (tender_id) и/или "
                       "группы-кандидата (stirs участников или group_id). Если артефакты не построены — сообщает, что "
                       "скор недоступен.",
        "input_schema": {"type": "object", "properties": {
            "tender_id": _STR, "stirs": {"type": "array", "items": _STR}, "group_id": _STR}},
    },
]

TOOL_FUNCS = {
    "get_lot": get_lot,
    "find_lots_with_companies": find_lots_with_companies,
    "get_company": get_company,
    "top_pairs": top_pairs,
    "search_lots": search_lots,
    "get_risk": get_risk,
}


@lru_cache(maxsize=1)
def _aliases() -> tuple[dict, dict, dict]:
    """Public demo: firm tax ID -> pseudonym, and back (the model may ask about F-XXXXXX)."""
    from bidrig import privacy
    key = privacy._key()
    firms = {str(x) for x in store().bids["company_stir"].dropna()}
    fwd = {f: privacy.pseudonym(f, key) for f in firms}
    names = {str(n): str(sid) for sid, n in store().names.items() if isinstance(n, str) and len(n) > 3}
    return fwd, {v: k for k, v in fwd.items()}, names


def _mask(result: dict) -> dict:
    from bidrig import privacy
    fwd, _, names = _aliases()
    text = json.dumps(result, ensure_ascii=False, default=str)
    for name in sorted(names, key=len, reverse=True):          # names first, longest first
        text = text.replace(json.dumps(name, ensure_ascii=False)[1:-1], fwd.get(names[name], names[name]))
    for stir, alias in fwd.items():
        text = text.replace(stir, alias)
    return json.loads(text)


def _unmask(args: dict) -> dict:
    _, back, _ = _aliases()
    text = json.dumps(args, ensure_ascii=False)
    for alias, stir in back.items():
        text = text.replace(alias, stir)
    return json.loads(text)


def run_tool(name: str, args: dict) -> dict:
    from bidrig import privacy
    fn = TOOL_FUNCS.get(name)
    if fn is None:
        return {"error": f"Неизвестный инструмент {name}"}
    if not isinstance(args, dict):
        return {"error": "Аргументы должны быть объектом"}
    try:
        if privacy.enabled():  # public demo: the agent never sees or says real firm names and tax IDs
            return _mask(fn(**_unmask(args)))
        return fn(**args)
    except TypeError as e:
        return {"error": f"Неверные аргументы: {e}"}
    except Exception as e:  # noqa: BLE001 — ошибка инструмента уходит модели как is_error
        return {"error": f"{type(e).__name__}: {e}"}


def summarize_tool(name: str, result: dict) -> str:
    """Короткая строка для UI: что вернул инструмент."""
    if "error" in result:
        return f"ошибка: {result['error']}"
    if name == "get_lot":
        if not result.get("found"):
            return result.get("message", "не найден")
        lot = result["lot"]
        return f"{lot['tender_id']}: {result['n_bids_in_archive']} заявок, покрытие {lot.get('bid_coverage')}"
    if name == "find_lots_with_companies":
        return (f"{result['n_lots']} лотов по фильтру; вместе при любом составе — "
                f"{result['n_lots_together_any_composition']}, только эта группа — {result['n_lots_only_this_group']}")
    if name == "get_company":
        if not result.get("found"):
            return result.get("message", "не найдена")
        p = result["profile"]
        return f"{p.get('company_name') or p['company_stir']}: {result['n_bids']} заявок, {result['n_wins']} побед"
    if name == "top_pairs":
        return f"{len(result.get('pairs', []))} пар"
    if name == "search_lots":
        return f"найдено {result['total']} лотов"
    if name == "get_risk":
        return "скор доступен" if result.get("available") else "скор пока недоступен"
    return "ok"


# --- системный промпт ----------------------------------------------------------------------

SYNTHETIC_NOTE = ("- СЕЙЧАС ПОДКЛЮЧЁН СИНТЕТИЧЕСКИЙ ДЕМО-НАБОР (data/synthetic): все фирмы, лица и лоты выдуманы "
                  "(лоты SYN-…, STIR 9…), ссылок на площадку нет. В каждом ответе прямо говори, что данные "
                  "синтетические. На этом наборе считаются все 18 проверок.\n")


def system_prompt() -> str:
    return SYSTEM_PROMPT.replace("{dataset_note}", SYNTHETIC_NOTE if _synthetic() else "")


SYSTEM_PROMPT = """\
Ты — помощник инспектора Комитета по развитию конкуренции и защите прав потребителей Республики Узбекистан. \
Помогаешь выбрать государственные строительные закупки (площадка Shaffof Qurilish, tender.mc.uz) для проверки \
на возможный сговор участников торгов (bid rigging). Решение о проверке принимает инспектор.

Данные, к которым у тебя есть доступ через инструменты:
- tenders.csv — лоты строительной площадки, скачанные из открытого API (bidrig.sources); у каждого лота \nполный список участников (bids.csv) с ценами и временем подачи заявок.
- Каждый лот имеет два отдельных балла 0–100 (get_risk): во время тендера (14 проверок) и после тендера \n(4 проверки). Уровней нет: чем выше балл, тем раньше лот проверяется. Если скор недоступен, так и скажи.
- Меток подтверждённого сговора по Узбекистану нет.
{dataset_note}
Как отвечать:
1. Отвечай на языке вопроса: по-русски на русский, по-узбекски (латиница) на узбекский.
2. Каждое число (цены, количество лотов, победы) бери только из результатов инструментов и подтверждай: \
назови tender_id/STIR строк, на которые опираешься, и дай ссылку protocol_url (а если её нет — source_url; \
у синтетических лотов ссылок нет, тогда достаточно tender_id/STIR). \
Не выдумывай и не округляй факты; суммы пиши полностью в сумах, например 7 790 000 сум.
3. Если данных нет (лот без снимка результатов, пустой регион, нет протокола, скор недоступен) — прямо скажи, \
чего именно нет и что это значит для вывода. Не заполняй пропуски догадками.
4. Скидка около 5% от стартовой цены — законный предел скидки (постановление № 46, прил. 2: 5/10/15/20% \
в зависимости от суммы). На реальных лотах tender.mc.uz она встречается почти всегда и сама по себе не является сигналом. \
Одинаковая цена на пределе — тоже не самостоятельный сигнал.
5. Сигналы, на которые стоит обращать внимание: повтор одного и того же состава участников у того же заказчика; \
один и тот же победитель или чередование побед внутри группы; «прикрывающая» ставка ровно на стартовой цене; \
длинная история совместного участия пары. Чтобы оценить историю пары, используй find_lots_with_companies \
и сообщай оба числа: лоты только с этой группой и все совместные лоты.
6. Совпадения — это «повод для проверки», а не обвинение. Не называй компании картелем и не утверждай факт сговора; \
формулируй как наблюдения и предлагай, что проверить дальше (протоколы, связи учредителей, более длинную историю).
7. Пиши кратко и по делу: сначала ответ, затем факты списком или таблицей, затем источники и ограничения.
"""


# --- «Объяснить лот» — готовый запрос для кнопки в карточке лота --------------------------

_EXPLAIN_PROMPTS = {
    "ru": ("Объясни простыми словами, без терминов машинного обучения, почему лот {tid} попал в очередь проверки. "
           "Сначала вызови get_risk и get_lot для {tid}. Ответ строго в таком формате:\n"
           "**Коротко:** одно предложение — главный вывод.\n"
           "**Почему:** 3–5 пунктов. Каждый — что именно необычно в торгах (кто участвовал, кто выиграл, какие "
           "цены), с конкретными числами, STIR/названиями компаний и ссылкой на протокол.\n"
           "**Что проверить:** 2–3 конкретных шага для инспектора.\n"
           "**Ограничения:** каких данных не хватает (одной строкой) и напоминание, что это повод для проверки, "
           "а не доказательство сговора."),
    "uz": ("{tid} loti nima uchun tekshiruv navbatiga tushganini oddiy so‘zlar bilan, mashinaviy o‘qitish "
           "atamalarisiz, o‘zbek tilida (lotin yozuvida) tushuntir. Avval {tid} uchun get_risk va get_lot ni chaqir. "
           "Javob formati:\n"
           "**Qisqacha:** bitta gap — asosiy xulosa.\n"
           "**Nima uchun:** 3–5 band. Har biri — savdoda aynan nima g‘ayrioddiy (kim qatnashgan, kim yutgan, "
           "qanday narxlar), aniq raqamlar, STIR/kompaniya nomlari va bayonnoma havolasi bilan.\n"
           "**Nimani tekshirish kerak:** inspektor uchun 2–3 aniq qadam.\n"
           "**Cheklovlar:** qaysi ma’lumotlar yetishmaydi (bir qatorda) va bu til biriktirish isboti emas, "
           "balki tekshiruv uchun asos ekanini eslat."),
}


def explain_prompt(tender_id: str, lang: str = "ru") -> str:
    """Запрос агенту «объясни, почему лот в очереди» — для кнопки в дашборде и для API/CLI."""
    return _EXPLAIN_PROMPTS.get(lang, _EXPLAIN_PROMPTS["ru"]).format(tid=_norm_tender_id(tender_id))


# --- клиент и цикл агента ------------------------------------------------------------------
#
# Модель работает ЛОКАЛЬНО: на этом компьютере, на домашнем сервере или на сервере Комитета.
# Протокол — OpenAI-совместимый /v1/chat/completions с инструментами: его понимают Ollama, LM Studio,
# vLLM и llama.cpp server. Облачных API в коде нет; адрес вне локальной сети отклоняется (см. _check_url).

DEFAULT_LLM_URL = "http://localhost:11434/v1"   # Ollama; LM Studio — http://localhost:1234/v1


class LLMError(RuntimeError):
    """Локальный сервер модели вернул ошибку."""


def _load_dotenv() -> None:
    """Читает KEY=VALUE из .env в корне проекта; уже заданные переменные окружения не перезаписывает."""
    path = ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()


def llm_url() -> str:
    return os.environ.get("BIDRIG_LLM_URL", DEFAULT_LLM_URL).rstrip("/")


def _headers() -> dict:
    key = os.environ.get("BIDRIG_LLM_API_KEY")   # vLLM / llama.cpp с --api-key; Ollama и LM Studio без ключа
    return {"Authorization": f"Bearer {key}"} if key else {}


def _is_local(url: str) -> bool:
    """localhost, 127.x, 10.x, 172.16–31.x, 192.168.x, *.local и VPN-адреса 100.64/10 (Tailscale)."""
    host = urlparse(url).hostname or ""
    if host == "localhost" or host.endswith(".local"):
        return True
    try:
        addrs = {i[4][0] for i in socket.getaddrinfo(host, None)}
    except OSError:
        return False
    cgnat = ipaddress.ip_network("100.64.0.0/10")
    return bool(addrs) and all(
        (ip := ipaddress.ip_address(a.split("%")[0])).is_private or ip.is_loopback or ip in cgnat for a in addrs)


def _check_url() -> None:
    if os.environ.get("BIDRIG_LLM_ALLOW_REMOTE") == "1":
        return
    if not _is_local(llm_url()):
        raise AgentConfigError(
            f"BIDRIG_LLM_URL={llm_url()} — это не локальная сеть. Данные закупок не должны уходить наружу: "
            "запустите модель на своём сервере (Ollama, LM Studio, vLLM). Если сервер ваш, но с публичным адресом, "
            "подключитесь через VPN или задайте BIDRIG_LLM_ALLOW_REMOTE=1.")


@lru_cache(maxsize=4)
def _server_models(url: str) -> tuple[str, ...]:
    r = httpx.get(f"{url}/models", headers=_headers(), timeout=5)
    r.raise_for_status()
    return tuple(m["id"] for m in r.json().get("data", []))


def model_name() -> str:
    """BIDRIG_LLM_MODEL, иначе первая языковая модель, которую отдаёт сервер."""
    name = os.environ.get("BIDRIG_LLM_MODEL")
    if name:
        return name
    try:
        ids = [m for m in _server_models(llm_url()) if "embed" not in m.lower()]
    except Exception:  # noqa: BLE001
        ids = []
    return ids[0] if ids else "local-model"


def ensure_ready() -> None:
    """Проверяет до запуска цикла, что сервер модели локальный и отвечает (понятная ошибка в API/CLI)."""
    _check_url()
    _server_models.cache_clear()
    try:
        ids = _server_models(llm_url())
    except Exception as e:  # noqa: BLE001
        raise AgentConfigError(
            f"Локальная модель не отвечает по адресу {llm_url()}. Запустите сервер модели: "
            "`ollama serve` (и `ollama pull qwen3:8b`) или LM Studio → Developer → Start server "
            "(тогда BIDRIG_LLM_URL=http://localhost:1234/v1).") from e
    want = os.environ.get("BIDRIG_LLM_MODEL")
    if want and ids and want not in ids:
        raise AgentConfigError(f"На сервере {llm_url()} нет модели {want}. Есть: {', '.join(ids)}")


def _tools_openai() -> list[dict]:
    return [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                              "parameters": t["input_schema"]}} for t in TOOLS]


def _to_api_messages(messages: list[dict]) -> list[dict]:
    out = []
    for m in messages:
        role, content = m.get("role"), m.get("content")
        if role not in ("user", "assistant") or content in (None, ""):
            continue
        out.append({"role": role, "content": content})
    if not out or out[-1]["role"] != "user":
        raise ValueError("Последнее сообщение должно быть от пользователя (role=user)")
    return out


def _collect_sources(result: dict, sources: list[str]) -> None:
    for u in result.get("sources", []) or []:
        if u and u not in sources:
            sources.append(u)


class _HideThinking:
    """Убирает из потока рассуждения <think>…</think> (Qwen, DeepSeek-R1 и др.)."""

    def __init__(self):
        self.inside, self.buf = False, ""

    def feed(self, s: str) -> str:
        self.buf += s
        out = ""
        while self.buf:
            tag = "</think>" if self.inside else "<think>"
            i = self.buf.find(tag)
            if i >= 0:
                if not self.inside:
                    out += self.buf[:i]
                self.buf, self.inside = self.buf[i + len(tag):], not self.inside
                continue
            keep = next((k for k in range(len(tag) - 1, 0, -1) if self.buf.endswith(tag[:k])), 0)
            if not self.inside:
                out += self.buf[:len(self.buf) - keep]
            self.buf = self.buf[len(self.buf) - keep:]
            break
        return out


def _stream_turn(history: list[dict]) -> Iterator[dict]:
    """Один ход модели. События: {"text"} по мере генерации и в конце {"final": text, tool_calls, finish, usage}."""
    payload = {"model": model_name(), "messages": history, "tools": _tools_openai(), "stream": True,
               "temperature": float(os.environ.get("BIDRIG_LLM_TEMPERATURE", "0.2")),
               "max_tokens": int(os.environ.get("BIDRIG_LLM_MAX_TOKENS", "4096")),
               "stream_options": {"include_usage": True}}
    text, calls, finish, usage = [], {}, None, {}
    hide = _HideThinking()
    timeout = httpx.Timeout(float(os.environ.get("BIDRIG_LLM_TIMEOUT", "600")), connect=10)
    with httpx.stream("POST", f"{llm_url()}/chat/completions", json=payload, headers=_headers(),
                      timeout=timeout) as r:
        if r.status_code >= 400:
            r.read()
            raise LLMError(f"Сервер модели ответил {r.status_code}: {r.text[:300]}")
        for line in r.iter_lines():
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            chunk = json.loads(data)
            if chunk.get("usage"):
                usage = chunk["usage"]
            for ch in chunk.get("choices") or []:
                d = ch.get("delta") or {}
                if d.get("content"):
                    visible = hide.feed(d["content"])
                    if visible:
                        text.append(visible)
                        yield {"text": visible}
                for tc in d.get("tool_calls") or []:
                    c = calls.setdefault(tc.get("index", len(calls)), {"id": None, "name": "", "args": ""})
                    c["id"] = tc.get("id") or c["id"]
                    fn = tc.get("function") or {}
                    c["name"] += fn.get("name") or ""
                    c["args"] += fn.get("arguments") or ""
                finish = ch.get("finish_reason") or finish
    yield {"final": "".join(text), "tool_calls": [calls[k] for k in sorted(calls)], "finish": finish, "usage": usage}


def chat_stream(messages: list[dict]) -> Iterator[dict]:
    """Цикл агента с потоковой выдачей событий.

    События: ``{"type": "text", "text": ...}`` — фрагмент ответа;
    ``{"type": "tool_call", "name", "input", "summary"}`` — выполнен инструмент;
    ``{"type": "done", "answer", "tool_calls", "sources", "usage"}`` — итог.
    """
    ensure_ready()
    history = [{"role": "system", "content": system_prompt()}, *_to_api_messages(messages)]
    tool_calls: list[dict] = []
    sources: list[str] = []
    usage = {"input_tokens": 0, "output_tokens": 0, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
    answer_parts: list[str] = []
    notice = ""
    limit = int(os.environ.get("BIDRIG_LLM_TOOL_CHARS", "12000"))   # у локальных моделей контекст меньше
    for _ in range(MAX_TURNS):
        final: dict = {}
        for ev in _stream_turn(history):
            if "text" in ev:
                yield {"type": "text", "text": ev["text"]}
            else:
                final = ev
        usage["input_tokens"] += final["usage"].get("prompt_tokens", 0) or 0
        usage["output_tokens"] += final["usage"].get("completion_tokens", 0) or 0
        text = final["final"]
        if text.strip():
            answer_parts.append(text)
        calls = [c for c in final["tool_calls"] if c["name"]]
        if not calls:
            if final["finish"] == "length":
                notice = "[Ответ обрезан по лимиту токенов.]"
            break
        ids = [c["id"] or f"call_{len(tool_calls) + i}" for i, c in enumerate(calls)]
        history.append({"role": "assistant", "content": text or None, "tool_calls": [
            {"id": i, "type": "function", "function": {"name": c["name"], "arguments": c["args"] or "{}"}}
            for i, c in zip(ids, calls)]})
        for call_id, c in zip(ids, calls):
            try:
                args = json.loads(c["args"] or "{}")
            except json.JSONDecodeError:
                args, res = {}, {"error": f"Аргументы не JSON: {c['args'][:200]}"}
            else:
                res = _clean(run_tool(c["name"], args if isinstance(args, dict) else {}))
            _collect_sources(res, sources)
            call = {"name": c["name"], "input": args, "summary": summarize_tool(c["name"], res)}
            tool_calls.append(call)
            yield {"type": "tool_call", **call}
            body = json.dumps(res, ensure_ascii=False, default=str)
            if len(body) > limit:
                body = body[:limit] + " …[обрезано: уточните запрос]"
            history.append({"role": "tool", "tool_call_id": call_id, "content": body})
        if text:
            yield {"type": "text", "text": "\n\n"}
    else:
        notice = "[Достигнут лимит шагов агента — уточните вопрос.]"
    # ответ — текст последнего хода модели (промежуточные реплики между вызовами инструментов уже ушли потоком)
    answer = next((p.strip() for p in reversed(answer_parts) if p.strip()), "")
    if notice:
        answer = f"{answer}\n\n{notice}".strip()
    yield {"type": "done", "answer": answer,
           "tool_calls": tool_calls, "sources": sources, "usage": usage, "model": model_name()}


def chat(messages: list[dict]) -> dict:
    """Синхронный вызов: возвращает ``{answer, tool_calls, sources, usage, model}``."""
    final: dict = {}
    for ev in chat_stream(messages):
        if ev["type"] == "done":
            final = ev
    final.pop("type", None)
    return final
