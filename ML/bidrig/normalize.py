"""Read a Committee export (or any data in the 17-table contract of data/synthetic) and bring it to one clean form.

The demo set and the real database share one contract: the tables and columns of data/synthetic (README there).
Real exports differ in small ways that must not stop the pipeline or silently change a score:

    tables     only tenders and bids are required; a missing table or column is created empty, and the checks
               that need it are reported as "not computed" (never as zero risk)
    files      <table>.csv / .tsv / .txt / .xlsx / .xls / .parquet; CSV in UTF-8 (with or without BOM) or
               Windows-1251, separator , ; tab or | (detected)
    columns    names are matched case-insensitively; other names via a mapping JSON:
               {"tenders": {"lot_id": "tender_id"}, "_files": {"tenders": "lots.xlsx"}}
    values     IDs "123456789.0" / "1.23E+08" -> "123456789"; sums "1 234 567,50" -> "1234567.5";
               dates ISO, dd.mm.yyyy, dd/mm/yyyy or Excel serials -> ISO; booleans true/1/yes/да/ha -> true;
               procurement methods in Russian, Uzbek or English -> tender | selection | auction | eshop
    personal   PINFL, phones, e-mails, IPs, devices and certificates -> SHA-256[:16] when they come raw
               (values that already look like the 16-character hashes are kept), so raw personal data never
               reaches the artifacts the API serves
    rows       duplicates and rows without an ID are dropped and counted; the winner is taken from the bids
               when the tender row lacks it (and the other way round)

    python -m bidrig.normalize DIR [--mapping map.json]      # preflight: what was found, fixed, dropped, computable
"""
from __future__ import annotations

import hashlib
import io
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

# type of every column of the contract: id, text, num, bool, date, time, hash (personal -> hashed), method
SCHEMA = {
    "tenders": {"tender_id": "id", "title": "text", "customer_stir": "id", "region": "text", "category": "text",
                "method": "method", "published_date": "date", "bid_deadline": "date", "award_date": "date",
                "starting_price_uzs": "num", "winner_stir": "id", "winning_price_uzs": "num", "portal_bidders": "num",
                "unit": "text", "volume": "num"},
    "bids": {"tender_id": "id", "company_stir": "id", "bid_price_uzs": "num", "submitted_at": "time",
             "ip_hash": "hash", "device_hash": "hash", "ecp_cert_hash": "hash", "is_winner": "bool",
             "is_reserve": "bool", "is_disqualified": "bool"},
    "companies": {"company_stir": "id", "company_name": "text", "registration_date": "date",
                  "charter_capital_uzs": "num", "okved": "text", "region": "text", "address": "text",
                  "phone_hash": "phone", "email_hash": "email", "status": "text", "liquidated_date": "date"},
    "company_persons": {"company_stir": "id", "person_hash": "person", "role": "role", "share_pct": "num",
                        "date_from": "date", "date_to": "date"},
    "customers": {"customer_stir": "id", "customer_name": "text", "region": "text"},
    "commission_members": {"tender_id": "id", "member_hash": "person", "role": "text"},
    "bid_documents": {"tender_id": "id", "company_stir": "id", "file_name": "text", "file_author": "text",
                      "software": "text", "created_at": "time", "text_simhash": "text"},
    "requirements": {"tender_id": "id", "requirements_text": "text", "is_tailored": "bool?", "tailoring_reason": "text"},
    "market_prices": {"category": "text", "region": "text", "unit": "text", "price_uzs_per_unit": "num", "date": "date"},
    "okved_map": {"category": "text", "allowed_okved_prefix": "text"},
    "financials": {"company_stir": "id", "year": "num", "revenue_uzs": "num", "employees": "num",
                   "fixed_assets_uzs": "num", "extra_financing_uzs": "num"},
    "tax_risk": {"company_stir": "id", "listed_from": "date", "listed_to": "date"},
    "contracts": {"contract_id": "id", "tender_id": "id", "winner_stir": "id", "signed_date": "date",
                  "price_uzs": "num", "deadline": "date", "actual_end_date": "date", "status": "text", "paid_uzs": "num"},
    "amendments": {"contract_id": "id", "amendment_no": "num", "date": "date", "new_price_uzs": "num",
                   "new_deadline": "date", "reason": "text"},
    "subcontracts": {"contract_id": "id", "subcontractor_stir": "id", "sum_uzs": "num", "date": "date"},
    "contacts": {"request_id": "id", "case_id": "id", "legal_basis": "text", "stir_a": "id", "stir_b": "id",
                 "period_from": "date", "period_to": "date", "n_calls": "num", "n_messages": "num", "source": "text"},
    "inspector_decisions": {"case_id": "id", "tender_id": "id", "company_stir": "id", "decision": "decision",
                            "decision_date": "date", "basis": "text"},
}
REQUIRED = {"tenders": ["tender_id"], "bids": ["tender_id", "company_stir"]}
KEYS = {"tenders": ["tender_id"], "bids": ["tender_id", "company_stir"], "companies": ["company_stir"],
        "customers": ["customer_stir"], "contracts": ["contract_id"], "requirements": ["tender_id"],
        "financials": ["company_stir", "year"]}
