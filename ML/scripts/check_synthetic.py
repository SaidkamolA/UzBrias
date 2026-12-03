#!/usr/bin/env python3
"""UzBrias: проверка синтетического набора (раздел 8 ТЗ). Печатает «OK» или список ошибок.

    python ML/scripts/check_synthetic.py                      # data/synthetic/, реальные STIR из data/Uzbek_BRIAS_Data/data/processed/
    python ML/scripts/check_synthetic.py --data DIR --real-dir DIR [--skip-repro]

Правила признаков — раздел 5 ТЗ; реализованы здесь заново по CSV, независимо от генератора.
"""
import argparse
import datetime as dt
import hashlib
import re
import subprocess
import sys
import tempfile
from collections import defaultdict
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
TABLES = ["companies", "company_persons", "customers", "tenders", "bids", "commission_members", "bid_documents",
          "requirements", "market_prices", "okved_map", "financials", "tax_risk", "contracts", "amendments",
          "subcontracts", "contacts", "inspector_decisions"]
W1 = {"A1": 8, "A3": 4, "A4": 8, "B4": 8, "D1": 4, "D2": 4, "D8": 4, "C1": 12, "C2": 8, "C6": 8, "C7": 6,
      "D4": 4, "D7": 8, "D5": 6}
W2 = {"B3": 30, "C4": 25, "C8": 30, "B5": 15}
ALL = list(W1) + list(W2)
LEVEL_RANK = {"low": 0, "medium": 1, "high": 2, "urgent": 3}


def d(x):
    return dt.date.fromisoformat(x) if isinstance(x, str) and x else None


def add_months(a, m):
    y, mo = a.year + (a.month - 1 + m) // 12, (a.month - 1 + m) % 12 + 1
    last = [31, 29 if y % 4 == 0 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][mo - 1]
    return dt.date(y, mo, min(a.day, last))


def level(score, urgent=False):
    if urgent:
        return "urgent"
    return "low" if score < 25 else ("medium" if score < 50 else "high")


def load(data):
    t = {}
    for n in TABLES + ["answer_key"]:
        t[n] = pd.read_csv(data / f"{n}.csv", dtype=str, keep_default_na=False)
    return t


