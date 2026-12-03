"""Общий слой доступа к артефактам пайплайна для API и дашборда.

Источник выбирается переменной ``BIDRIG_SOURCE``:
  synthetic (по умолчанию) — синтетический демо-набор ``data/synthetic`` (все данные выдуманы),
        артефакты ``artifacts_synthetic``;
  committee — выгрузка Комитета в формате data/synthetic (``python -m bidrig.pipeline --source committee
        --data ПАПКА``): артефакты ``artifacts_committee``, нормализованные таблицы ``artifacts_committee/tables``;
  real  — скачанные открытые данные Shaffof Qurilish: ``artifacts_real`` и ``data/Uzbek_BRIAS_Data/data/external``;
  synth — старый генератор для тестов: ``ML/artifacts`` и ``data``.
Пути можно переопределить явно:
  BIDRIG_ARTIFACTS — папка артефактов;
  BIDRIG_DATA      — папка исходных CSV (ставки, компании, история).
Относительные пути ищутся сначала от текущей папки, затем от корня репозитория.
"""

from __future__ import annotations

import json
import math
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from bidrig import criteria, privacy

ROOT = Path(__file__).resolve().parents[2]


def _resolve(env: str, default: str) -> Path:
    p = Path(os.environ.get(env, default)).expanduser()
    if p.is_absolute() or p.exists():
        return p
    return ROOT / p


REAL_ROOT = "data/Uzbek_BRIAS_Data"
INSUFFICIENT = "insufficient_data"
URL_RE = r"\s*https?://\S+"


def source() -> str:
    """synthetic (демо-набор, по умолчанию), real (скачанные открытые данные) или synth (старый генератор)."""
    v = os.environ.get("BIDRIG_SOURCE", "synthetic").strip().lower()
    return v if v in ("real", "synth", "committee") else "synthetic"


def artifacts_dir() -> Path:
    return _resolve("BIDRIG_ARTIFACTS", {"real": "ML/artifacts_real", "synth": "ML/artifacts",
                                         "committee": "ML/artifacts_committee"}.get(source(), "ML/artifacts_synthetic"))


def data_dir() -> Path:
    if source() == "committee" and "BIDRIG_DATA" not in os.environ:
        return artifacts_dir() / "tables"   # таблицы выгрузки после bidrig.normalize (тот же формат, что data/synthetic)
    return _resolve("BIDRIG_DATA", {"real": f"{REAL_ROOT}/data/external/shaffof", "synth": "data"}.get(
        source(), "data/synthetic"))


def evidence_dir() -> Path:
    return _resolve("BIDRIG_EVIDENCE", f"{REAL_ROOT}/evidence")


def _read_csv(path: Path) -> pd.DataFrame | None:
    if not path.exists():
        return None
    return pd.read_csv(path, dtype={c: str for c in ID_COLS})


ID_COLS = ["tender_id", "bidder_id", "company_id", "winner_id", "group_id", "cartel_id", "lot_number",
           "customer_stir", "winner_stir", "company_stir", "company_a_stir", "company_b_stir", "lot_type",
           "coalition_group_id"]


def _read_json(path: Path) -> Any:
    if not path.exists():
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _normalize_groups(raw: Any) -> list[dict]:
    if raw is None:
        return []
    if isinstance(raw, dict):  # допускаем {group_id: {...}} или {"groups": [...]}
        raw = raw.get("groups", raw)
        if isinstance(raw, dict):
            raw = [{"group_id": k, **v} for k, v in raw.items()]
    groups = []
    for g in raw:
        g = dict(g)
        g["group_id"] = str(g.get("group_id", ""))
        g["members"] = [str(m) for m in g.get("members", [])]
        g.setdefault("score", None)
        g.setdefault("n_shared_tenders", None)
        ev = g.get("evidence") or []
        g["evidence"] = [ev] if isinstance(ev, str) else list(ev)
        groups.append(g)
    groups.sort(key=lambda g: -(g["score"] or 0))  # sort стабилен: при равном балле порядок ядра
    return groups


def _normalize_explanations(raw: Any) -> dict[str, list[dict]]:
    if not raw:
        return {}
    if isinstance(raw, list):  # допускаем [{tender_id, items|explanation}]
        raw = {str(r.get("tender_id")): r.get("items") or r.get("explanation") or [] for r in raw}
    return {str(k): list(v or []) for k, v in raw.items()}