# which checks lose their input when a table is missing (for the preflight report)
FEEDS = {"companies": "D1 D2 C2", "company_persons": "C1 D8", "commission_members": "C1", "bid_documents": "C6",
         "requirements": "A4", "market_prices": "B4", "okved_map": "D2", "financials": "D7", "tax_risk": "D4",
         "contracts": "D7 B3 B5 C4", "amendments": "B3 B5", "subcontracts": "C4", "contacts": "C8",
         "inspector_decisions": "D8", "customers": "—"}
SUFFIXES = (".csv", ".tsv", ".txt", ".xlsx", ".xls", ".parquet")
HEX16 = re.compile(r"^[0-9a-f]{16}$")


# ------------------------------------------------------------------------------------------ files

def find_file(folder: Path, table: str, files: dict | None = None) -> Path | None:
    if files and files.get(table):
        p = Path(files[table])
        p = p if p.is_absolute() else folder / p
        return p if p.exists() else None
    for suf in SUFFIXES:
        for p in (folder / f"{table}{suf}", folder / f"{table.upper()}{suf}"):
            if p.exists():
                return p
    return None


def _decode(raw: bytes) -> str:
    for enc in ("utf-8-sig", "cp1251"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


def read_any(path: Path, sheet=0) -> pd.DataFrame:
    suf = path.suffix.lower()
    if suf in (".xlsx", ".xls"):
        df = pd.read_excel(path, sheet_name=sheet, dtype=str).fillna("")
    elif suf == ".parquet":
        df = pd.read_parquet(path).astype("string").fillna("").astype(str)
    else:
        text = _decode(path.read_bytes())
        header = text.split("\n", 1)[0]   # the header has no quoted commas: count the candidates there
        sep = max(",;\t|", key=header.count) if any(ch in header for ch in ",;\t|") else ","
        df = pd.read_csv(io.StringIO(text), sep=sep, dtype=str, keep_default_na=False)
    df.columns = [str(c).replace("﻿", "").strip().lower() for c in df.columns]
    for c in df.columns.unique():
        if isinstance(df[c], pd.Series):
            df[c] = df[c].fillna("").astype(str).str.strip()
    return df


# ------------------------------------------------------------------------------------------ values

def norm_id(s: pd.Series) -> pd.Series:
    s = s.astype(str).str.strip().str.replace(" ", "", regex=False)
    num = s.str.fullmatch(r"\d[\d ]*")
    s = s.where(~num, s.str.replace(" ", "", regex=False))
    dot0 = s.str.fullmatch(r"\d+\.0+")
    s = s.where(~dot0, s.str.split(".").str[0])
    sci = s.str.fullmatch(r"\d(?:\.\d+)?[eE]\+?\d+")
    if sci.any():
        s = s.where(~sci, s[sci].map(lambda v: str(int(float(v)))))
    return s.replace({"nan": "", "None": "", "NaN": "", "null": "", "NULL": ""})


def norm_num(s: pd.Series) -> pd.Series:
    def one(v: str) -> str:
        v = str(v).strip().replace(" ", "").replace(" ", "").replace(" ", "").replace("'", "")
        v = re.sub(r"(?i)(so['‘’`]?m|сум|uzs)$", "", v)
        if not v or v.lower() in ("nan", "none", "null", "-", "—"):
            return ""
        if "," in v and "." in v:
            v = v.replace(",", "")
        elif v.count(",") == 1 and re.fullmatch(r"-?\d+,\d{1,2}", v):
            v = v.replace(",", ".")
        else:
            v = v.replace(",", "")
        try:
            x = float(v)
        except ValueError:
            return "?"
        if not np.isfinite(x):
            return "?"
        return str(int(x)) if x == int(x) and abs(x) < 1e18 else repr(x)
    s = s.astype(str)
    plain = s.str.fullmatch(r"-?[1-9]\d{0,17}|0")   # already clean integers: no per-value work
    out = s.copy()
    if (~plain).any():
        out[~plain] = s[~plain].map(one)
    return out


TRUE = {"true", "1", "1.0", "yes", "y", "t", "x", "+", "да", "истина", "ha", "ҳа", "xa", "bor"}
FALSE = {"false", "0", "0.0", "no", "n", "f", "-", "нет", "ложь", "yo'q", "yo‘q", "yoq", "йўқ", "yo`q"}


def norm_bool(s: pd.Series, blank="false") -> pd.Series:
    low = s.astype(str).str.strip().str.lower()
    return low.map(lambda v: "true" if v in TRUE else "false" if v in FALSE else (blank if v in ("", "nan", "none") else "?"))


ISO_RE = r"^(\d{4}-\d{2}-\d{2})(?:[T ](\d{1,2}:\d{2}(?::\d{2})?)(?:\.\d+)?\s*(Z|[+-]\d{2}:?\d{2})?)?$"
BLANKS = ["", "nan", "nat", "none", "null"]


def _dates(s: pd.Series, keep_time: bool) -> pd.Series:
    """ISO kept as is (validated), else day-first (dd.mm.yyyy, dd/mm/yyyy, with or without time), else Excel
    serials. Output ISO; "" for blanks, "?" for values that could not be read."""
    raw = s.astype(str).str.strip()
    out = pd.Series("?", index=s.index, dtype=object)
    blank = raw.str.lower().isin(BLANKS)
    out[blank] = ""
    m = raw.str.extract(ISO_RE)
    iso = m[0].notna() & pd.to_datetime(m[0], format="%Y-%m-%d", errors="coerce").notna()
    if iso.any():
        if keep_time:
            t = m[1].fillna("")
            t = t.where(~t.str.fullmatch(r"\d{1,2}:\d{2}"), t + ":00").str.zfill(8).where(t.ne(""), "")
            tz = m[2].fillna("").replace("Z", "+00:00")
            tz = tz.where(~tz.str.fullmatch(r"[+-]\d{4}"), tz.str[:3] + ":" + tz.str[3:])
            out[iso] = (m[0] + ("T" + t).where(t.ne(""), "") + tz.where(t.ne(""), ""))[iso]
        else:
            out[iso] = m[0][iso]
    rest = ~blank & ~iso
    serial = rest & raw.str.fullmatch(r"\d{5}(\.\d+)?")
    if serial.any():
        x = pd.to_numeric(raw[serial])
        ok = (x > 20000) & (x < 80000)
        d = pd.Timestamp("1899-12-30") + pd.to_timedelta(x[ok], unit="D")
        out[ok[ok].index] = d.dt.strftime("%Y-%m-%dT%H:%M:%S" if keep_time else "%Y-%m-%d")
    other = rest & ~serial
    if other.any():
        txt = raw[other]
        p = pd.to_datetime(txt.str.replace(r"[/\-]", ".", regex=True), format="mixed", dayfirst=True, errors="coerce")
        timed = txt.str.contains(r"\d{1,2}:\d{2}")
        ok = p.notna()
        fmt_t = p[ok & timed].dt.strftime("%Y-%m-%dT%H:%M:%S") if keep_time else p[ok & timed].dt.strftime("%Y-%m-%d")
        out[fmt_t.index] = fmt_t
        fmt_d = p[ok & ~timed].dt.strftime("%Y-%m-%d")
        out[fmt_d.index] = fmt_d
    return out


def norm_date(s: pd.Series) -> pd.Series:
    return _dates(s, keep_time=False)


def norm_time(s: pd.Series) -> pd.Series:
    """Keep the time when the source has one; a date without time stays a date (C7 then reports not computed)."""
    return _dates(s, keep_time=True)


def _hash(kind: str):
    def one(v: str) -> str:
        v = str(v).strip()
        if not v or v.lower() in ("nan", "none", "null"):
            return ""
        if HEX16.fullmatch(v.lower()):
            return v.lower()
        if kind == "phone":
            d = re.sub(r"\D", "", v)
            v = d[-9:] if len(d) >= 9 else d
        elif kind == "email":
            v = v.lower()
        elif kind == "person":
            d = re.sub(r"\D", "", v)
            v = d if len(d) == 14 else " ".join(v.upper().replace("‘", "'").replace("’", "'").split())
        if not v:
            return ""
        return hashlib.sha256(v.encode("utf-8")).hexdigest()[:16]

    def run(s):
        s = s.astype(str).str.strip()
        done = s.str.fullmatch(r"[0-9a-f]{16}") | s.eq("")   # already hashed (or empty): no per-value work
        out = s.copy()
        if (~done).any():
            out[~done] = s[~done].map(one)
        return out
    return run


METHODS = [("auction", ("аукцион", "auksion", "auction", "auktsion")),
           ("eshop", ("магазин", "do'kon", "do‘kon", "dokon", "do`kon", "shop", "market", "дўкон")),
           ("selection", ("отбор", "tanlash", "select", "наилучш", "eng yaxshi")),
           ("construction", ("строит", "qurilish", "construction", "shaffof")),
           ("tender", ("тендер", "tender", "конкурс", "tanlov", "contest"))]


def norm_method(s: pd.Series) -> pd.Series:
    def one(v: str) -> str:
        low = str(v).strip().lower()
        for name, words in METHODS:
            if low == name or any(w in low for w in words):
                return name
        return low
    return s.map(one)


ROLES = [("founder", ("founder", "учредител", "muassis", "ta'sischi", "ta’sischi", "ta‘sischi", "участник", "owner")),
         ("director", ("director", "директор", "rahbar", "direktor", "руководител", "head"))]


def norm_role(s: pd.Series) -> pd.Series:
    def one(v: str) -> str:
        low = str(v).strip().lower()
        for name, words in ROLES:
            if any(w in low for w in words):
                return name
        return low
    return s.map(one)


def norm_decision(s: pd.Series) -> pd.Series:
    def one(v: str) -> str:
        low = str(v).strip().lower()
        if any(w in low for w in ("confirm", "подтверж", "tasdiq")):
            return "confirmed"
        if any(w in low for w in ("reject", "отклон", "rad")):
            return "rejected"
        return low
    return s.map(one)


NORMALIZERS = {"id": norm_id, "num": norm_num, "bool": norm_bool, "bool?": lambda s: norm_bool(s, blank=""),
               "date": norm_date, "time": norm_time, "hash": _hash("raw"), "phone": _hash("phone"),
               "email": _hash("email"), "person": _hash("person"), "method": norm_method, "role": norm_role,
               "decision": norm_decision, "text": lambda s: s.astype(str).str.strip()}


# ------------------------------------------------------------------------------------------ tables

def _empty(table: str) -> pd.DataFrame:
    return pd.DataFrame({c: pd.Series(dtype=str) for c in SCHEMA[table]})


def load(folder, mapping: dict | None = None) -> tuple[dict[str, pd.DataFrame], dict]:
    """All 17 tables in the contract's columns (strings, normalized) and a report of what was done."""
    folder = Path(folder)
    mapping = {k: v for k, v in (mapping or {}).items()}
    files = mapping.pop("_files", None)
    sheets = mapping.pop("_sheets", {}) or {}
    tables, report = {}, {"folder": str(folder), "tables": {}, "warnings": []}
    for name, cols in SCHEMA.items():
        path = find_file(folder, name, files)
        rep = report["tables"][name] = {"file": path.name if path else None}
        if path is None:
            if name in REQUIRED:
                raise FileNotFoundError(f"{folder}: нет таблицы {name} (.csv/.xlsx) — без неё лоты не посчитать")
            tables[name] = _empty(name)
            continue
        df = read_any(path, sheets.get(name, 0))
        ren = {str(k).strip().lower(): v for k, v in (mapping.get(name) or {}).items()}
        df = df.rename(columns=ren)
        df = df.loc[:, ~df.columns.duplicated()]
        rep["rows_in"] = len(df)
        rep["missing_columns"] = [c for c in cols if c not in df.columns]
        rep["extra_columns"] = [c for c in df.columns if c not in cols and c != "is_synthetic"][:20]
        for c in REQUIRED.get(name, []):
            if c not in df.columns:
                raise ValueError(f"{name}: нет колонки {c} (переименуйте её в mapping JSON)")
        bad = {}
        for c, kind in cols.items():
            if c not in df.columns:
                df[c] = ""
                continue
            before = df[c].astype(str).str.strip()
            df[c] = NORMALIZERS[kind](df[c])
            if kind in ("num", "bool", "bool?", "date", "time"):
                n = int((df[c] == "?").sum())
                if n:
                    bad[c] = {"n": n, "examples": before[df[c] == "?"].drop_duplicates().head(3).tolist()}
                    df.loc[df[c] == "?", c] = ""
        rep["unparsed"] = bad
        keep = [*cols, *[c for c in df.columns if c not in cols]]
        df = df[keep]
        key = KEYS.get(name)
        if key:
            empty_key = df[key].eq("").any(axis=1)
            dup = df.duplicated(key, keep="first") & ~empty_key
            rep["dropped_no_id"], rep["dropped_duplicates"] = int(empty_key.sum()), int(dup.sum())
            df = df[~empty_key & ~dup]
        rep["rows"] = len(df)
        tables[name] = df.reset_index(drop=True)
    _reconcile(tables, report)
    return tables, report


def _reconcile(t: dict, report: dict) -> None:
    """Cross-table fixes: winner from the bids (or the other way round), bidder counts, one contract per lot."""
    T, B, w = t["tenders"], t["bids"], report["warnings"]
    if T.empty or B.empty:
        raise ValueError("tenders и bids не должны быть пустыми")
    win = B[B.is_winner == "true"]
    multi = win.groupby("tender_id").size()
    if (multi > 1).any():
        w.append(f"{int((multi > 1).sum())} лотов с несколькими победителями в bids: берётся первая заявка")
    first = win.drop_duplicates("tender_id").set_index("tender_id")
    fill = T.winner_stir.eq("") & T.tender_id.isin(first.index)
    T.loc[fill, "winner_stir"] = T.loc[fill, "tender_id"].map(first.company_stir)
    fillp = T.winning_price_uzs.eq("") & T.tender_id.isin(first.index)
    T.loc[fillp, "winning_price_uzs"] = T.loc[fillp, "tender_id"].map(first.bid_price_uzs)
    if fill.any():
        w.append(f"{int(fill.sum())} лотам победитель взят из bids.is_winner")
    # bids without any winner flag: mark the bid of tenders.winner_stir
    no_flag = ~B.tender_id.isin(win.tender_id)
    winners = dict(zip(T.tender_id, T.winner_stir))
    mark = no_flag & (B.company_stir == B.tender_id.map(winners))
    if mark.any():
        B.loc[mark, "is_winner"] = "true"
        w.append(f"{int(mark.sum())} заявкам поставлен is_winner по tenders.winner_stir")
    counts = B.groupby("tender_id").size()
    fillc = T.portal_bidders.eq("")
    T.loc[fillc, "portal_bidders"] = T.loc[fillc, "tender_id"].map(counts).fillna(0).astype(int).astype(str)
    no_bids = ~T.tender_id.isin(B.tender_id)
    if no_bids.any():
        w.append(f"{int(no_bids.sum())} лотов без заявок (проверки по заявкам: «нет данных»)")
    orphan = ~B.tender_id.isin(T.tender_id)
    if orphan.any():
        w.append(f"{int(orphan.sum())} заявок на лоты, которых нет в tenders: отброшены")
        t["bids"] = B[~orphan].reset_index(drop=True)
    no_winner = T.winner_stir.eq("")
    if no_winner.any():
        w.append(f"{int(no_winner.sum())} лотов без победителя (несостоявшиеся / в процессе): D-проверки «нет данных»")
    C = t["contracts"]
    if len(C):
        dup = C.tender_id.ne("") & C.duplicated("tender_id", keep="first")
        if dup.any():
            w.append(f"{int(dup.sum())} лишних договоров на один лот: берётся первый")
            t["contracts"] = C[~dup].reset_index(drop=True)
    F = t["financials"]
    winners = set(T.winner_stir[T.winner_stir.ne("")])
    if len(F) and winners:
        share = len(winners - set(F.company_stir)) / len(winners)
        if share > .2:
            w.append(f"{share:.0%} победителей без строк в financials: по правилу их выручка = 0 и D7 сработает "
                     "— проверьте, полная ли таблица financials")
    C = t["contracts"]
    if len(C) and C.paid_uzs.eq("").any():
        w.append(f"{int(C.paid_uzs.eq('').sum())} договоров без paid_uzs: в нагрузку D7 не входят")
    co = set(t["companies"].company_stir)
    if co:
        miss = set(T.winner_stir[T.winner_stir.ne("")]) - co
        if miss:
            w.append(f"{len(miss)} победителей нет в companies (D1, D2 по ним «нет данных»)")
    stir = pd.concat([t["bids"].company_stir, T.winner_stir[T.winner_stir.ne("")]])
    odd = stir[~stir.str.fullmatch(r"\d{9}|\d{14}")].unique()
    if len(odd):
        w.append(f"{len(odd)} ИНН не из 9 (или 14) цифр, например {', '.join(map(str, odd[:3]))}")
    unknown = sorted(set(T.method) - {"tender", "selection", "auction", "eshop", "construction", ""})
    if unknown:
        w.append(f"Неизвестные способы закупки (A3 «нет данных»): {', '.join(unknown[:5])} — добавьте в normalize.METHODS")


def preflight(folder, mapping=None) -> dict:
    """Load, normalize and score without writing anything: what the real export gives each check."""
    from . import rules, synthetic
    t, report = load(folder, mapping)
    tenders, bids = synthetic.frames(t)
    lots = synthetic.to_lots(t, tenders, bids)
    risky, decisions = synthetic.registers(t)
    res = rules.score_lots(lots, risky=risky, decisions=decisions)
    n = len(res)
    checks = {}
    for cid in rules.CHECKS:
        phase = rules.CHECKS[cid].phase
        comp = sum(cid in r[phase]["computed"] for r in res)
        fired = sum(any(f["id"] == cid for f in r[phase]["fired"]) for r in res)
        checks[cid] = {"computed": comp, "fired": fired, "computed_share": round(comp / n, 3) if n else 0}
    report["lots"], report["bids"], report["checks"] = n, len(bids), checks
    return report


def main():
    import argparse
    p = argparse.ArgumentParser(description="Preflight of a real export: tables, fixes, computable checks")
    p.add_argument("folder")
    p.add_argument("--mapping", type=Path)
    p.add_argument("--json", type=Path, help="записать полный отчёт в JSON")
    a = p.parse_args()
    mapping = json.loads(a.mapping.read_text(encoding="utf-8")) if a.mapping else None
    r = preflight(a.folder, mapping)
    print(f"Папка: {r['folder']}")
    for name, x in r["tables"].items():
        if not x["file"]:
            print(f"  {name:20} НЕТ   -> не посчитать: {FEEDS.get(name, '')}")
            continue
        extra = []
        if x["missing_columns"]:
            extra.append("нет колонок: " + ", ".join(x["missing_columns"]))
        if x.get("dropped_duplicates") or x.get("dropped_no_id"):
            extra.append(f"убрано: {x.get('dropped_duplicates', 0)} дублей, {x.get('dropped_no_id', 0)} без ID")
        for c, u in x["unparsed"].items():
            extra.append(f"{c}: {u['n']} не разобрано ({'; '.join(map(str, u['examples']))})")
        print(f"  {name:20} {x['rows']:>8} строк  {x['file']}" + ("".join(f"\n{'':26}{e}" for e in extra)))
    for w in r["warnings"]:
        print("  ! " + w)
    print(f"\nЛотов {r['lots']}, заявок {r['bids']}. Проверки (посчитано / сработало):")
    for cid, c in r["checks"].items():
        print(f"  {cid:3} {c['computed']:>8} ({100 * c['computed_share']:5.1f}%)  {c['fired']:>7}")
    if a.json:
        a.json.write_text(json.dumps(r, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