class Rules:
    def __init__(self, t):
        self.t = t
        self.T = t["tenders"].set_index("tender_id", drop=False)
        self.co = t["companies"].set_index("company_stir", drop=False)
        self.bids = defaultdict(list)
        for r in t["bids"].to_dict("records"):
            self.bids[r["tender_id"]].append(r)
        self.docs = defaultdict(list)
        for r in t["bid_documents"].to_dict("records"):
            self.docs[r["tender_id"]].append(r)
        self.comm = defaultdict(set)
        for r in t["commission_members"].to_dict("records"):
            self.comm[r["tender_id"]].add(r["member_hash"])
        self.people = defaultdict(list)   # stir -> [(hash, role, from, to)]
        self.by_person = defaultdict(set)
        for r in t["company_persons"].to_dict("records"):
            self.people[r["company_stir"]].append((r["person_hash"], r["role"], d(r["date_from"]), d(r["date_to"])))
            if r["role"] in ("founder", "director"):
                self.by_person[r["person_hash"]].add(r["company_stir"])
        self.tailored = {r["tender_id"]: r["is_tailored"] == "true" for r in t["requirements"].to_dict("records")}
        self.mp = {(r["category"], r["region"], r["unit"], r["date"]): int(r["price_uzs_per_unit"])
                   for r in t["market_prices"].to_dict("records")}
        self.okv = defaultdict(list)
        for r in t["okved_map"].to_dict("records"):
            self.okv[r["category"]].append(r["allowed_okved_prefix"])
        self.fin = {(r["company_stir"], int(r["year"])): r for r in t["financials"].to_dict("records")}
        self.tax = t["tax_risk"].to_dict("records")
        self.C = t["contracts"].set_index("contract_id", drop=False)
        self.c_by_tender = {r["tender_id"]: r for r in t["contracts"].to_dict("records")}
        self.c_by_winner = defaultdict(list)
        for r in t["contracts"].to_dict("records"):
            self.c_by_winner[r["winner_stir"]].append(r)
        self.am = defaultdict(list)
        for r in t["amendments"].to_dict("records"):
            self.am[r["contract_id"]].append(r)
        self.subs = defaultdict(list)
        for r in t["subcontracts"].to_dict("records"):
            self.subs[r["contract_id"]].append(r)
        self.contacts = t["contacts"].to_dict("records")
        self.dec = t["inspector_decisions"].to_dict("records")
        self.by_cust = defaultdict(list)
        for r in t["tenders"].to_dict("records"):
            self.by_cust[r["customer_stir"]].append(r)
        self.part = defaultdict(list)  # stir -> tender_ids where bid
        for tid, bs in self.bids.items():
            for b in bs:
                self.part[b["company_stir"]].append(tid)
        self.s1_base, self.f1, self.pts1, self.f2 = {}, {}, {}, {}

    # ---- признаки Балла 1 ----
    def persons_at(self, stir, a, b):
        return {h for h, role, f, to in self.people[stir] if role in ("founder", "director")
                and (f is None or f <= b) and (to is None or to >= a)}

    def lot_features(self, tid):
        r = self.T.loc[tid]
        pub, dl, aw = d(r["published_date"]), d(r["bid_deadline"]), d(r["award_date"])
        bids = self.bids[tid]
        stirs = sorted({b["company_stir"] for b in bids})
        w = r["winner_stir"]
        start, wprice = int(r["starting_price_uzs"]), int(r["winning_price_uzs"])
        f, pts = set(), {}
        if int(r["portal_bidders"]) <= 2:
            f.add("A1")
        wd = int(np.busday_count(np.datetime64(pub), np.datetime64(dl)))
        if wd < (12 if r["method"] == "tender" else 5):
            f.add("A3")
        if self.tailored.get(tid):
            f.add("A4")
        mp = self.mp.get((r["category"], r["region"], r["unit"], pub.replace(day=1).isoformat()))
        if mp and start >= 1.5 * mp * float(r["volume"]):
            f.add("B4")
        reg = d(self.co.loc[w, "registration_date"])
        if add_months(reg, 12) > aw:
            f.add("D1")
            pts["D1"] = 8 if (add_months(reg, 6) > aw and int(self.co.loc[w, "charter_capital_uzs"]) >= 0.5 * start) else 4
        if not any(self.co.loc[w, "okved"].startswith(p) for p in self.okv[r["category"]]):
            f.add("D2")
        # пары участников
        ppl = {s: self.persons_at(s, pub, aw) for s in stirs}
        ip = defaultdict(set)
        ts = defaultdict(list)
        for b in bids:
            ip[b["company_stir"]].add(b["ip_hash"])
            ts[b["company_stir"]].append(dt.datetime.fromisoformat(b["submitted_at"]))
        docs = defaultdict(list)
        for x in self.docs[tid]:
            docs[x["company_stir"]].append(x)
        for a, b in combinations(stirs, 2):
            if ppl[a] & ppl[b]:
                f.add("C1")
            ca, cb = self.co.loc[a], self.co.loc[b]
            if (ca["phone_hash"] == cb["phone_hash"] or ca["email_hash"] == cb["email_hash"]
                    or ca["address"] == cb["address"] or ip[a] & ip[b]):
                f.add("C2")
            for x in docs[a]:
                for y in docs[b]:
                    if x["file_author"] == y["file_author"] or \
                            bin(int(x["text_simhash"], 16) ^ int(y["text_simhash"], 16)).count("1") <= 3:
                        f.add("C6")
            if any(abs((p - q).total_seconds()) <= 300 for p in ts[a] for q in ts[b]):
                f.add("C7")
        if any(ppl[s] & self.comm[tid] for s in stirs):
            f.add("C1")
        if any(x["company_stir"] == w and d(x["listed_from"]) <= aw and (not x["listed_to"] or d(x["listed_to"]) >= aw)
               for x in self.tax):
            f.add("D4")
        # D7
        loadv = wprice
        for c in self.c_by_winner[w]:
            if c["tender_id"] == tid:
                continue
            if d(c["signed_date"]) < aw and (not c["actual_end_date"] or d(c["actual_end_date"]) > aw):
                loadv += max(0, int(c["price_uzs"]) - int(c["paid_uzs"]))
        fr = self.fin.get((w, aw.year - 1))
        cap = (int(fr["revenue_uzs"]) + int(fr["extra_financing_uzs"])) if fr else 0
        if loadv > cap:
            f.add("D7")
        # D5
        win = [x for x in self.by_cust[r["customer_stir"]] if aw - dt.timedelta(days=365) < d(x["award_date"]) <= aw]
        if len(win) >= 5:
            tot = sum(int(self.c_by_tender[x["tender_id"]]["price_uzs"]) for x in win)
            mine = sum(int(self.c_by_tender[x["tender_id"]]["price_uzs"]) for x in win if x["winner_stir"] == w)
            if mine > 0.70 * tot:
                f.add("D5")
        return f, pts

    def linked(self, stir):
        out = {stir}
        for h, role, *_ in self.people[stir]:
            if role in ("founder", "director"):
                out |= self.by_person[h]
        return out

    def run(self):
        for tid in self.T.index:
            f, pts = self.lot_features(tid)
            self.f1[tid], self.pts1[tid] = f, pts
            self.s1_base[tid] = sum(pts.get(x, W1[x]) for x in f)
        # D8: репутация победителя (+ фирм с теми же учредителями/директорами) за 24 мес. до лота
        for tid in self.T.index:
            r = self.T.loc[tid]
            aw = d(r["award_date"])
            grp = self.linked(r["winner_stir"])
            hist = sorted({x for s in grp for x in self.part[s]
                           if aw - dt.timedelta(days=730) <= d(self.T.loc[x, "award_date"]) < aw and x != tid})
            avg = np.mean([self.s1_base[x] for x in hist]) if hist else 0
            conf = any(x["company_stir"] in grp and x["decision"] == "confirmed"
                       and aw - dt.timedelta(days=730) <= d(x["decision_date"]) < aw for x in self.dec)
            p = 8 if (avg >= 50 or conf) else (4 if avg >= 25 else 0)
            if p:
                self.f1[tid].add("D8")
                self.pts1[tid]["D8"] = p
        # Балл 2
        for cid in self.C.index:
            c = self.C.loc[cid]
            tid = c["tender_id"]
            r = self.T.loc[tid]
            f = set()
            ams = sorted(self.am[cid], key=lambda a: int(a["amendment_no"]))
            prices = [int(a["new_price_uzs"]) for a in ams if a["new_price_uzs"]]
            if prices and prices[-1] > 1.10 * int(c["price_uzs"]):
                f.add("B3")
            if len(ams) >= 2 or any(a["new_deadline"] for a in ams):
                f.add("B5")
            losers = {b["company_stir"] for b in self.bids[tid] if b["is_winner"] != "true"}
            if any(s["subcontractor_stir"] in losers for s in self.subs[cid]):
                f.add("C4")
            stirs = {b["company_stir"] for b in self.bids[tid]}
            for x in self.contacts:
                if x["stir_a"] in stirs and x["stir_b"] in stirs and x["stir_a"] != x["stir_b"] \
                        and d(x["period_from"]) <= d(r["published_date"]) and d(x["period_to"]) >= d(r["award_date"]) \
                        and int(x["n_calls"]) + int(x["n_messages"]) >= 10:
                    f.add("C8")
            self.f2[cid] = f

    def score1(self, tid):
        f, p = self.f1[tid], self.pts1[tid]
        return sum(p.get(x, W1[x]) for x in f), level(sum(p.get(x, W1[x]) for x in f), "C1" in f)

    def score2(self, cid):
        s = sum(W2[x] for x in self.f2[cid])
        return s, level(s)