class LotChecks(Mapping):
    """Проверки по лотам из компактного checks.json: в памяти — только статус, баллы и причина каждой
    проверки (кортежи), полный вид (как прежде: id, phase, status, points, max, title_*, law, source, reason,
    why) собирается при обращении к лоту. 72 000 лотов: ~0,2 ГБ памяти вместо ~1,3 ГБ."""

    def __init__(self, meta: list, lots: dict):
        self._meta = meta
        self._lots = {k: tuple(map(tuple, v)) for k, v in lots.items()}

    def __getitem__(self, tid):
        from bidrig.uzbrias import expand_checks
        return expand_checks(self._meta, self._lots[tid])

    def __iter__(self):
        return iter(self._lots)

    def __len__(self):
        return len(self._lots)

    def __contains__(self, tid):
        return tid in self._lots


def load_checks(path: Path) -> Mapping:
    """checks.json в любом формате: компактный (compact-1) или прежний {лот: [проверки]}."""
    raw = _read_json(path)
    if isinstance(raw, dict) and raw.get("format") == "compact-1":
        return LotChecks(raw["meta"], raw["lots"])
    return raw or {}


@dataclass
class Store:
    path: Path
    tenders: pd.DataFrame = field(default_factory=pd.DataFrame)
    companies: pd.DataFrame = field(default_factory=pd.DataFrame)
    bids: pd.DataFrame | None = None
    groups: list[dict] = field(default_factory=list)
    explanations: dict[str, list[dict]] = field(default_factory=dict)
    checks: Mapping[str, list[dict]] = field(default_factory=dict)
    metrics: dict = field(default_factory=dict)
    coverage: dict = field(default_factory=dict)
    ml: dict = field(default_factory=dict)   # tender_id -> ML signal (bidrig.ml_signal), ml_signals.json
    source: str = "synth"
    ok: bool = False

    @property
    def is_real(self) -> bool:
        """Артефакты нового формата (два балла): реальные данные или синтетический демо-набор."""
        return self.source in ("real", "synthetic", "committee")

    @property
    def scored(self) -> pd.DataFrame:
        """Тендеры с рассчитанным баллом (без insufficient_data)."""
        if "risk_score" not in self.tenders:
            return self.tenders
        return self.tenders[self.tenders["risk_score"].notna()]

    # --- выборки -------------------------------------------------------------
    def tender(self, tender_id: str) -> dict | None:
        row = self.tenders[self.tenders["tender_id"] == str(tender_id)]
        return None if row.empty else row.iloc[0].to_dict()

    def tender_bids(self, tender_id: str) -> pd.DataFrame:
        if self.bids is None:
            return pd.DataFrame()
        return self.bids[self.bids["tender_id"] == str(tender_id)].sort_values("bid_amount")

    def company(self, company_id: str) -> dict | None:
        row = self.companies[self.companies["company_id"] == str(company_id)]
        return None if row.empty else row.iloc[0].to_dict()

    def company_history(self, company_id: str) -> pd.DataFrame:
        if self.bids is None:
            return pd.DataFrame()
        b = self.bids[self.bids["bidder_id"] == str(company_id)]
        cols = [c for c in ["tender_id", "lot_number", "announce_date", "published_date", "award_date", "title",
                            "region", "category", "procuring_entity", "customer_name", "customer_stir",
                            "estimated_price", "starting_price_uzs", "winning_price_uzs", "n_bidders", "winner_id",
                            "winner_stir", "risk_score", "risk_level", "checks_during", "checks_after"]
                if c in self.tenders.columns]
        cols = [c for c in cols if c == "tender_id" or c not in b.columns]
        h = b.merge(self.tenders[cols], on="tender_id", how="left")
        for day in ("award_date", "published_date", "announce_date", "submitted_at"):
            if day in h.columns:
                h = h.sort_values(day, na_position="first", kind="stable")
                break
        return h

    def group(self, group_id: str) -> dict | None:
        return next((g for g in self.groups if g["group_id"] == str(group_id)), None)

    def company_groups(self, company_id: str, positive_only: bool = True) -> list[dict]:
        """Все группы (пары/тройки), куда входит компания, по убыванию балла."""
        return [g for g in self.groups if str(company_id) in g["members"]
                and (not positive_only or (g.get("score") or 0) > 0)]

    def shared_tenders(self, group: dict) -> list[dict]:
        """Совместные лоты группы с названием, заказчиком, победителем и ссылками на протокол/карточку."""
        items = group.get("shared_tenders")
        if not items:  # синтетика: восстанавливаем по ставкам
            gt = self.group_tenders(group["members"], min_members=len(group["members"]))
            items = [{"tender_id": tid} for tid in gt.get("tender_id", [])]
        cols = [c for c in ["tender_id", "title", "customer_name", "procuring_entity", "region", "announce_date",
                            "starting_price_uzs", "estimated_price", "winning_bid", "winner_id", "n_bidders",
                            "risk_score", "risk_level", "protocol_url", "source_url"] if c in self.tenders.columns]
        if getattr(self, "_meta", None) is None:  # one lookup table for all groups (thousands of pairs)
            self._meta = {str(r["tender_id"]): r for r in self.tenders[cols].to_dict("records")}
        out = []
        for it in items:
            row = dict(it)
            tid = str(row.get("tender_id"))
            if tid in self._meta:
                for k, v in self._meta[tid].items():
                    row.setdefault(k, v)
            if row.get("winner_id"):
                row["winner_name"] = self.company_name(row["winner_id"]) if isinstance(row["winner_id"], str) else None
            out.append(row)
        return clean(out)

    def company_name(self, company_id: str) -> str:
        if not hasattr(self, "_names"):
            self._names = (dict(zip(self.companies["company_id"], self.companies["name"]))
                           if "name" in self.companies.columns else {})
        name = self._names.get(str(company_id))
        return name if isinstance(name, str) and name else str(company_id)

    def co_bidding(self, members: list[str]) -> pd.DataFrame:
        """Пары участников и число совместных тендеров (только среди members)."""
        if self.bids is None or not members:
            return pd.DataFrame(columns=["a", "b", "n"])
        b = self.bids[self.bids["bidder_id"].isin(members)][["tender_id", "bidder_id"]].drop_duplicates()
        m = b.merge(b, on="tender_id")
        m = m[m["bidder_id_x"] < m["bidder_id_y"]]
        e = m.groupby(["bidder_id_x", "bidder_id_y"]).size().reset_index(name="n")
        return e.rename(columns={"bidder_id_x": "a", "bidder_id_y": "b"})

    def group_wins(self, members: list[str]) -> pd.DataFrame:
        if self.bids is None or not members:
            return pd.DataFrame()
        w = self.bids[(self.bids["bidder_id"].isin(members)) & (self.bids["is_winner"] == 1)]
        cols = [c for c in ["tender_id", "announce_date", "region", "category", "procuring_entity",
                            "risk_score"] if c in self.tenders.columns]
        w = w.merge(self.tenders[cols], on="tender_id", how="left")
        return w.sort_values("announce_date") if "announce_date" in w.columns else w

    def group_tenders(self, members: list[str], min_members: int = 2) -> pd.DataFrame:
        if self.bids is None or not members:
            return pd.DataFrame()
        b = self.bids[self.bids["bidder_id"].isin(members)]
        cnt = b.groupby("tender_id")["bidder_id"].nunique()
        ids = cnt[cnt >= min_members].index
        t = self.tenders[self.tenders["tender_id"].isin(ids)].copy()
        t["group_bidders"] = t["tender_id"].map(cnt)
        return t.sort_values("risk_score", ascending=False)


