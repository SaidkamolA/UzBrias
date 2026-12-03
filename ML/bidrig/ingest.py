"""Приём новых данных в базу UzBrias: проверка, добавление без дублей, пересчёт баллов.

    python -m bidrig.ingest новые_данные.zip            # архив с CSV (любой набор из 18 таблиц)
    python -m bidrig.ingest папка_с_csv --dry-run        # только проверить, ничего не менять
    python -m bidrig.ingest bids.csv --no-rescore        # добавить, пересчитать позже

Файл называется по таблице: tenders.csv, bids.csv, companies.csv … (схема — data/synthetic/README.md).
Правила:
  * колонки — как в базе; недостающие необязательные колонки остаются пустыми, лишние отбрасываются
    (в отчёте видно какие); ключевые колонки обязательны и не могут быть пустыми;
  * строки с тем же ключом заменяются новыми (обновление), остальные добавляются;
  * для наборов «на лот» (заявки, комиссия, файлы заявок, требования) и «на договор» (доп. соглашения,
    субподряды) новая выгрузка по лоту / договору заменяет прежнюю целиком — так исправленная книга заявок
    не смешивается со старой;
  * числа и даты проверяются; при ошибках база не меняется, отчёт показывает первые строки с ошибками;
  * перед записью прежние файлы копируются в <база>/.backup/<время>/ (откат — скопировать их обратно);
  * пересчёт пишет артефакты во временную папку и подменяет их целиком: API никогда не видит
    наполовину записанные файлы и подхватывает новые данные сам, без перезапуска.
"""
from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import os
import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from .synthetic import DATA, TABLES

ALL_TABLES = [*TABLES, "answer_key"]

# ключ строки: строка с тем же ключом заменяется
KEYS = {
    "companies": ["company_stir"], "customers": ["customer_stir"], "tenders": ["tender_id"],
    "company_persons": ["company_stir", "person_hash", "role", "date_from"],
    "bids": ["tender_id", "company_stir"], "commission_members": ["tender_id", "member_hash"],
    "bid_documents": ["tender_id", "company_stir", "file_name"], "requirements": ["tender_id"],
    "market_prices": ["category", "region", "unit", "date"], "okved_map": ["category", "allowed_okved_prefix"],
    "financials": ["company_stir", "year"], "tax_risk": ["company_stir", "listed_from"],
    "contracts": ["contract_id"], "amendments": ["contract_id", "amendment_no"],
    "subcontracts": ["contract_id", "subcontractor_stir", "date"], "contacts": ["request_id"],
    "inspector_decisions": ["case_id", "tender_id", "company_stir"],
    "answer_key": ["scenario_id", "entity_type", "entity_id"],
}
# наборы, которые приходят целиком на лот / договор: новая выгрузка заменяет прежнюю
REPLACE_BY = {"bids": "tender_id", "commission_members": "tender_id", "bid_documents": "tender_id",
              "requirements": "tender_id", "amendments": "contract_id", "subcontracts": "contract_id"}
# обязательные (кроме ключа) колонки, без которых таблица бесполезна для проверок
REQUIRED = {"tenders": ["starting_price_uzs"], "bids": ["bid_price_uzs"], "contracts": ["tender_id", "price_uzs"]}
NUMERIC = ["starting_price_uzs", "winning_price_uzs", "bid_price_uzs", "price_uzs", "paid_uzs", "new_price_uzs",
           "sum_uzs", "charter_capital_uzs", "revenue_uzs", "fixed_assets_uzs", "extra_financing_uzs",
           "price_uzs_per_unit", "share_pct", "portal_bidders", "volume", "employees", "n_calls", "n_messages", "year"]
DATES = ["published_date", "bid_deadline", "award_date", "registration_date", "liquidated_date", "date_from", "date_to",
         "signed_date", "deadline", "actual_end_date", "date", "new_deadline", "listed_from", "listed_to",
         "decision_date", "period_from", "period_to", "created_at", "submitted_at"]