def check(data, real_dir, skip_repro, seed):
    errs, warns = [], []
    t = load(data)

    # 1. is_synthetic и отсутствие открытых персональных данных
    pii = [(re.compile(r"\+?998\d{9}"), "телефон"), (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "e-mail"),
           (re.compile(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b"), "IP"), (re.compile(r"\b\d{14}\b"), "ПИНФЛ")]
    hexcols = ["phone_hash", "email_hash", "person_hash", "member_hash", "ip_hash", "device_hash", "ecp_cert_hash",
               "text_simhash"]
    for n, df in t.items():
        if n == "answer_key":
            continue
        if "is_synthetic" not in df.columns or (df["is_synthetic"] != "true").any():
            errs.append(f"{n}: is_synthetic не true во всех строках")
        for c in df.columns:
            if c in hexcols and not df[c].str.fullmatch(r"[0-9a-f]{16}").all():
                errs.append(f"{n}.{c}: не 16 hex-символов")
            for rx, what in pii:
                if c not in hexcols and df[c].astype(str).str.contains(rx).any():
                    errs.append(f"{n}.{c}: найден похожий на {what} текст")

    # 2. диапазоны идентификаторов
    co, cu, T = t["companies"], t["customers"], t["tenders"]
    if not co["company_stir"].str.fullmatch(r"9\d{8}").all():
        errs.append("companies: STIR фирм должен быть 9 цифр с 9")
    if not cu["customer_stir"].str.fullmatch(r"8\d{8}").all():
        errs.append("customers: STIR заказчиков должен быть 9 цифр с 8")
    if not T["tender_id"].str.fullmatch(r"SYN-\d{6}").all():
        errs.append("tenders: tender_id не SYN-XXXXXX")
    if not t["contracts"]["contract_id"].str.fullmatch(r"SYN-C-\d{6}").all():
        errs.append("contracts: contract_id не SYN-C-XXXXXX")

    # 3. пересечение с реальными данными
    real_files = sorted(Path(real_dir).glob("*.csv")) if real_dir and Path(real_dir).is_dir() else []
    if not real_files:
        warns.append(f"нет реальных CSV в {real_dir}: сверка STIR не выполнена")
    else:
        real_ids, real_names = set(), set()
        for p in real_files:
            df = pd.read_csv(p, dtype=str, keep_default_na=False)
            for c in df.columns:
                if "stir" in c.lower() or c.lower() in ("inn", "company_key", "winner_key"):
                    real_ids |= set(df[c].str.strip())
                if c.lower() in ("company_name", "customer_name"):
                    real_names |= set(df[c].str.strip().str.upper())
        ours = set(co["company_stir"]) | set(cu["customer_stir"])
        hit = sorted(ours & real_ids)
        if hit:
            errs.append(f"STIR совпадают с реальными: {hit[:10]}")
        nh = sorted((set(co["company_name"].str.upper()) | set(cu["customer_name"].str.upper())) & real_names)
        if nh:
            errs.append(f"названия совпадают с реальными: {nh[:10]}")
        print(f"Сверка с реальными данными: {len(real_files)} файлов, {len(real_ids)} идентификаторов, совпадений STIR: {len(hit)}")

    # 4. ссылочная целостность
    S, C, tids = set(co["company_stir"]), set(t["contracts"]["contract_id"]), set(T["tender_id"])

    def ref(table, col, allowed):
        bad = sorted(set(t[table][col]) - allowed)
        if bad:
            errs.append(f"{table}.{col}: нет ссылки для {bad[:5]}")
    for tb in ["bids", "commission_members", "bid_documents", "requirements", "contracts", "inspector_decisions"]:
        ref(tb, "tender_id", tids)
    for tb in ["company_persons", "bids", "bid_documents", "financials", "tax_risk", "inspector_decisions"]:
        ref(tb, "company_stir", S)
    ref("tenders", "winner_stir", S)
    ref("tenders", "customer_stir", set(cu["customer_stir"]))
    ref("contracts", "winner_stir", S)
    ref("subcontracts", "subcontractor_stir", S)
    ref("contacts", "stir_a", S)
    ref("contacts", "stir_b", S)
    for tb in ["amendments", "subcontracts"]:
        ref(tb, "contract_id", C)
    bset = set(zip(t["bids"]["tender_id"], t["bids"]["company_stir"]))
    if not set(zip(t["bid_documents"]["tender_id"], t["bid_documents"]["company_stir"])) <= bset:
        errs.append("bid_documents: есть документы без заявки")
    wins = t["bids"][t["bids"]["is_winner"] == "true"]
    if set(zip(wins["tender_id"], wins["company_stir"])) != set(zip(T["tender_id"], T["winner_stir"])):
        errs.append("bids.is_winner не совпадает с tenders.winner_stir")
    for _, a in t["answer_key"].iterrows():
        pool = {"tender": tids, "contract": C, "company": S}.get(a["entity_type"])
        if pool is None or a["entity_id"] not in pool:
            errs.append(f"answer_key: {a['entity_type']} {a['entity_id']} не найден")

    # 5. признаки и ключ ответов
    R = Rules(t)
    R.run()
    fired_any = set()
    computed_level = {}
    for _, a in t["answer_key"].iterrows():
        et, eid = a["entity_type"], a["entity_id"]
        exp = {x for x in a["expected_fired"].split(";") if x}
        nexp = {x for x in a["expected_not_fired"].split(";") if x}
        if et == "tender":
            got = set(R.f1[eid])
            sc, lv = R.score1(eid)
        elif et == "contract":
            got = set(R.f2[eid])
            sc, lv = R.score2(eid)
        else:
            continue
        computed_level[(a["scenario_id"], et, eid)] = lv
        fired_any |= got
        tag = f"{a['scenario_id']} {et} {eid}"
        if not exp <= got:
            errs.append(f"{tag}: не сработали {sorted(exp - got)} (сработали {sorted(got)})")
        if nexp & got:
            errs.append(f"{tag}: сработала ловушка {sorted(nexp & got)}")
        if lv != a["expected_level"]:
            errs.append(f"{tag}: уровень {lv} (балл {sc}), ожидался {a['expected_level']}; сработали {sorted(got)}")
        for m in re.finditer(r"\b(D1|D8)=(\d)", a["note"]):
            if R.pts1.get(eid, {}).get(m.group(1)) != int(m.group(2)):
                errs.append(f"{tag}: {m.group(1)} даёт {R.pts1.get(eid, {}).get(m.group(1))}, ожидалось {m.group(2)}")
    # строки company: признаки срабатывают на лотах/договорах фирмы, уровень = максимум по объектам сценария
    for _, a in t["answer_key"][t["answer_key"]["entity_type"] == "company"].iterrows():
        s = a["entity_id"]
        got = set()
        for tid in R.part[s]:
            got |= R.f1[tid] | R.f2[R.c_by_tender[tid]["contract_id"]]
        for cid, subs in R.subs.items():
            if any(x["subcontractor_stir"] == s for x in subs):
                got |= R.f2[cid]
        exp = {x for x in a["expected_fired"].split(";") if x}
        if not exp <= got:
            errs.append(f"{a['scenario_id']} company {s}: не сработали {sorted(exp - got)}")
        mine = []
        for (sc_id, et, eid), lv in computed_level.items():
            if sc_id != a["scenario_id"]:
                continue
            tid = eid if et == "tender" else R.C.loc[eid, "tender_id"]
            subs = R.subs.get(R.c_by_tender[tid]["contract_id"], [])
            if tid in R.part[s] or any(x["subcontractor_stir"] == s for x in subs):
                mine.append(lv)
        if mine and max(mine, key=LEVEL_RANK.get) != a["expected_level"]:
            errs.append(f"{a['scenario_id']} company {s}: уровень {max(mine, key=LEVEL_RANK.get)}, ожидался {a['expected_level']}")
    missing = [x for x in ALL if x not in fired_any]
    if missing:
        errs.append(f"признаки не сработали ни на одном объекте answer_key: {missing}")

    # 6. сводка по фону (раздел 3)
    ak = t["answer_key"]
    scen_t = set(ak[(ak["scenario_id"] != "BG") & (ak["entity_type"] == "tender")]["entity_id"])
    sb = t["bids"][t["bids"]["tender_id"].isin(scen_t)]
    scen_firms = set(sb["company_stir"]) - set(t["bids"][~t["bids"]["tender_id"].isin(scen_t)]["company_stir"])
    Tn = T.assign(start=T["starting_price_uzs"].astype(int), win=T["winning_price_uzs"].astype(int),
                  nb=T["portal_bidders"].astype(int), pub=pd.to_datetime(T["published_date"]),
                  dl=pd.to_datetime(T["bid_deadline"]), aw=pd.to_datetime(T["award_date"]))
    bg = Tn[~Tn["tender_id"].isin(scen_t)]
    disc = 1 - bg["win"] / bg["start"]
    wd = np.busday_count(bg["pub"].values.astype("datetime64[D]"), bg["dl"].values.astype("datetime64[D]"))
    ctr = t["contracts"]
    scen_c = set(ctr[ctr["tender_id"].isin(scen_t)]["contract_id"])
    am_c = set(t["amendments"]["contract_id"]) - scen_c
    b3 = sum(1 for c in am_c if "B3" in R.f2[c])
    print("Сводка набора:")
    print(f"  фирм {len(co)} (только в сценариях и ловушках: {len(scen_firms)}), заказчиков {len(cu)}, лотов {len(T)}, регионов {T['region'].nunique()}, категорий {T['category'].nunique()}")
    print(f"  период {Tn['pub'].min().date()} – {Tn['aw'].max().date()}")
    print(f"  стартовая цена: медиана {Tn['start'].median() / 1e6:.0f} млн, мин {Tn['start'].min() / 1e6:.0f} млн, макс {Tn['start'].max() / 1e9:.1f} млрд")
    vc = bg["nb"].value_counts().sort_index()
    print("  участников в фоновом лоте: " + ", ".join(f"{k}: {v}" for k, v in vc.items()) + f"; доля с 2 участниками {(bg['nb'] <= 2).mean():.1%}")
    print(f"  скидка победителя (фон): {disc.min():.1%} – {disc.max():.1%}, медиана {disc.median():.1%}")
    print(f"  срок подачи (фон), рабочих дней: {wd.min()} – {wd.max()}")
    print(f"  договоры с допсоглашениями (фон): {len(am_c) / len(ctr):.1%}; из них рост цены >10%: {b3 / max(1, len(am_c)):.1%}")
    if not (bg["nb"] <= 2).mean() <= 0.15:
        errs.append("фон: доля лотов с 2 участниками > 15%")
    if not (disc.min() >= 0.0099 and disc.max() <= 0.2001):
        errs.append("фон: скидка победителя вне 1–20%")
    if not (wd.min() >= 12 and wd.max() <= 30):
        errs.append("фон: срок подачи вне 12–30 рабочих дней")
    # базовый набор — 222 фирмы, 26 заказчиков, 1500 лотов; объединённый (merge_synthetic.py) — больше
    if not (len(co) >= 222 and len(cu) >= 26 and len(T) >= 1500 and T["region"].nunique() == 14):
        errs.append("объём: ожидалось не меньше 222 фирм, 26 заказчиков, 1500 лотов и 14 регионов")
    if b3 / max(1, len(am_c)) > 0.03:
        errs.append("фон: доля допсоглашений с ростом цены >10% больше 3%")
    cnt = defaultdict(int)
    for tid in T["tender_id"]:
        for x in R.f1[tid]:
            cnt[x] += 1
    for cid in ctr["contract_id"]:
        for x in R.f2[cid]:
            cnt[x] += 1
    print("  срабатываний по всем объектам: " + ", ".join(f"{x} {cnt[x]}" for x in ALL))

    # 7. воспроизводимость
    if not skip_repro:
        gen = Path(__file__).resolve().parent / "make_synthetic.py"
        hs = []
        with tempfile.TemporaryDirectory() as tmp:
            for i in (1, 2):
                out = Path(tmp) / f"run{i}"
                subprocess.run([sys.executable, str(gen), "--seed", str(seed), "--out", str(out)], check=True,
                               capture_output=True)
                hs.append({p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.glob("*.csv"))})
        if hs[0] != hs[1]:
            errs.append("два запуска с одним seed дают разные файлы")
        cur = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(data).glob("*.csv"))}
        if seed == 42 and cur != hs[0]:
            warns.append("файлы в data/synthetic отличаются от свежей генерации с --seed 42")
        print(f"  воспроизводимость: 2 запуска с --seed {seed} {'совпали байт-в-байт' if hs[0] == hs[1] else 'РАЗНЫЕ'}")

    readme = Path(data) / "README.md"
    if not readme.exists() or "Все данные выдуманы, совпадения с реальными организациями и лицами случайны" not in readme.read_text("utf-8"):
        errs.append("README.md в data/synthetic отсутствует или без обязательной фразы")

    for w in warns:
        print("ПРЕДУПРЕЖДЕНИЕ:", w)
    if errs:
        print(f"ОШИБКИ ({len(errs)}):")
        for e in errs:
            print(" -", e)
        return 1
    print("OK")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default=str(ROOT / "data" / "synthetic"))
    ap.add_argument("--real-dir", default=str(ROOT / "data" / "Uzbek_BRIAS_Data" / "data" / "processed"))
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--skip-repro", action="store_true")
    a = ap.parse_args()
    sys.exit(check(Path(a.data), a.real_dir, a.skip_repro, a.seed))


if __name__ == "__main__":
    main()