def _mtime_key(path: Path) -> tuple:
    files = ["tender_scores.csv", "company_scores.csv", "cartel_groups.json",
             "explanations.json", "metrics.json", "bids_enriched.csv", "ml_signals.json", criteria.FILE]
    return tuple((path / f).stat().st_mtime if (path / f).exists() else 0 for f in files)


_CACHE: dict[tuple, Store] = {}


def _flag(series: pd.Series) -> pd.Series:
    """True/False/1/0 → 0/1."""
    m = series.astype(str).str.strip().str.lower().map({"true": 1, "1": 1, "1.0": 1, "false": 0, "0": 0, "0.0": 0})
    return m.fillna(0).astype(int)


def _real_bids(art: Path, dat: Path) -> pd.DataFrame | None:
    """Ставки реальных данных: bids_enriched.csv из артефактов или processed/bids.csv с алиасами."""
    bids = _read_csv(art / "bids_enriched.csv")
    if bids is None:
        bids = _read_csv(dat / "bids.csv")
        if bids is None:
            return None
    aliases = {"company_stir": "bidder_id", "bid_price_uzs": "bid_amount", "company_name": "bidder_name"}
    for raw, alias in aliases.items():
        if alias not in bids.columns and raw in bids.columns:
            bids[alias] = bids[raw]
    for col in ("is_winner", "is_reserve", "is_disqualified"):
        if col in bids.columns:
            bids[col] = _flag(bids[col])
    for col in ("bid_amount", "starting_price_uzs", "floor_price_uzs", "bid_to_floor"):
        if col in bids.columns:
            bids[col] = pd.to_numeric(bids[col], errors="coerce")
    return bids