BOOLS = ["is_winner", "is_reserve", "is_disqualified", "is_tailored"]
MAX_ERRORS_SHOWN = 10


@dataclass
class Report:
    ok: bool = True
    tables: dict = field(default_factory=dict)      # имя -> {incoming, added, updated, replaced_rows, total, …}
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    backup: str | None = None
    rescored: bool = False
    seconds: float = 0.0

    def as_dict(self):
        return {k: getattr(self, k) for k in ("ok", "tables", "errors", "warnings", "backup", "rescored", "seconds")}


# ------------------------------------------------------------------ чтение источника


def _read_zip(z: zipfile.ZipFile, add):
    for info in z.infolist():
        if info.filename.lower().endswith(".csv") and not info.is_dir():
            with z.open(info) as f:
                add(info.filename, f)


def read_source(src: str | Path | bytes, name: str | None = None) -> dict:
    """Папка с CSV, .zip с CSV (в любых подпапках) или один .csv. Имя таблицы — по имени файла."""
    frames: dict = {}

    def add(fname: str, raw):
        stem = Path(fname).stem.lower()
        if stem not in ALL_TABLES:
            frames.setdefault("__unknown__", []).append(Path(fname).name)
            return
        frames[stem] = pd.read_csv(raw, dtype=str, keep_default_na=False, encoding="utf-8-sig")

    if isinstance(src, bytes):
        if src[:2] == b"PK":
            with zipfile.ZipFile(io.BytesIO(src)) as z:
                _read_zip(z, add)
        else:
            add(name or "upload.csv", io.BytesIO(src))
        return frames
    p = Path(src)
    if p.is_dir():
        for f in sorted(p.rglob("*.csv")):
            add(f.name, f)
    elif zipfile.is_zipfile(p):
        with zipfile.ZipFile(p) as z:
            _read_zip(z, add)
    else:
        add(name or p.name, p)
    return frames


# ------------------------------------------------------------------ проверка


def _bad_rows(df: pd.DataFrame, mask: pd.Series, table: str, what: str) -> list[str]:
    rows = df.index[mask][:MAX_ERRORS_SHOWN]
    more = int(mask.sum()) - len(rows)
    out = [f"{table}.csv, строка {i + 2}: {what}" for i in rows]
    if more > 0:
        out.append(f"{table}.csv: ещё {more} строк с той же ошибкой ({what})")
    return out


def validate(table: str, df: pd.DataFrame, schema: list[str]) -> tuple[pd.DataFrame, list[str], list[str], dict]:
    """Приводит таблицу к схеме базы. Возвращает (таблица, ошибки, предупреждения, сведения)."""
    errors: list[str] = []
    warnings: list[str] = []
    df = df.rename(columns=lambda c: str(c).strip())
    key = KEYS[table]
    need = [c for c in key + REQUIRED.get(table, []) if c in schema]
    missing = [c for c in need if c not in df.columns]
    if missing:
        return df, [f"{table}.csv: нет обязательных колонок {', '.join(missing)}"], [], {}
    dropped = [c for c in df.columns if c not in schema]
    filled = [c for c in schema if c not in df.columns]
    if dropped:
        warnings.append(f"{table}.csv: колонки не из схемы отброшены: {', '.join(dropped)}")
    df = df.reindex(columns=schema)
    for c in schema:
        df[c] = df[c].astype(object).fillna("false" if c == "is_synthetic" and c in filled else "").astype(str).str.strip()

    for c in need:
        bad = df[c].eq("")
        if bad.any():
            errors += _bad_rows(df, bad, table, f"пустое обязательное поле {c}")
    for c in (c for c in NUMERIC if c in df.columns):
        v = df[c].str.replace(" ", "", regex=False).str.replace(" ", "", regex=False).str.replace(",", ".",
                                                                                                    regex=False)
        num = pd.to_numeric(v, errors="coerce")
        bad = df[c].ne("") & num.isna()
        if bad.any():
            errors += _bad_rows(df, bad, table, f"{c} не число")
        neg = num.lt(0)
        if neg.any():
            errors += _bad_rows(df, neg, table, f"{c} отрицательное")
        df[c] = v
    for c in (c for c in DATES if c in df.columns):
        parsed = pd.to_datetime(df[c], errors="coerce", format="ISO8601", utc=True)
        bad = df[c].ne("") & parsed.isna()
        if bad.any():
            errors += _bad_rows(df, bad, table, f"{c} не дата ISO (нужно ГГГГ-ММ-ДД)")
    for c in (c for c in BOOLS if c in df.columns):
        low = df[c].str.lower()
        bad = ~low.isin(["", "true", "false", "1", "0", "yes", "no"])
        if bad.any():
            errors += _bad_rows(df, bad, table, f"{c} должно быть true/false")
        df[c] = low.map(lambda x: "true" if x in ("true", "1", "yes") else "false" if x else "")
    df = df.drop_duplicates()
    dup = df.duplicated(key, keep=False)
    if dup.any():
        errors += _bad_rows(df, dup, table, f"повтор ключа {'+'.join(key)} с разными данными")
    return df, errors, warnings, {"dropped_cols": dropped, "filled_cols": [c for c in filled if c != "is_synthetic"]}


