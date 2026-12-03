#!/usr/bin/env python3
"""UzBrias: объединение двух синтетических наборов в один (A — текущий, B — добавляемый).

    python ML/scripts/merge_synthetic.py --a data/synthetic --b DIR_B --out data/synthetic

Наборы сгенерированы независимо, поэтому номера и хеши в них пересекаются случайно: один и тот же
STIR, телефон или IP у двух разных фирм проверки приняли бы за связь (C2, A1, D8 …). Поэтому набор B
переназначается так, чтобы с A не совпадало ничего, а связи внутри B сохранились:

- лоты SYN-n и договоры SYN-C-n сдвигаются на максимальный номер в A (имена файлов заявок тоже);
- дела CASE-n и запросы REQ-YYYY-n сдвигаются на максимум в A;
- STIR фирм и заказчиков, совпавшие с A, заменяются новыми (та же первая цифра, детерминированно);
- хеши ПИНФЛ, телефонов, e-mail, членов комиссии, IP, устройств и ЭЦП перехешируются с солью;
- авторы файлов DESKTOP-XXXXXXX заменяются новыми, совпавшие адреса получают другой номер дома;
- сценарии answer_key получают суффикс «x5» (BG остаётся BG).

Общие справочники (market_prices, okved_map) берутся из A; если в B есть строки, которых нет в A, они
добавляются. Результат детерминирован: два запуска дают одинаковые файлы.
"""
import argparse
import hashlib
import re
from pathlib import Path

import pandas as pd

TABLES = ["companies", "company_persons", "customers", "tenders", "bids", "commission_members", "bid_documents",
          "requirements", "market_prices", "okved_map", "financials", "tax_risk", "contracts", "amendments",
          "subcontracts", "contacts", "inspector_decisions", "answer_key"]
SHARED = ["market_prices", "okved_map"]
HASH_COLS = {"companies": ["phone_hash", "email_hash"], "company_persons": ["person_hash"],
             "commission_members": ["member_hash"], "bids": ["ip_hash", "device_hash", "ecp_cert_hash"]}
# все столбцы со STIR фирм или заказчиков
STIR_COLS = {"companies": ["company_stir"], "company_persons": ["company_stir"], "customers": ["customer_stir"],
             "tenders": ["customer_stir", "winner_stir"], "bids": ["company_stir"], "bid_documents": ["company_stir"],
             "financials": ["company_stir"], "tax_risk": ["company_stir"], "contracts": ["winner_stir"],
             "subcontracts": ["subcontractor_stir"], "contacts": ["stir_a", "stir_b"],
             "inspector_decisions": ["company_stir"]}
ALNUM = "ABCDEFGHJKLMNPQRSTUVWXYZ0123456789"
SALT = "uzbrias-merge-x5"


def load(d):
    return {n: pd.read_csv(Path(d) / f"{n}.csv", dtype=str, keep_default_na=False) for n in TABLES}


def digest(*parts):
    return hashlib.sha256(":".join((SALT, *parts)).encode("utf-8")).hexdigest()


def max_num(series, pat):
    nums = series.str.extract(pat, expand=False).dropna()
    return int(nums.astype(int).max()) if len(nums) else 0


def shift(pat, width, off):
    rx = re.compile(pat)
    return lambda v: rx.sub(lambda m: m.group(1) + str(int(m.group(2)) + off).zfill(width), v) if v else v