def _coverage(store: Store, dat: Path) -> dict:
    """Охват загруженных данных: сколько лотов, заявок и какие проверки удалось посчитать."""
    t = store.tenders
    bids = store.bids if store.bids is not None else pd.DataFrame()
    uz = (store.metrics or {}).get("uzbekistan", {})
    pub = pd.to_datetime(t.get("published_date"), errors="coerce") if "published_date" in t else pd.Series(dtype="datetime64[ns]")
    x = pub.dropna()
    levels = t["risk_level"].value_counts().to_dict() if "risk_level" in t else {}
    return clean({
        "source": uz.get("source") or "Shaffof Qurilish (tender.mc.uz) + реестры xarid.uzex.uz, data/external",
        "dataset": uz.get("dataset", "real"),
        "n_catalog": len(t),
        "n_scored": int(sum(v for k, v in levels.items() if k != INSUFFICIENT)),
        "n_insufficient_data": int(levels.get(INSUFFICIENT, 0)),
        "risk_levels": levels,
        "n_complete_bids": int((t.get("bid_coverage", pd.Series(dtype=str)) == "complete").sum()),
        "n_bids": len(bids),
        "n_companies": len(store.companies),
        "n_groups": len(store.groups),
        "n_groups_positive": sum((g.get("score") or 0) > 0 for g in store.groups),
        "published_range_catalog": [f"{x.min():%Y-%m-%d}", f"{x.max():%Y-%m-%d}"] if len(x) else None,
        "checks": uz.get("checks", {}),
        "labels_available": False,
        "note": uz.get("note") or "Меток сговора по Узбекистану нет: балл задаёт очередь проверки, а не вероятность.",
    })


def coverage_md_table(path: Path) -> list[dict]:
    """Первая таблица из evidence/coverage.md как [{metric, value}]."""
    if not path.exists():
        return []
    rows, started = [], False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if not started:
                started = True
                continue
            if len(cells) >= 2 and not set(cells[0]) <= set("-: "):
                rows.append({"metric": cells[0], "value": cells[1]})
        elif started:
            break
    return rows


def _anonymize(store: Store) -> None:
    """Public demo (UZBRIAS_PUBLIC_DEMO=1): firm tax IDs and names -> stable pseudonyms everywhere."""
    key = privacy._key()
    firms: set[str] = set()
    names: dict[str, str] = {}
    if "company_id" in store.companies.columns:
        firms |= set(store.companies["company_id"].astype(str))
        if "name" in store.companies.columns:
            names.update(dict(zip(store.companies["name"].astype(str), store.companies["company_id"].astype(str))))
    if store.bids is not None and "bidder_id" in store.bids.columns:
        firms |= set(store.bids["bidder_id"].astype(str))
    alias = {f: privacy.pseudonym(f, key) for f in firms}

    def walk(x):
        if isinstance(x, str):
            return alias.get(x) or privacy.mask_text(x, key, names)
        if isinstance(x, list):
            return [walk(v) for v in x]
        if isinstance(x, dict):
            return {k: walk(v) for k, v in x.items()}
        return x

    id_cols = ("company_id", "bidder_id", "company_stir", "winner_id", "winner_stir")
    name_cols = ("name", "bidder_name", "company_name", "winner_name")
    for frame in (store.tenders, store.companies, store.bids):
        if frame is None:
            continue
        for c in id_cols:
            if c in frame.columns:
                frame[c] = frame[c].map(lambda v: alias.get(str(v), v) if pd.notna(v) else v)
        for c in name_cols:
            if c in frame.columns:
                ids = frame["company_id"] if "company_id" in frame.columns else frame.get("bidder_id")
                frame[c] = ids if ids is not None else None
        if "top_reasons" in frame.columns:
            frame["top_reasons"] = frame["top_reasons"].map(lambda t: privacy.mask_text(t, key, names))
    store.groups = walk(store.groups)
    store.explanations = walk(store.explanations)
    if hasattr(store, "_names"):
        del store._names