# ------------------------------------------------------------------ слияние


def _key_index(df: pd.DataFrame, key: list[str]) -> pd.Index:
    return pd.MultiIndex.from_frame(df[key]) if len(key) > 1 else pd.Index(df[key[0]])


def merge_table(table: str, old: pd.DataFrame, new: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    key = KEYS[table]
    new_idx = _key_index(new, key)
    in_old = new_idx.isin(_key_index(old, key))
    replaced = 0
    if table in REPLACE_BY:
        g = REPLACE_BY[table]
        drop = old[g].isin(set(new[g]))
        replaced = int(drop.sum())
    else:
        drop = pd.Series(_key_index(old, key).isin(new_idx), index=old.index)
    merged = pd.concat([old[~drop], new], ignore_index=True)
    updated = int(in_old.sum())
    return merged, {"incoming": len(new), "updated": updated, "added": len(new) - updated,
                    "replaced_rows": replaced, "total": len(merged)}


def _links(base: dict) -> list[str]:
    """Ссылки между таблицами (заявки на несуществующие лоты и т. п.) — предупреждения, не ошибки."""
    out = []
    if "tenders" not in base:
        return out
    tids = set(base["tenders"].tender_id)
    for t in ("bids", "commission_members", "bid_documents", "requirements", "contracts"):
        if t in base:
            n = int((~base[t].tender_id.isin(tids)).sum())
            if n:
                out.append(f"{t}: {n} строк ссылаются на лоты, которых нет в tenders.csv (в расчёт не попадут)")
    if "companies" in base and "bids" in base:
        n = int((~base["bids"].company_stir.isin(set(base["companies"].company_stir))).sum())
        if n:
            out.append(f"bids: {n} заявок от фирм, которых нет в companies.csv "
                       "(проверки по карточке фирмы для них не считаются)")
    return out


# ------------------------------------------------------------------ основной вход


def ingest(src, data: str | Path = DATA, *, name: str | None = None, dry_run: bool = False,
           rescore: bool = True, artifacts: str | Path | None = None, progress=None) -> Report:
    """Проверяет и добавляет данные в базу `data`, затем (по умолчанию) пересчитывает артефакты."""
    t0 = dt.datetime.now()
    say = progress or (lambda *_: None)
    data = Path(data)
    rep = Report()

    def done():
        rep.seconds = round((dt.datetime.now() - t0).total_seconds(), 1)
        return rep

    say("read")
    try:
        incoming = read_source(src, name)
    except (zipfile.BadZipFile, pd.errors.ParserError, UnicodeDecodeError, ValueError) as e:
        rep.ok = False
        rep.errors.append(f"файл не читается как CSV/ZIP в UTF-8: {e}")
        return done()
    unknown = incoming.pop("__unknown__", [])
    if unknown:
        rep.warnings.append(f"файлы не из 18 таблиц пропущены: {', '.join(unknown[:20])}")
    if not incoming:
        rep.ok = False
        rep.errors.append("нет ни одной таблицы: файлы должны называться tenders.csv, bids.csv, companies.csv …")
        return done()

    say("validate")
    base = {n: pd.read_csv(data / f"{n}.csv", dtype=str, keep_default_na=False) for n in ALL_TABLES
            if (data / f"{n}.csv").exists()}
    merged = dict(base)
    for table, df in incoming.items():
        schema = list(base[table].columns) if table in base else list(df.columns)
        df, errs, warns, info = validate(table, df, schema)
        rep.errors += errs
        rep.warnings += warns
        if errs:
            continue
        if table in base:
            merged[table], m = merge_table(table, base[table], df)
        else:
            merged[table], m = df, {"incoming": len(df), "added": len(df), "updated": 0, "replaced_rows": 0,
                                    "total": len(df)}
        rep.tables[table] = {**m, **info}
    if rep.errors:
        rep.ok = False
        return done()
    rep.warnings += _links(merged)
    if dry_run:
        return done()

    say("write")
    backup = data / ".backup" / t0.strftime("%Y%m%d-%H%M%S")
    backup.mkdir(parents=True, exist_ok=True)
    for table in rep.tables:
        if (data / f"{table}.csv").exists():
            shutil.copy2(data / f"{table}.csv", backup / f"{table}.csv")
    for table in rep.tables:   # во временный файл и подмена: файл базы не бывает недописанным
        tmp = data / f".{table}.csv.tmp"
        merged[table].to_csv(tmp, index=False, lineterminator="\n")
        os.replace(tmp, data / f"{table}.csv")
    rep.backup = str(backup)

    if rescore:
        say("rescore")
        rescore_all(data, artifacts)
        rep.rescored = True
    return done()


def rescore_all(data: str | Path = DATA, artifacts: str | Path | None = None) -> Path:
    """Полный пересчёт (все включённые проверки + ML) во временную папку и подмена папки артефактов целиком."""
    from .pipeline import run_synthetic_pipeline

    art = Path(artifacts or os.environ.get("BIDRIG_ARTIFACTS") or "ML/artifacts_synthetic").resolve()
    art.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=f".{art.name}.new-", dir=art.parent))
    data = Path(data).resolve()
    # настройки критериев (bidrig.criteria) лежат рядом с артефактами: переносим их, иначе пересчёт
    # после загрузки молча вернул бы шкалу по умолчанию
    from . import criteria
    if criteria.path(art).exists():
        shutil.copy2(criteria.path(art), criteria.path(tmp))
    cwd = os.getcwd()
    try:
        os.chdir(Path(__file__).resolve().parents[2])   # корень репозитория: там обучающие данные ML
        run_synthetic_pipeline(data=data, out=tmp)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    finally:
        os.chdir(cwd)
    old = art.with_name(f".{art.name}.old")
    shutil.rmtree(old, ignore_errors=True)
    if art.exists():
        os.replace(art, old)
    os.replace(tmp, art)
    shutil.rmtree(old, ignore_errors=True)
    return art


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", help="папка с CSV, .zip или один .csv")
    ap.add_argument("--data", default=str(DATA), help="база (папка 18 CSV), по умолчанию data/synthetic")
    ap.add_argument("--artifacts", help="папка артефактов (по умолчанию BIDRIG_ARTIFACTS или ML/artifacts_synthetic)")
    ap.add_argument("--dry-run", action="store_true", help="только проверить")
    ap.add_argument("--no-rescore", action="store_true", help="не пересчитывать баллы")
    a = ap.parse_args()
    rep = ingest(a.src, a.data, dry_run=a.dry_run, rescore=not a.no_rescore, artifacts=a.artifacts,
                 progress=lambda s: print(f"… {s}", flush=True))
    print(json.dumps(rep.as_dict(), ensure_ascii=False, indent=2))
    raise SystemExit(0 if rep.ok else 1)


if __name__ == "__main__":
    main()