def merge(a, b):
    out = {n: b[n].copy() for n in TABLES}

    # 1. номера лотов, договоров, дел, запросов
    t_off = max_num(a["tenders"]["tender_id"], r"^SYN-(\d+)$")
    c_off = max_num(a["contracts"]["contract_id"], r"^SYN-C-(\d+)$")
    case_off = max(max_num(a["contacts"]["case_id"], r"^CASE-(\d+)$"),
                   max_num(a["inspector_decisions"]["case_id"], r"^CASE-(\d+)$"))
    req_off = max_num(a["contacts"]["request_id"], r"^REQ-\d{4}-(\d+)$")
    tid = shift(r"(SYN-)(\d{6})(?!\d)", 6, t_off)
    cid = shift(r"(SYN-C-)(\d{6})(?!\d)", 6, c_off)
    case = shift(r"(CASE-)(\d{4})(?!\d)", 4, case_off)
    req = shift(r"(REQ-\d{4}-)(\d{4})(?!\d)", 4, req_off)
    for df in out.values():
        if "tender_id" in df:
            df["tender_id"] = df["tender_id"].map(tid)
        if "contract_id" in df:
            df["contract_id"] = df["contract_id"].map(cid)
        if "case_id" in df:
            df["case_id"] = df["case_id"].map(case)
        if "request_id" in df:
            df["request_id"] = df["request_id"].map(req)
    out["bid_documents"]["file_name"] = out["bid_documents"]["file_name"].map(tid)

    # 2. STIR: совпавшие с A — новые
    used = set()
    for n, cols in STIR_COLS.items():
        for c in cols:
            used |= set(a[n][c]) | set(b[n][c])
    used.discard("")
    stir_map = {}
    a_stirs = set(a["companies"]["company_stir"]) | set(a["customers"]["customer_stir"])
    for s in sorted(set(b["companies"]["company_stir"]) | set(b["customers"]["customer_stir"])):
        if s not in a_stirs:
            continue
        k = 0
        while True:
            cand = s[0] + str(int(digest("stir", s, str(k)), 16) % 10**8).zfill(8)
            if cand not in used:
                break
            k += 1
        used.add(cand)
        stir_map[s] = cand
    for n, cols in STIR_COLS.items():
        for c in cols:
            out[n][c] = out[n][c].map(lambda v: stir_map.get(v, v))

    # 3. хеши — одна соль на все столбцы: равенства внутри B сохраняются, в том числе между таблицами
    #    (ПИНФЛ директора в company_persons = член комиссии в commission_members — признак C1)
    for n, cols in HASH_COLS.items():
        for c in cols:
            out[n][c] = out[n][c].map(lambda v: digest("hash", v)[:16] if v else v)

    # 4. авторы файлов
    auth_map, taken = {}, set(a["bid_documents"]["file_author"])
    for v in sorted(set(b["bid_documents"]["file_author"])):
        if not v.startswith("DESKTOP-"):
            continue
        k = 0
        while True:
            h = int(digest("author", v, str(k)), 16)
            cand = "DESKTOP-" + "".join(ALNUM[(h >> (6 * i)) % len(ALNUM)] for i in range(7))
            if cand not in taken:
                break
            k += 1
        taken.add(cand)
        auth_map[v] = cand
    out["bid_documents"]["file_author"] = out["bid_documents"]["file_author"].map(lambda v: auth_map.get(v, v))

    # 5. адреса, совпавшие с A, — другой номер дома
    a_addr = set(a["companies"]["address"])
    addrs = a_addr | set(b["companies"]["address"])

    def readdr(v):
        if v not in a_addr:
            return v
        m = re.match(r"^(.*?)(\d+)$", v)
        base, num = (m.group(1), int(m.group(2))) if m else (v + " ", 0)
        while True:
            num += 1
            cand = f"{base}{num}"
            if cand not in addrs:
                addrs.add(cand)
                return cand

    out["companies"]["address"] = out["companies"]["address"].map(readdr)

    # 6. answer_key: сценарии и сущности
    ak = out["answer_key"]
    ak["scenario_id"] = ak["scenario_id"].map(lambda v: v if v == "BG" else v + "x5")
    ak["entity_id"] = [
        tid(e) if et == "tender" else cid(e) if et == "contract" else stir_map.get(e, e)
        for et, e in zip(ak["entity_type"], ak["entity_id"])]
    ak["note"] = ak["note"].map(tid).map(cid)

    # 7. склейка
    res = {}
    for n in TABLES:
        res[n] = pd.concat([a[n], out[n]], ignore_index=True)
        if n in SHARED:
            res[n] = res[n].drop_duplicates(ignore_index=True)
    stats = dict(tender_offset=t_off, contract_offset=c_off, case_offset=case_off, request_offset=req_off,
                 stir_remapped=len(stir_map), authors_remapped=len(auth_map))
    return res, stats


def verify(res):
    errs = []
    for n, key in [("tenders", ["tender_id"]), ("contracts", ["contract_id"]), ("companies", ["company_stir"]),
                   ("customers", ["customer_stir"]), ("contacts", ["request_id"])]:
        d = res[n].duplicated(key).sum()
        if d:
            errs.append(f"{n}: {d} повторов {key}")
    both = set(res["companies"]["company_stir"]) & set(res["customers"]["customer_stir"])
    if both:
        errs.append(f"STIR одновременно фирма и заказчик: {len(both)}")
    T = set(res["tenders"]["tender_id"])
    for n in ("bids", "commission_members", "bid_documents", "requirements", "contracts", "inspector_decisions"):
        miss = set(res[n]["tender_id"]) - T - {""}
        if miss:
            errs.append(f"{n}: ссылки на несуществующие лоты ({len(miss)})")
    C = set(res["contracts"]["contract_id"])
    for n in ("amendments", "subcontracts"):
        miss = set(res[n]["contract_id"]) - C
        if miss:
            errs.append(f"{n}: ссылки на несуществующие договоры ({len(miss)})")
    S = set(res["companies"]["company_stir"])
    for n, c in [("bids", "company_stir"), ("company_persons", "company_stir"), ("financials", "company_stir")]:
        miss = set(res[n][c]) - S
        if miss:
            errs.append(f"{n}.{c}: неизвестные фирмы ({len(miss)})")
    return errs


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--a", default="data/synthetic")
    ap.add_argument("--b", required=True)
    ap.add_argument("--out", default="data/synthetic")
    args = ap.parse_args()
    res, stats = merge(load(args.a), load(args.b))
    errs = verify(res)
    if errs:
        raise SystemExit("ошибки слияния:\n  " + "\n  ".join(errs))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for n, df in res.items():
        df.to_csv(out / f"{n}.csv", index=False, lineterminator="\n")
    print("OK", stats)
    for n in ("companies", "customers", "tenders", "bids", "contracts", "contacts"):
        print(f"  {n}: {len(res[n])}")


if __name__ == "__main__":
    main()