def load_store(path: Path | str | None = None, data_path: Path | str | None = None) -> Store:
    """Загружает (с кэшированием по времени изменения файлов) все артефакты."""
    art = Path(path) if path else artifacts_dir()
    dat = Path(data_path) if data_path else data_dir()
    key = (str(art), str(dat), _mtime_key(art))
    if key in _CACHE:
        return _CACHE[key]

    store = Store(path=art)
    # Checks, points and thresholds the artifacts were scored with (criteria.json; none = the defaults), so the
    # methodology page, the lot cards and the chat show the same scale as the scores.
    try:
        criteria.apply_from(art)
    except criteria.CriteriaError:
        criteria.reset()
    ts = _read_csv(art / "tender_scores.csv")
    if ts is None:
        return store
    ts["tender_id"] = ts["tender_id"].astype(str)
    store.source = "real" if "bid_coverage" in ts.columns else "synth"
    store.metrics = _read_json(art / "metrics.json") or {}
    if store.metrics.get("uzbekistan", {}).get("dataset") in ("synthetic", "committee"):
        store.source = store.metrics["uzbekistan"]["dataset"]
    real = store.is_real

    # Дополняем атрибутами тендера из tenders.csv, если их нет в скорах.
    raw_t = _read_csv(dat / "tenders.csv")
    if raw_t is not None:
        raw_t["tender_id"] = raw_t["tender_id"].astype(str)
        extra = [c for c in raw_t.columns if c not in ts.columns]
        if extra:
            ts = ts.merge(raw_t[["tender_id", *extra]], on="tender_id", how="left")
    if "risk_level" not in ts.columns:
        # Synthetic artifacts still carry a 0..1 score; real ones always ship risk_level (v1.1, 0..100).
        ts["risk_level"] = pd.cut(ts["risk_score"], [-1, 0.4, 0.7, 2], labels=["low", "medium", "high"]).astype(str)
    ts["risk_level"] = ts["risk_level"].fillna(INSUFFICIENT)
    if "top_reasons" not in ts.columns:
        ts["top_reasons"] = ""
    ts["top_reasons"] = ts["top_reasons"].fillna("")
    for col in ("announce_date", "published_date", "award_date"):
        if col in ts.columns:
            ts[col] = pd.to_datetime(ts[col], errors="coerce")
    store.tenders = ts.sort_values(["risk_score", "tender_id"], ascending=[False, True],
                                   na_position="last").reset_index(drop=True)

    cs = _read_csv(art / "company_scores.csv")
    raw_c = _read_csv(dat / "companies.csv")
    if raw_c is not None and "company_id" not in raw_c.columns and "company_stir" in raw_c.columns:
        raw_c = raw_c.rename(columns={"company_stir": "company_id", "company_name": "name"})
    if cs is None and raw_c is not None:
        cs = raw_c.copy()
    if cs is not None:
        cs["company_id"] = cs["company_id"].astype(str)
        if raw_c is not None:
            raw_c["company_id"] = raw_c["company_id"].astype(str)
            extra = [c for c in raw_c.columns if c not in cs.columns]
            if extra:
                cs = cs.merge(raw_c[["company_id", *extra]], on="company_id", how="left")
        if "group_id" in cs.columns:
            cs["group_id"] = cs["group_id"].fillna("").astype(str).replace({"nan": ""})
            cs["group_id"] = cs["group_id"].str.replace(r"\.0$", "", regex=True)
        if "risk_score" in cs.columns:
            cs = cs.sort_values("risk_score", ascending=False, na_position="last")
        store.companies = cs.reset_index(drop=True)
    else:
        store.companies = pd.DataFrame(columns=["company_id", "name", "risk_score"])

    bids = _real_bids(art, dat) if real else _read_csv(dat / "bids.csv")
    if bids is not None:
        bids["tender_id"] = bids["tender_id"].astype(str)
        bids["bidder_id"] = bids["bidder_id"].astype(str)
        if "is_winner" in bids.columns:
            bids["is_winner"] = _flag(bids["is_winner"])
        store.bids = bids

    store.groups = _normalize_groups(_read_json(art / "cartel_groups.json"))
    store.explanations = _normalize_explanations(_read_json(art / "explanations.json"))
    store.checks = load_checks(art / "checks.json")
    store.ml = _read_json(art / "ml_signals.json") or {}
    store.metrics = _read_json(art / "metrics.json") or {}
    if real:
        store.coverage = _coverage(store, dat)
    if privacy.enabled():
        _anonymize(store)
    store.ok = True
    _CACHE.clear()
    _CACHE[key] = store
    return store


# --- утилиты -------------------------------------------------------------------

def clean(obj: Any) -> Any:
    """Приводит numpy/pandas-значения к JSON-совместимым (NaN/inf → None)."""
    if isinstance(obj, dict):
        return {str(k): clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [clean(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return [clean(v) for v in obj.tolist()]
    if isinstance(obj, (pd.Timestamp,)):
        return None if pd.isna(obj) else obj.isoformat()
    if isinstance(obj, np.generic):
        obj = obj.item()
    if isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
        return None
    if obj is pd.NaT or obj is pd.NA:
        return None
    return obj


def records(df: pd.DataFrame) -> list[dict]:
    return clean(df.to_dict(orient="records"))


def strip_urls(text: Any) -> str:
    """Убирает ссылки из текста причины (ссылка отдаётся отдельным полем)."""
    import re
    return re.sub(URL_RE, "", str(text or "")).strip()


def first_url(text: Any) -> str | None:
    import re
    m = re.search(r"https?://\S+", str(text or ""))
    return m.group(0) if m else None


def amount_col(df: pd.DataFrame) -> str | None:
    for c in ("estimated_price", "winning_bid"):
        if c in df.columns:
            return c
    return None


def fmt_uzs(x: float, bln: str = "млрд", mln: str = "млн", cur: str = "сум") -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "—"
    if abs(x) >= 1e9:
        return f"{x / 1e9:,.1f} {bln} {cur}".replace(",", " ")
    if abs(x) >= 1e6:
        return f"{x / 1e6:,.1f} {mln} {cur}".replace(",", " ")
    return f"{x:,.0f} {cur}".replace(",", " ")


# --- метрики ---------------------------------------------------------------------

MODEL_ALIASES = {
    "ml": "model_ml", "gb": "model_ml", "hgb": "model_ml", "gbm": "model_ml", "gradient_boosting": "model_ml",
    "hist_gradient_boosting": "model_ml", "histgradientboosting": "model_ml", "boosting": "model_ml",
    "rules": "model_rules", "rule_based": "model_rules", "rule": "model_rules", "screens": "model_rules",
    "screening": "model_rules", "rules_screening": "model_rules",
    "isolation_forest": "model_iforest", "iforest": "model_iforest", "isolationforest": "model_iforest",
    "if": "model_iforest", "random": "model_random", "baseline_random": "model_random",
}


def metrics_table(metrics: dict) -> pd.DataFrame:
    """Ищет в metrics.json словари {подход: {метрика: число}} и строит таблицу подход × метрика.

    Поддерживает разные раскладки: плоский {ml: {...}, rules: {...}},
    вложенный {"models": {...}} / {"test": {...}} / список [{"model": ..., ...}].
    """
    def numeric_dict(d: Any) -> dict:
        return {k: float(v) for k, v in d.items()
                if isinstance(v, (int, float)) and not isinstance(v, bool)} if isinstance(d, dict) else {}

    def find(node: Any, depth: int = 0) -> dict[str, dict]:
        if depth > 3:
            return {}
        if isinstance(node, list) and node and all(isinstance(x, dict) for x in node):
            key = next((k for k in ("model", "name", "approach", "method") if k in node[0]), None)
            if key:
                return {str(x[key]): numeric_dict(x) for x in node if numeric_dict(x)}
        if isinstance(node, dict):
            children = {k: numeric_dict(v) for k, v in node.items() if isinstance(v, dict)}
            children = {k: v for k, v in children.items() if len(v) >= 2}
            if len(children) >= 2:
                return children
            for k in ("models", "comparison", "benchmark", "test", "results", "holdout"):
                if k in node:
                    r = find(node[k], depth + 1)
                    if r:
                        return r
            for v in node.values():
                r = find(v, depth + 1)
                if r:
                    return r
        return {}

    found = find(metrics)
    if not found:
        return pd.DataFrame()
    df = pd.DataFrame(found).T
    df.index.name = "model"
    return df


def model_label_key(name: str) -> str | None:
    n = name.lower().replace("-", "_").replace(" ", "_")
    if n in MODEL_ALIASES:
        return MODEL_ALIASES[n]
    if "isol" in n or "forest" in n:
        return "model_iforest"
    if "rule" in n or "screen" in n:
        return "model_rules"
    if "random" in n:
        return "model_random"
    if "ml" in n or "boost" in n or "gb" in n:
        return "model_ml"
    return None
