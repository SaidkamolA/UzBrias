#!/usr/bin/env python3
"""UzBrias: генератор синтетического демо-набора (ТЗ v1.0 от 02.12.2026).

Все фирмы, люди, заказчики и лоты выдуманы. STIR фирм 9xxxxxxxx, заказчиков 8xxxxxxxx,
лоты SYN-000001, договоры SYN-C-000001. Персональные данные только как SHA-256[:16]
от выдуманных значений; исходные значения нигде не сохраняются.

    python scripts/make_synthetic.py --seed 42            # -> data/synthetic/
    python scripts/make_synthetic.py --seed 42 --out DIR

Два запуска с одним seed дают байт-в-байт одинаковые файлы.
"""
import argparse
import csv
import datetime as dt
import hashlib
import math
from pathlib import Path

import numpy as np

D = dt.date
TZ = dt.timezone(dt.timedelta(hours=5))
PERIOD_START, PERIOD_END = D(2025, 1, 1), D(2026, 11, 30)
SNAPSHOT = PERIOD_END

REGIONS = [
    "город Ташкент", "Ташкентская область", "Андижанская область", "Бухарская область",
    "Джизакская область", "Кашкадарьинская область", "Навоийская область", "Наманганская область",
    "Самаркандская область", "Сурхандарьинская область", "Сырдарьинская область",
    "Ферганская область", "Хорезмская область", "Республика Каракалпакстан",
]
# (название региона на узб., город для адреса)
REGION_UZ = {
    "город Ташкент": ("TOSHKENT SHAHRI", "Toshkent sh."),
    "Ташкентская область": ("TOSHKENT VILOYATI", "Nurafshon sh."),
    "Андижанская область": ("ANDIJON VILOYATI", "Andijon sh."),
    "Бухарская область": ("BUXORO VILOYATI", "Buxoro sh."),
    "Джизакская область": ("JIZZAX VILOYATI", "Jizzax sh."),
    "Кашкадарьинская область": ("QASHQADARYO VILOYATI", "Qarshi sh."),
    "Навоийская область": ("NAVOIY VILOYATI", "Navoiy sh."),
    "Наманганская область": ("NAMANGAN VILOYATI", "Namangan sh."),
    "Самаркандская область": ("SAMARQAND VILOYATI", "Samarqand sh."),
    "Сурхандарьинская область": ("SURXONDARYO VILOYATI", "Termiz sh."),
    "Сырдарьинская область": ("SIRDARYO VILOYATI", "Guliston sh."),
    "Ферганская область": ("FARG‘ONA VILOYATI", "Farg‘ona sh."),
    "Хорезмская область": ("XORAZM VILOYATI", "Urganch sh."),
    "Республика Каракалпакстан": ("QORAQALPOG‘ISTON RESPUBLIKASI", "Nukus sh."),
}
CATEGORIES = ["Капитальный ремонт", "Текущий ремонт", "Новое строительство", "Дороги",
              "Благоустройство", "Инженерные сети"]
CAT_W = [0.30, 0.25, 0.15, 0.12, 0.10, 0.08]
UNIT = {"Капитальный ремонт": "m2", "Текущий ремонт": "m2", "Новое строительство": "m2",
        "Дороги": "km", "Благоустройство": "m2", "Инженерные сети": "km"}
BASE_PRICE = {"Капитальный ремонт": 600_000, "Текущий ремонт": 240_000, "Новое строительство": 4_500_000,
              "Дороги": 2_400_000_000, "Благоустройство": 180_000, "Инженерные сети": 1_100_000_000}
OKVED_MAP = {
    "Капитальный ремонт": ["41.20", "43.2", "43.3", "43.9", "71.12"],
    "Текущий ремонт": ["41.20", "43.2", "43.3", "43.9"],
    "Новое строительство": ["41.1", "41.20", "71.12"],
    "Дороги": ["42.11", "42.13"],
    "Благоустройство": ["41.20", "42.99", "43.3", "43.9"],
    "Инженерные сети": ["42.21", "42.22", "42.99", "43.21", "43.22"],
}
OKVEDS = ["41.20", "41.10", "42.11", "42.13", "42.21", "42.22", "42.99", "43.21", "43.22", "43.39", "43.99", "71.12"]
OKVED_W = [0.42, 0.03, 0.10, 0.04, 0.07, 0.04, 0.03, 0.05, 0.05, 0.07, 0.05, 0.05]

W1 = {"A1": 8, "A3": 4, "A4": 8, "B4": 8, "D1": 4, "D2": 4, "D8": 4, "C1": 12, "C2": 8, "C6": 8,
      "C7": 6, "D4": 4, "D7": 8, "D5": 6}
W2 = {"B3": 30, "C4": 25, "C8": 30, "B5": 15}
SCORE1 = ["A1", "A3", "A4", "B4", "D1", "D2", "D8", "C1", "C2", "C6", "C7", "D4", "D7", "D5"]
SCORE2 = ["B3", "C4", "C8", "B5"]

NAME_A = ["SHAMOL", "BUNYOD", "OLTIN", "YANGI", "NUR", "ZAMIN", "TOG‘", "ISTIQBOL", "SAXOVAT", "KAMALAK",
          "DIYOR", "MUSTAHKAM", "OQ", "KO‘K", "SARVAR", "ZARIN", "BARAKA", "UMID", "TONG", "YULDUZ",
          "SHAFAQ", "BOSTON", "LOCHIN", "IRMOQ", "QOYA", "CHINOR", "ARSLON", "GULZOR", "SAHRO", "OSMON"]
NAME_B = ["QURILISH", "BUNYODKOR", "STROY", "INVEST", "MONTAJ", "LOYIHA", "YO‘L", "TA’MIR", "TEXNO",
          "ARXITEKT", "QURUVCHI", "BETON", "TARMOQ", "OBOD", "MEGA"]
NAME_C = ["SERVIS", "GROUP", "PLYUS", "TRADE", "MAX", "PRO", "SAVDO", "KOMPLEKS", "XOLDING", "INJINIRING"]
STREETS = ["Navro‘z", "Bog‘ishamol", "Mustaqillik", "Yangi hayot", "Bunyodkor", "Do‘stlik", "Istiqlol",
           "Guliston", "Bahor", "Nurafshon", "Ipak yo‘li", "Mehrjon", "Oqtepa", "Sohil", "Yoshlik", "Chorbog‘",
           "Kamolon", "Bobur", "Zarafshon", "Olmazor"]
MFY = ["Navbahor", "Yangi hayot", "Do‘stlik", "Bog‘bon", "Oqqo‘rg‘on", "Gulobod", "Tinchlik", "Ziyokor",
       "Obod", "Charxin", "Sharq", "Yangiobod", "Qo‘rg‘oncha", "Mevazor", "Paxtakor"]
CUST_NAMES = ["OQ YO‘L", "YANGI QADAM", "OBOD MASKAN", "NURLI DIYOR", "SHARQ YULDUZI", "BUNYODKOR MAKON",
              "TONG SAHAR", "ZAMIN OBOD", "YASHIL VODIY", "KAMALAK", "ISTIQBOL MAKONI", "GULISTON OBOD"]
TITLES = {
    "Капитальный ремонт": ["{n}-son umumta’lim maktabi binosini mukammal ta’mirlash",
                           "{n}-son maktabgacha ta’lim tashkiloti binosini mukammal ta’mirlash",
                           "{n}-son oilaviy poliklinika binosini mukammal ta’mirlash",
                           "“{m}” MFY guzari binosini mukammal ta’mirlash"],
    "Текущий ремонт": ["{n}-son umumta’lim maktabi binosini joriy ta’mirlash",
                       "{n}-son maktabgacha ta’lim tashkiloti binosini joriy ta’mirlash",
                       "Tuman madaniyat markazi binosini joriy ta’mirlash ({n}-bosqich)"],
    "Новое строительство": ["{n} o‘rinli maktabgacha ta’lim tashkiloti binosini qurish",
                            "{n} o‘rinli umumta’lim maktabi binosini qurish",
                            "“{m}” MFYda {n}-sonli ko‘p qavatli turar-joy binosini qurish"],
    "Дороги": ["“{m}” MFY ichki yo‘llarini asfaltlash", "“{m}” MFY ko‘chalarini ta’mirlash ({n}-qism)",
               "Tuman avtomobil yo‘lini rekonstruksiya qilish ({n}-km)"],
    "Благоустройство": ["“{m}” MFY hududini obodonlashtirish", "{n}-son maktab hududini obodonlashtirish",
                        "Tuman markaziy bog‘ini obodonlashtirish ({n}-bosqich)"],
    "Инженерные сети": ["“{m}” MFYda ichimlik suvi tarmoqlarini qurish",
                        "“{m}” MFYda kanalizatsiya tarmoqlarini rekonstruksiya qilish",
                        "{n}-son maktabga issiqlik tarmog‘ini o‘tkazish"],
}
AMEND_REASONS = ["dopolnitelnye raboty", "udorozhanie materialov", "izmenenie proektnoy dokumentatsii",
                 "uvelichenie obema rabot", "prodlenie sroka iz-za pogodnyh usloviy"]


def h16(kind, value):
    return hashlib.sha256(f"{kind}:{value}".encode("utf-8")).hexdigest()[:16]


def boff(d, n):
    """n рабочих дней (пн-пт) после d; d сначала сдвигается на рабочий день вперёд."""
    return np.busday_offset(np.datetime64(d, "D"), n, roll="forward").astype(object)


def bcount(a, b):
    return int(np.busday_count(np.datetime64(a, "D"), np.datetime64(b, "D")))


def add_months(d, m):
    y, mo = d.year + (d.month - 1 + m) // 12, (d.month - 1 + m) % 12 + 1
    last = [31, 29 if y % 4 == 0 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][mo - 1]
    return D(y, mo, min(d.day, last))


def months_between(a, b):
    return (b.year - a.year) * 12 + (b.month - a.month)


class Gen:
    def __init__(self, seed):
        self.seed = seed
        self.rng = np.random.default_rng(seed)
        self.used_fake = set()
        self.firms = {}          # stir -> dict
        self.firm_order = []
        self.customers = []
        self.persons = []        # company_persons rows
        self.cust_staff = {}     # customer_stir -> [person_hash]
        self.lots = []
        self.tax = []
        self.contacts = []
        self.decisions = []
        self.key = []
        self.reqs = {}           # lot uid -> (text, tailored, reason)

    # ---------- small helpers ----------
    def u(self, a, b):
        return float(self.rng.uniform(a, b))

    def ri(self, a, b):  # inclusive
        return int(self.rng.integers(a, b + 1))

    def pick(self, seq):
        return seq[int(self.rng.integers(0, len(seq)))]

    def fake(self, kind, maker):
        while True:
            v = maker()
            if (kind, v) not in self.used_fake:
                self.used_fake.add((kind, v))
                return h16(kind, v)

    def fake_phone(self):
        return self.fake("phone", lambda: "+998" + str(self.pick([90, 91, 93, 94, 95, 97, 99, 33, 88]))
                         + f"{self.ri(0, 9_999_999):07d}")

    def fake_email(self, name):
        base = name.split()[0].lower().replace("‘", "").replace("’", "")
        return self.fake("email", lambda: f"{base}{self.ri(1, 9999)}@{self.pick(['mail.uz', 'gmail.com', 'umail.uz'])}")

    def fake_ip(self):
        return self.fake("ip", lambda: f"{self.ri(11, 223)}.{self.ri(0, 255)}.{self.ri(0, 255)}.{self.ri(1, 254)}")

    def fake_device(self):
        return self.fake("device", lambda: f"dev-{self.ri(0, 16**12):012x}")

    def fake_cert(self):
        return self.fake("ecp", lambda: f"cert-{self.ri(0, 16**12):012x}")

    def fake_pinfl(self):
        return self.fake("pinfl", lambda: f"{self.pick([3, 4, 5, 6])}{self.ri(0, 10**13 - 1):013d}")

    def new_stir(self, first):
        while True:
            s = str(self.ri(first * 10**8 + 1, first * 10**8 + 99_999_999))
            if ("stir", s) not in self.used_fake:
                self.used_fake.add(("stir", s))
                return s

    def author_name(self):
        alnum = "ABCDEFGHJKLMNPQRSTUVWXYZ0123456789"
        while True:
            v = "DESKTOP-" + "".join(self.pick(alnum) for _ in range(7))
            if ("author", v) not in self.used_fake:
                self.used_fake.add(("author", v))
                return v

    def simhash(self):
        return f"{int(self.rng.integers(0, 2**63)) * 2 + self.ri(0, 1):016x}"

    def company_name(self):
        while True:
            form = self.pick(["MCHJ"] * 8 + ["XK", "AJ"])
            n = f"{self.pick(NAME_A)} {self.pick(NAME_B)} {self.pick(NAME_C)} {form}"
            if ("cname", n) not in self.used_fake:
                self.used_fake.add(("cname", n))
                return n

    def address(self, region):
        city = REGION_UZ[region][1]
        while True:
            a = f"{city}, {self.pick(STREETS)} ko‘chasi {self.ri(1, 180)}"
            if ("addr", a) not in self.used_fake:
                self.used_fake.add(("addr", a))
                return a

    # ---------- entities ----------
    def add_firm(self, region, tag, reg=None, capital=None, okved=None, address=None, status="active",
                 liq=None, persons=True):
        stir = self.new_stir(9)
        name = self.company_name()
        if reg is None:
            reg = D(2010, 1, 1) + dt.timedelta(days=self.ri(0, (D(2023, 6, 30) - D(2010, 1, 1)).days))
        if capital is None:
            capital = int(round(min(5e9, max(1e7, math.exp(self.rng.normal(math.log(3e8), 1.0)))) / 1e6) * 1e6)
        if okved is None:
            okved = OKVEDS[int(self.rng.choice(len(OKVEDS), p=OKVED_W))]
        f = dict(stir=stir, name=name, reg=reg, capital=capital, okved=okved, region=region,
                 address=address or self.address(region), phone=self.fake_phone(), email=self.fake_email(name),
                 status=status, liq=liq, tag=tag, ips=[self.fake_ip() for _ in range(self.ri(1, 2))],
                 devices=[self.fake_device() for _ in range(self.ri(1, 2))], ecp=self.fake_cert(),
                 author=self.author_name(), people={})
        self.firms[stir] = f
        self.firm_order.append(stir)
        if persons:
            self.add_persons(f)
        return stir

    def add_person_row(self, stir, ph, role, share, dfrom, dto=None):
        self.persons.append(dict(company_stir=stir, person_hash=ph, role=role, share_pct=share,
                                 date_from=dfrom, date_to=dto))
        self.firms[stir]["people"].setdefault(role, []).append(ph)

    def add_persons(self, f, founders=None, director=None):
        stir, reg = f["stir"], f["reg"]
        if founders is None:
            n = self.pick([1, 1, 1, 2, 2, 3])
            shares = {1: [100], 2: [60, 40], 3: [50, 30, 20]}[n]
            founders = [(self.fake_pinfl(), s) for s in shares]
        for ph, s in founders:
            self.add_person_row(stir, ph, "founder", s, reg)
        if director is None:
            if self.rng.random() < 0.6:
                director = founders[0][0]
            else:
                director = self.fake_pinfl()
            if self.rng.random() < 0.12 and reg < D(2022, 1, 1):  # смена директора
                old = self.fake_pinfl()
                change = reg + dt.timedelta(days=self.ri(200, 1500))
                self.add_person_row(stir, old, "director", None, reg, change - dt.timedelta(days=1))
                self.add_person_row(stir, director, "director", None, change)
            else:
                self.add_person_row(stir, director, "director", None, reg)
        else:
            self.add_person_row(stir, director, "director", None, reg, f.get("liq"))
        if self.rng.random() < 0.7:
            self.add_person_row(stir, self.fake_pinfl(), "accountant", None, reg + dt.timedelta(days=self.ri(0, 400)))

    def market_price(self, cat, region, month):
        base = BASE_PRICE[cat] * self.rf[region] * self.cf[(cat, region)]
        return int(round(base * 1.01 ** months_between(D(2025, 1, 1), month)))

    # ---------- lots ----------
    def new_lot(self, cust, cat, pub, start, tag, scen=None, method="tender", wd=None, award_bd=None,
                b4_factor=None, title=None):
        pub = boff(pub, 0)
        wd = wd if wd is not None else self.ri(12, 30)
        deadline = boff(pub, wd)
        award = boff(deadline, award_bd if award_bd is not None else self.ri(1, 5))
        region = cust["region"]
        unit = UNIT[cat]
        mp = self.market_price(cat, region, pub.replace(day=1))
        factor = b4_factor if b4_factor is not None else self.u(0.80, 1.25)
        vol = start / (mp * factor)
        vol = max(1, int(round(vol))) if unit == "m2" else max(0.001, round(vol, 3))
        if title is None:
            t = self.pick(TITLES[cat])
            title = t.format(n=self.ri(2, 98) if "o‘rinli" not in t else self.pick([60, 90, 120, 180, 240, 320]),
                             m=self.pick(MFY))
        lot = dict(uid=len(self.lots), title=title, cust=cust["stir"], region=region, category=cat,
                   method=method, pub=pub, deadline=deadline, award=award, start=int(start), unit=unit,
                   volume=vol, bids=[], tag=tag, scen=scen, designed=(tag != "BG"), docs_shared=None,
                   contract=None)
        self.lots.append(lot)
        return lot

    def times(self, lot, n, min_gap=1800):
        days = [lot["pub"] + dt.timedelta(days=i) for i in range(1, (lot["deadline"] - lot["pub"]).days + 1)]
        days = [d for d in days if d.weekday() < 5] or [lot["deadline"]]
        while True:
            ts = []
            for _ in range(n):
                d = self.pick(days)
                sec = self.ri(9 * 3600, 17 * 3600 + 3599)
                ts.append(dt.datetime(d.year, d.month, d.day, tzinfo=TZ) + dt.timedelta(seconds=sec))
            s = sorted(ts)
            if all((b - a).total_seconds() >= min_gap for a, b in zip(s, s[1:])):
                return ts

    def set_bids(self, lot, bidders, winner, disc=None, cover=(0.005, 0.12), times=None, ips=None,
                 prices=None, n_disq=0):
        start = lot["start"]
        if prices is None:
            d = disc if disc is not None else self.u(0.01, 0.20)
            wp = int(round(start * (1 - d) / 1000) * 1000)
            prices = {}
            for s in bidders:
                if s == winner:
                    prices[s] = wp
                else:
                    p = int(round(min(start, wp * (1 + self.u(*cover))) / 1000) * 1000)
                    prices[s] = max(p, wp + 1000 * self.ri(1, 50))
        if times is None:
            times = self.times(lot, len(bidders))
        bids = []
        for i, s in enumerate(bidders):
            f = self.firms[s]
            bids.append(dict(stir=s, price=prices[s], ts=times[i],
                             ip=(ips[i] if ips else self.pick(f["ips"])), dev=self.pick(f["devices"]),
                             ecp=f["ecp"], win=(s == winner), reserve=False, disq=False))
        losers = sorted([b for b in bids if not b["win"]], key=lambda b: (b["price"], b["ts"]))
        if losers:
            losers[0]["reserve"] = True
        for _ in range(n_disq):
            s = self.pick([x for x in self.pool(lot) if x not in bidders] or [None])
            if s is None:
                break
            f = self.firms[s]
            while True:
                t = self.times(lot, 1)[0]
                if all(abs((t - b["ts"]).total_seconds()) >= 1800 for b in bids):
                    break
            bids.append(dict(stir=s, price=int(round(start * self.u(0.75, 0.99) / 1000) * 1000),
                             ts=t, ip=self.pick(f["ips"]), dev=self.pick(f["devices"]),
                             ecp=f["ecp"], win=False, reserve=False, disq=True))
            bidders = bidders + [s]
        lot["bids"] = bids
        lot["winner"] = winner
        lot["wprice"] = prices[winner]

    def pool(self, lot, region_only=False):
        allowed = OKVED_MAP[lot["category"]]
        el = [s for s in self.bg_pool if any(self.firms[s]["okved"].startswith(p) for p in allowed)]
        reg = [s for s in el if self.firms[s]["region"] == lot["region"]]
        return reg if (region_only or len(reg) >= 8) else reg + [s for s in el if s not in reg]

    def taxed(self, stir, d):
        return any(t["stir"] == stir and t["from"] <= d and (t["to"] is None or t["to"] >= d) for t in self.tax)

    def bg_bidders(self, lot, n, include=(), exclude=()):
        reg = [s for s in self.pool(lot, region_only=True) if s not in include and s not in exclude]
        oth = [s for s in self.pool(lot) if s not in reg and s not in include and s not in exclude]
        chosen = list(include)
        while len(chosen) < n:
            src = reg if (reg and (self.rng.random() < 0.85 or not oth)) else oth
            s = self.pick(src)
            if s not in chosen:
                chosen.append(s)
        return chosen

    def bg_lot(self, cust, pub, cat=None, start=None, n=None, tag="BG", scen=None, winner=None,
               include=(), exclude=(), min_n=2):
        cat = cat or CATEGORIES[int(self.rng.choice(len(CATEGORIES), p=CAT_W))]
        if start is None:
            start = min(20e9, max(1e7, math.exp(self.rng.normal(math.log(1.5e8), 1.05))))
            start = int(round(start / 1000) * 1000)
        method = "selection" if self.rng.random() < 0.15 else "tender"
        lot = self.new_lot(cust, cat, pub, start, tag, scen, method=method)
        if n is None:
            n = int(self.rng.choice([2, 3, 4, 5, 6, 7], p=[0.12, 0.33, 0.25, 0.15, 0.09, 0.06]))
        n = max(n, min_n)
        bidders = self.bg_bidders(lot, n, include=include, exclude=exclude)
        if winner is None:
            elig = [s for s in bidders if not self.taxed(s, lot["award"])]
            if not elig:
                bidders[0] = self.pick([s for s in self.pool(lot) if not self.taxed(s, lot["award"])
                                        and s not in bidders])
                elig = [bidders[0]]
            winner = self.pick(elig)
        self.set_bids(lot, bidders, winner, n_disq=1 if self.rng.random() < 0.08 else 0)
        return lot

    def scale_lot(self, lot, f):
        lot["start"] = int(round(lot["start"] * f / 1000) * 1000)
        for b in lot["bids"]:
            b["price"] = int(round(b["price"] * f / 1000) * 1000)
        lot["wprice"] = next(b["price"] for b in lot["bids"] if b["win"])
        if lot["unit"] == "m2":
            lot["volume"] = max(1, int(round(lot["volume"] * f)))
        else:
            lot["volume"] = max(0.001, round(lot["volume"] * f, 3))

    # ---------- D5 (для настройки фона и ключа ответов) ----------
    def d5(self, lot):
        if not hasattr(self, "bycust"):
            self.bycust = {}
            for l in self.lots:
                self.bycust.setdefault(l["cust"], []).append(l)
        w, a = lot["winner"], lot["award"]
        win = [l for l in self.bycust[lot["cust"]] if a - dt.timedelta(days=365) < l["award"] <= a]
        if len(win) < 5:
            return False
        tot = sum(l["wprice"] for l in win)
        return sum(l["wprice"] for l in win if l["winner"] == w) > 0.70 * tot

    # =============================================================
    def build(self):
        rng = self.rng
        self.rf = {r: self.u(0.85, 1.15) for r in REGIONS}
        self.cf = {(c, r): self.u(0.97, 1.03) for c in CATEGORIES for r in REGIONS}

        # --- заказчики: 23 фоновых + K1 (S1) + K5 (S5) ---
        counts = [3, 2, 2, 1, 1, 2, 1, 2, 2, 2, 1, 2, 1, 1]
        names_used = set()
        for r, c in zip(REGIONS, counts):
            for _ in range(c):
                self.customers.append(self.make_customer(r, names_used))
        k1 = self.make_customer("Навоийская область", names_used)
        k5 = self.make_customer("Джизакская область", names_used)
        self.customers += [k1, k5]
        for c in self.customers:
            self.cust_staff[c["stir"]] = [self.fake_pinfl() for _ in range(8)]
        bg_customers = [c for c in self.customers if c not in (k1, k5)]

        # --- фоновые фирмы: 187 ---
        lot_w = np.array([1.0 * counts[i] for i in range(len(REGIONS))])
        p_reg = lot_w / lot_w.sum()
        self.bg_pool = []
        for i in range(181):
            r = REGIONS[int(rng.choice(len(REGIONS), p=p_reg))] if i >= 14 * 7 else REGIONS[i % 14]
            self.bg_pool.append(self.add_firm(r, "BG"))
        # T1: 4 фирмы в одном бизнес-центре (разные офисы)
        bc = "Toshkent sh., Navro‘z ko‘chasi 15, «Sharq» biznes markazi"
        t1 = [self.add_firm("город Ташкент", "T1", okved="41.20", address=f"{bc}, {o}-ofis")
              for o in (3, 7, 12, 21)]
        self.bg_pool += t1
        # T2: две обычные фирмы
        t2 = [self.add_firm("Ферганская область", "T2", okved="41.20") for _ in range(2)]
        self.bg_pool += t2
        # фоновые фирмы в налоговом списке (в периоды листинга не выигрывают)
        for s in self.bg_pool[5:9]:
            frm = D(2025, 1, 1) + dt.timedelta(days=self.ri(60, 500))
            to = frm + dt.timedelta(days=self.ri(90, 300)) if self.rng.random() < 0.5 else None
            self.tax.append(dict(stir=s, **{"from": frm, "to": to}))

        # --- сценарные (выделенные) фирмы ---
        nav = "Навоийская область"
        fF = self.fake_pinfl()
        S1A = self.add_firm(nav, "S1", reg=D(2016, 4, 12), okved="41.20", persons=False)
        S1B = self.add_firm(nav, "S1", reg=D(2018, 9, 3), okved="41.20", persons=False)
        S1C = self.add_firm(nav, "S1", reg=D(2017, 2, 20), okved="43.39")
        self.add_persons(self.firms[S1A], founders=[(fF, 60), (self.fake_pinfl(), 40)])
        self.add_persons(self.firms[S1B], founders=[(fF, 50), (self.fake_pinfl(), 50)])
        S2W = self.add_firm("Самаркандская область", "S2", reg=D(2019, 5, 14), okved="41.20")
        S2L = self.add_firm("Самаркандская область", "S2", reg=D(2020, 1, 22), okved="41.20")
        S3 = self.add_firm("Кашкадарьинская область", "S3", reg=D(2026, 3, 16), capital=2_000_000_000,
                           okved="46.73")
        S4W = self.add_firm("Ферганская область", "S4", reg=D(2015, 7, 1), okved="41.20")
        S4L = self.add_firm("Ферганская область", "S4", reg=D(2017, 11, 9), okved="43.39")
        F5 = self.add_firm("Ташкентская область", "S5", reg=D(2016, 3, 1), okved="41.20")
        xdir = self.fake_pinfl()
        P = self.add_firm("Бухарская область", "S6", reg=D(2018, 6, 5), okved="41.20", status="liquidated",
                          liq=D(2025, 9, 30), persons=False)
        self.add_persons(self.firms[P], founders=[(xdir, 100)], director=xdir)
        P2 = self.add_firm("Бухарская область", "S6", reg=D(2019, 8, 19), okved="41.20")
        Q = self.add_firm("Бухарская область", "S6", reg=D(2025, 12, 10), capital=20_000_000, okved="41.20",
                          persons=False)
        self.add_persons(self.firms[Q], founders=[(xdir, 100)], director=xdir)
        T4F = self.add_firm("Андижанская область", "T4", reg=D(2025, 11, 17), capital=10_000_000, okved="41.20")
        self.ids = dict(S1A=S1A, S1B=S1B, S1C=S1C, S2W=S2W, S2L=S2L, S3=S3, S4W=S4W, S4L=S4L, F5=F5, P=P,
                        P2=P2, Q=Q, T4F=T4F, t1=t1, t2=t2)

        # S7: фоновая фирма-«постоянный победитель» у заказчика K7
        k7 = [c for c in bg_customers if c["region"] == "Сырдарьинская область"][0]
        k7["weight"] *= 0.5
        W = [s for s in self.bg_pool if self.firms[s]["region"] == k7["region"]
             and self.firms[s]["okved"] == "41.20" and s not in t2 and not self.taxed(s, PERIOD_END)
             and not any(t["stir"] == s for t in self.tax)][0]
        self.firms[W]["tag"] = "S7"
        self.ids["W"] = W

        # ================= сценарии =================
        # S1: картель с ротацией, 13 лотов у K1 за 18 мес.
        cartel_ip = self.fake_ip()
        cartel_author = self.author_name()
        order = [S1A, S1B, S1C]
        s1 = []
        for i in range(13):
            pub = D(2025, 3, 3) + dt.timedelta(days=42 * i)
            w = order[i % 3]
            start = self.ri(1800, 2400) * 1_000_000 if w == S1A else self.ri(250, 400) * 1_000_000
            cat = self.pick(["Капитальный ремонт", "Текущий ремонт", "Благоустройство"])
            lot = self.new_lot(k1, cat, pub, start, "S1", scen="S1", wd=self.ri(12, 18))
            day = boff(lot["deadline"], -1)
            t0 = dt.datetime(day.year, day.month, day.day, tzinfo=TZ) + dt.timedelta(seconds=self.ri(10 * 3600, 16 * 3600))
            ts = [t0, t0 + dt.timedelta(seconds=self.ri(60, 240))]
            ts.append(ts[-1] + dt.timedelta(seconds=self.ri(60, 240)))
            bidders = [w] + [x for x in order if x != w]
            self.set_bids(lot, bidders, w, disc=self.u(0.02, 0.04), cover=(0.01, 0.04), times=ts,
                          ips=[cartel_ip] * 3)
            lot["docs_shared"] = dict(author=cartel_author, base=self.simhash())
            lot["note"] = f"лот {i + 1} из 13 в ротации"
            s1.append(lot)
        self.s1 = s1

        # S2: свой человек в комиссии
        c2 = [c for c in bg_customers if c["region"] == "Самаркандская область"][0]
        lot = self.new_lot(c2, "Капитальный ремонт", D(2026, 9, 7), 940_000_000, "S2", scen="S2", wd=6)
        self.set_bids(lot, [S2W, S2L], S2W, disc=self.u(0.02, 0.04), cover=(0.02, 0.05))
        lot["insider"] = self.firms[S2W]["people"]["director"][-1]
        lot["tailored"] = 2
        self.s2 = lot

        # S3: фирма-однодневка
        c3 = [c for c in bg_customers if c["region"] == "Кашкадарьинская область"][0]
        lot = self.new_lot(c3, "Новое строительство", D(2026, 6, 22), 3_000_000_000, "S3", scen="S3", wd=14,
                           award_bd=3)
        bidders = [S3] + self.bg_bidders(lot, 2)
        self.set_bids(lot, bidders, S3, disc=self.u(0.06, 0.09))
        self.tax.append(dict(stir=S3, **{"from": D(2026, 5, 15), "to": None}))
        self.s3 = lot

        # S4: раздутая цена и дележ
        c4 = [c for c in bg_customers if c["region"] == "Ферганская область"][1]
        lot = self.new_lot(c4, "Капитальный ремонт", D(2025, 8, 4), 0, "S4", scen="S4", wd=15)
        mp = self.market_price("Капитальный ремонт", c4["region"], lot["pub"].replace(day=1))
        lot["volume"] = 2400
        lot["start"] = int(round(1.7 * mp * 2400 / 1_000_000) * 1_000_000)
        bidders = [S4W, S4L] + self.bg_bidders(lot, 1)
        self.set_bids(lot, bidders, S4W, disc=0.02, cover=(0.01, 0.03))
        self.s4 = lot

        # S5: перегруз. 5 договоров 2025 г. у крупных заказчиков + новый лот у K5 в 2026 г.
        big = sorted(bg_customers, key=lambda c: -c["weight"])[:6]
        big = [c for c in big if c is not k7][:5]
        s5_setup = []
        for i, c in enumerate(big):
            lot = self.new_lot(c, "Новое строительство", D(2025, 5, 5) + dt.timedelta(days=35 * i),
                               1_900_000_000, "S5", scen="S5", wd=self.ri(14, 20))
            bidders = [F5] + self.bg_bidders(lot, 2)
            self.set_bids(lot, bidders, F5, disc=self.u(0.04, 0.06))
            lot["setup"] = True
            s5_setup.append(lot)
        k5_small = []
        for i in range(6):
            lot = self.bg_lot(k5, D(2025, 5, 12) + dt.timedelta(days=50 * i), cat="Текущий ремонт",
                              start=self.ri(60, 120) * 1_000_000, n=3,
                              exclude=[l["winner"] for l in k5_small])
            k5_small.append(lot)
        lot = self.new_lot(k5, "Новое строительство", D(2026, 3, 16), 3_000_000_000, "S5", scen="S5", wd=15)
        bidders = [F5] + self.bg_bidders(lot, 2)
        self.set_bids(lot, bidders, F5, disc=self.u(0.04, 0.07))
        self.s5_setup, self.s5 = s5_setup, lot

        # S6: повторный нарушитель
        c6 = [c for c in bg_customers if c["region"] == "Бухарская область"][0]
        lot = self.new_lot(c6, "Текущий ремонт", D(2025, 2, 10), 380_000_000, "S6", scen="S6", wd=14)
        day = boff(lot["deadline"], -2)
        t0 = dt.datetime(day.year, day.month, day.day, 11, 20, 14, tzinfo=TZ)
        other = self.bg_bidders(lot, 1)[0]
        ts = [t0, t0 + dt.timedelta(seconds=127), t0 - dt.timedelta(days=3, hours=2)]
        ipP = self.firms[P]["ips"][0]
        self.set_bids(lot, [P, P2, other], P, disc=self.u(0.03, 0.05), cover=(0.01, 0.03), times=ts,
                      ips=[ipP, ipP, self.firms[other]["ips"][0]])
        self.s6a = lot
        self.decisions.append(dict(case_id="CASE-0001", tender=lot, stir=P, decision="confirmed",
                                   date=D(2025, 7, 15), basis="Qo‘mita qarori №45 (DEMO)"))
        lot = self.new_lot(c6, "Текущий ремонт", D(2026, 5, 11), 450_000_000, "S6", scen="S6", wd=15)
        bidders = [Q] + self.bg_bidders(lot, 2)
        self.set_bids(lot, bidders, Q, disc=self.u(0.05, 0.08))
        self.s6b = lot

        # S7: постоянный победитель у K7 с 11.2025 по 10.2026
        s7 = []
        k7_bg_in_window = []
        for i in range(12):
            pub = D(2025, 11, 3) + dt.timedelta(days=29 * i + self.ri(0, 3))
            if i % 4 == 3:
                lot = self.bg_lot(k7, pub, start=self.ri(250, 400) * 1_000_000, n=self.ri(3, 4), exclude=[W],
                                  tag="S7", scen="S7")
                k7_bg_in_window.append(lot)
            else:
                lot = self.bg_lot(k7, pub, cat=self.pick(["Капитальный ремонт", "Текущий ремонт", "Благоустройство"]),
                                  start=self.ri(300, 700) * 1_000_000, n=self.ri(3, 5), include=[W], winner=W,
                                  tag="S7", scen="S7")
                s7.append(lot)
        self.s7 = s7

        # ================= ловушки =================
        tsh = [c for c in bg_customers if c["region"] == "город Ташкент"][0]
        lot = self.new_lot(tsh, "Текущий ремонт", D(2025, 9, 15), 210_000_000, "T1", scen="T1", wd=15)
        self.set_bids(lot, list(t1), t1[1])
        self.t1 = lot
        fer = [c for c in bg_customers if c["region"] == "Ферганская область"][1]
        lot = self.new_lot(fer, "Текущий ремонт", D(2026, 2, 2), 160_000_000, "T2", scen="T2", wd=14)
        third = self.bg_bidders(lot, 1, exclude=t2)[0]
        dl = lot["deadline"]
        t0 = dt.datetime(dl.year, dl.month, dl.day, 10, 14, 37, tzinfo=TZ)
        ts = [t0, t0 + dt.timedelta(hours=3, seconds=41), t0 - dt.timedelta(days=4, hours=-2)]
        self.set_bids(lot, [t2[0], t2[1], third], t2[1], times=ts)
        self.t2 = lot
        and_c = [c for c in bg_customers if c["region"] == "Андижанская область"][0]
        lot = self.new_lot(and_c, "Текущий ремонт", D(2026, 3, 23), 45_000_000, "T4", scen="T4", wd=13,
                           award_bd=2)
        self.set_bids(lot, [T4F] + self.bg_bidders(lot, 2), T4F, disc=0.10)
        self.t4 = lot
        sam = [c for c in bg_customers if c["region"] == "Самаркандская область"][1]
        lot = self.new_lot(sam, "Капитальный ремонт", D(2025, 11, 10), 520_000_000, "T6", scen="T6", wd=16)
        bidders = self.bg_bidders(lot, 3)
        p95 = lot["start"] * 95 // 100
        ts = sorted(self.times(lot, 3))
        self.set_bids(lot, bidders, bidders[0], times=ts,
                      prices={bidders[0]: p95, bidders[1]: p95, bidders[2]: lot["start"] * 985 // 1000})
        self.t6 = lot
        nam = [c for c in bg_customers if c["region"] == "Наманганская область"][0]
        lot = self.bg_lot(nam, D(2025, 6, 2), cat="Капитальный ремонт", start=640_000_000, n=4, tag="T3",
                          scen="T3")
        self.t3 = lot

        self.showcase(bg_customers, k7, names_used)

        # ================= фон =================
        n_bg = 1500 - len(self.lots)
        weights = np.array([c["weight"] for c in bg_customers])
        assign = rng.choice(len(bg_customers), size=n_bg, p=weights / weights.sum())
        span = (D(2026, 10, 1) - D(2025, 1, 2)).days
        for ci in assign:
            c = bg_customers[int(ci)]
            if c is k7:
                pub = D(2025, 1, 2) + dt.timedelta(days=self.ri(0, (D(2025, 6, 30) - D(2025, 1, 2)).days))
            else:
                pub = D(2025, 1, 2) + dt.timedelta(days=self.ri(0, span))
            self.bg_lot(c, pub)

        self.fix_d5()

        # T5: 4 «чистые» пары из двух фоновых лотов 2026 г.
        cand = [l for l in self.lots if l["tag"] == "BG" and l["award"] >= D(2026, 3, 1)
                and l["award"] <= D(2026, 8, 31) and len([b for b in l["bids"] if not b["disq"]]) >= 3]
        self.t5 = [cand[0], cand[len(cand) // 2]]
        for l in self.t5:
            l["tag"], l["scen"], l["designed"] = "T5", "T5", True

        # BG-лоты с текстами требований: 9 «заточенных» + 20 нормальных
        cand = [l for l in self.lots if l["tag"] == "BG" and len([b for b in l["bids"] if not b["disq"]]) >= 3
                and not l["cust"] == k5["stir"] and not self.d5(l)]
        idx = rng.choice(len(cand), size=29, replace=False)
        self.req_lots = [cand[int(i)] for i in sorted(idx)]
        for j, l in enumerate(self.req_lots):
            l["tailored"] = (j % 5) if j < 9 else None
            l["designed"] = True

        # нумерация по дате публикации
        self.lots.sort(key=lambda l: (l["pub"], l["award"], l["uid"]))
        for i, l in enumerate(self.lots, 1):
            l["id"] = f"SYN-{i:06d}"
            l["cid"] = f"SYN-C-{i:06d}"

        self.make_contracts()
        self.make_financials()
        self.make_cases()
        self.make_answer_key()

    # ================= витрина: каждая из 18 проверок на нескольких лотах =================
    def showcase(self, bg_customers, k7, names_used):
        """Сценарии V1–V9 на выделенных фирмах (не из фонового пула), чтобы каждая проверка
        срабатывала на нескольких лотах и в очереди были лоты всех уровней."""
        V = self.v = {}
        self.v_nofin = set()
        cust = [c for c in bg_customers if c is not k7]
        pos = [0]

        def nextc():
            c = cust[pos[0] % len(cust)]
            pos[0] += 5
            return c

        def firm(key, region, **kw):
            s = self.add_firm(region, "V", **kw)
            V[key] = s
            return s

        def tms(lot, n):
            day = boff(lot["deadline"], -1)
            t0 = dt.datetime(day.year, day.month, day.day, tzinfo=TZ) + dt.timedelta(seconds=self.ri(10 * 3600, 16 * 3600))
            ts = [t0]
            for _ in range(n - 1):
                ts.append(ts[-1] + dt.timedelta(seconds=self.ri(60, 240)))
            return ts

        def lot_(scen, cust_, cat, pub, start, **kw):
            return self.new_lot(cust_, cat, pub, start, scen, scen=scen, **kw)

        # V1: сговор пары фирм с «откатом» через субподряд и ростом цены после подписания
        c = nextc()
        addr = self.address(c["region"])
        a = firm("V1A", c["region"], okved="41.20", address=addr)
        b = firm("V1B", c["region"], okved="43.39", address=addr)
        author = self.author_name()
        self.v1 = []
        for i, pub in enumerate([D(2025, 3, 10), D(2025, 7, 7), D(2025, 11, 3), D(2026, 3, 2)]):
            cc = c if i % 2 == 0 else nextc()
            lot = lot_("V1", cc, "Капитальный ремонт", pub, self.ri(300, 600) * 1_000_000, wd=self.ri(13, 18))
            self.set_bids(lot, [a, b], a, disc=self.u(0.02, 0.04), cover=(0.01, 0.03), times=tms(lot, 2))
            lot["docs_shared"] = dict(author=author, base=self.simhash())
            amends = [(60, 1.15, None, "dopolnitelnye raboty")]
            if i % 2:
                amends.append((110, None, 75, "prodlenie sroka iz-za pogodnyh usloviy"))
            lot["plan"] = dict(amends=amends, sub=(b, 0.30, 14), contacts=[(a, b)] if i >= 1 else [],
                               case="CASE-0010")
            self.v1.append(lot)

        # V2: директор победителя в комиссии, короткий срок, заточенные требования, завышенная цена
        c = nextc()
        w = firm("V2W", c["region"], okved="41.20")
        lo = firm("V2L", c["region"], okved="41.20")
        self.v2 = []
        for i, pub in enumerate([D(2025, 4, 7), D(2025, 11, 17), D(2026, 6, 8)]):
            lot = lot_("V2", c, "Текущий ремонт", pub, self.ri(250, 450) * 1_000_000, wd=7, b4_factor=1.8)
            self.set_bids(lot, [w, lo], w, disc=self.u(0.02, 0.04), cover=(0.02, 0.05))
            lot["insider"] = self.firms[w]["people"]["director"][-1]
            lot["tailored"] = i % 5
            self.v2.append(lot)

        # V3: фирмы-однодневки (новая, чужой ОКЭД, налоговый список, нет отчётности)
        x = firm("V3X", "Джизакская область", okved="41.20")
        y = firm("V3Y", "Джизакская область", okved="41.20")
        self.v3 = []
        for i, pub in enumerate([D(2025, 9, 8), D(2026, 1, 12), D(2026, 4, 6), D(2026, 7, 6)]):
            c = nextc()
            start = self.ri(400, 900) * 1_000_000
            cat = "Новое строительство" if i % 2 == 0 else "Благоустройство"
            lot = lot_("V3", c, cat, pub, start, wd=8 if i < 2 else self.ri(13, 16))
            reg = lot["award"] - dt.timedelta(days=self.ri(70, 150))
            cap = (start * 6 // 10 // 1_000_000) * 1_000_000 if i % 2 == 0 else 15_000_000
            s = firm(f"V3S{i + 1}", c["region"], reg=reg, capital=cap, okved="46.73")
            self.v_nofin.add(s)
            self.set_bids(lot, [s, x] + ([y] if i % 2 == 0 else []), s, disc=self.u(0.06, 0.09))
            self.tax.append(dict(stir=s, **{"from": reg + dt.timedelta(days=self.ri(20, 50)), "to": None}))
            self.v3.append(lot)

        # V4: стартовая цена выше рынка и «ползучий» рост цены договора
        c = nextc()
        a4 = firm("V4A", c["region"], okved="41.20")
        b4 = firm("V4B", c["region"], okved="41.20")
        c4 = firm("V4C", c["region"], okved="43.39")
        self.v4 = []
        for i, pub in enumerate([D(2025, 5, 12), D(2025, 9, 15), D(2026, 1, 19), D(2026, 4, 20)]):
            lot = lot_("V4", nextc(), "Капитальный ремонт", pub, self.ri(500, 900) * 1_000_000,
                       wd=self.ri(14, 20), b4_factor=1.75)
            self.set_bids(lot, [a4, b4, c4], a4, disc=self.u(0.01, 0.03))
            lot["plan"] = dict(amends=[(45, 1.05, None, "udorozhanie materialov"),
                                       (95, 1.13 + 0.01 * i, None, "izmenenie proektnoy dokumentatsii")],
                               sub=(c4, 0.25, 20) if i == 3 else None)
            self.v4.append(lot)

        # V5: постоянный победитель у отдельного заказчика
        kv = self.make_customer("Сурхандарьинская область", names_used)
        self.customers.append(kv)
        self.cust_staff[kv["stir"]] = [self.fake_pinfl() for _ in range(8)]
        w5 = firm("V5W", kv["region"], okved="41.20")
        l5 = firm("V5L", kv["region"], okved="41.20")
        m5 = firm("V5M", kv["region"], okved="43.39")
        self.v5 = []
        for i in range(7):
            pub = D(2025, 6, 2) + dt.timedelta(days=45 * i)
            small = i == 2
            lot = lot_("V5", kv, "Капитальный ремонт" if i % 2 else "Текущий ремонт", pub,
                       (self.ri(80, 100) if small else self.ri(350, 600)) * 1_000_000, wd=self.ri(13, 20))
            self.set_bids(lot, [w5, l5, m5], l5 if small else w5, disc=self.u(0.03, 0.08))
            self.v5.append(lot)

        # V7: отбор с нереальным сроком, общий IP, заявки с разницей в минуты
        c = nextc()
        a7 = firm("V7A", c["region"], okved="43.39")
        b7 = firm("V7B", c["region"], okved="41.20")
        ip7 = self.fake_ip()
        self.v7 = []
        for i, pub in enumerate([D(2025, 8, 4), D(2025, 12, 8), D(2026, 5, 4)]):
            lot = lot_("V7", c if i != 1 else nextc(), "Текущий ремонт", pub, self.ri(120, 260) * 1_000_000,
                       method="selection", wd=3)
            win = a7 if i % 2 == 0 else b7
            self.set_bids(lot, [a7, b7], win, disc=self.u(0.01, 0.03), cover=(0.005, 0.02), times=tms(lot, 2),
                          ips=[ip7, ip7])
            self.v7.append(lot)

        # V8: «всё сразу» — общий учредитель, общий телефон, одинаковые документы, заточка, завышение
        c = nextc()
        founder = self.fake_pinfl()
        a8 = firm("V8A", c["region"], okved="41.20", persons=False)
        b8 = firm("V8B", c["region"], okved="43.39", persons=False)
        self.add_persons(self.firms[a8], founders=[(founder, 70), (self.fake_pinfl(), 30)])
        self.add_persons(self.firms[b8], founders=[(founder, 100)])
        self.firms[b8]["phone"] = self.firms[a8]["phone"]
        author8 = self.author_name()
        self.v8 = []
        for i, pub in enumerate([D(2025, 6, 16), D(2026, 1, 19), D(2026, 7, 13)]):
            lot = lot_("V8", c if i != 1 else nextc(), "Благоустройство", pub, self.ri(200, 400) * 1_000_000,
                       wd=8, b4_factor=1.8)
            win = a8 if i % 2 == 0 else b8
            self.set_bids(lot, [a8, b8], win, disc=self.u(0.01, 0.03), cover=(0.005, 0.02), times=tms(lot, 2))
            lot["docs_shared"] = dict(author=author8, base=self.simhash())
            lot["tailored"] = 3 + i % 2
            lot["plan"] = dict(amends=[], sub=None, contacts=[(a8, b8)], case="CASE-0011")
            self.v8.append(lot)

        # V9: перегруз и чужой вид деятельности (дороги у фирмы отделочных работ)
        c = nextc()
        f9 = firm("V9", c["region"], okved="43.39")
        l9 = firm("V9L", c["region"], okved="42.11")
        self.v9 = []
        for pub in [D(2026, 2, 2), D(2026, 4, 6), D(2026, 6, 1)]:
            lot = lot_("V9", nextc(), "Дороги", pub, self.ri(600, 800) * 1_000_000, wd=self.ri(13, 18))
            self.set_bids(lot, [f9, l9], f9, disc=self.u(0.03, 0.06))
            self.v9.append(lot)
        self.tax.append(dict(stir=f9, **{"from": D(2026, 6, 1), "to": None}))

    def make_customer(self, region, used):
        while True:
            n = f"{REGION_UZ[region][0]} «{self.pick(CUST_NAMES)}» YAGONA BUYURTMACHI XIZMATI"
            if n not in used:
                used.add(n)
                break
        return dict(stir=self.new_stir(8), name=n, region=region, weight=self.u(0.5, 1.5))

    def fix_d5(self):
        """Фон не должен давать D5 случайно: уменьшаем цену крупного фонового лота-доминанта."""
        for _ in range(400):
            bad = [l for l in self.lots if l["tag"] == "BG" and self.d5(l)]
            bad += [l for l in self.lots if l["tag"] in ("S2", "S3", "S4", "S6", "T1", "T2", "T3", "T4", "T6")
                    and self.d5(l)]
            bad += [l for l in getattr(self, "s5_setup", []) if self.d5(l)]
            if not bad:
                return
            l = bad[0]
            a = l["award"]
            mine = [x for x in self.lots if x["cust"] == l["cust"] and a - dt.timedelta(days=365) < x["award"] <= a
                    and x["winner"] == l["winner"] and x["tag"] == "BG"]
            if not mine:
                raise RuntimeError(f"D5 не убирается для лота {l['uid']} ({l['tag']})")
            self.scale_lot(max(mine, key=lambda x: x["wprice"]), 0.5)
        raise RuntimeError("fix_d5 не сошёлся")

    # ---------- договоры, допсоглашения, субподряды ----------
    def make_contracts(self):
        self.contracts, self.amends, self.subs = [], [], []
        for l in self.lots:
            signed = boff(l["award"], self.ri(2, 8))
            months = 3 if l["wprice"] < 2e8 else (6 if l["wprice"] < 1e9 else 10)
            deadline = signed + dt.timedelta(days=months * 30 + self.ri(-10, 20))
            c = dict(id=l["cid"], lot=l, stir=l["winner"], signed=signed, price=l["wprice"], deadline=deadline,
                     amends=[], status=None, end=None, paid=0)
            if l is self.s6a:
                c["deadline"] = signed + dt.timedelta(days=90)
            if l in self.s5_setup:
                c["deadline"] = D(2027, 3, 31)
            if l is self.s4:
                p = c["price"]
                c["deadline"] = signed + dt.timedelta(days=240)
                c["amends"] = [(D(2025, 12, 11), int(round(p * 1.06 / 1000) * 1000), None, "dopolnitelnye raboty"),
                               (D(2026, 3, 18), int(round(p * 1.12 / 1000) * 1000), c["deadline"] + dt.timedelta(days=92),
                                "izmenenie proektnoy dokumentatsii"),
                               (D(2026, 5, 20), int(round(p * 1.18 / 1000) * 1000), None, "udorozhanie materialov")]
                self.subs.append(dict(cid=c["id"], stir=self.ids["S4L"], sum=int(round(p * 0.35 / 1000) * 1000),
                                      date=signed + dt.timedelta(days=14)))
            elif l is self.t3:
                c["amends"] = [(signed + dt.timedelta(days=75), int(round(c["price"] * 1.06 / 1000) * 1000), None,
                                "uvelichenie obema rabot")]
            elif l.get("plan"):
                p = c["price"]
                for days, f, ext, why in l["plan"]["amends"]:
                    c["amends"].append((signed + dt.timedelta(days=days), int(round(p * f / 1000) * 1000) if f else None,
                                        c["deadline"] + dt.timedelta(days=ext) if ext else None, why))
                sub = l["plan"].get("sub")
                if sub:
                    self.subs.append(dict(cid=c["id"], stir=sub[0], sum=int(round(p * sub[1] / 1000) * 1000),
                                          date=signed + dt.timedelta(days=sub[2])))
            elif l["tag"] == "BG":
                self.random_amend(c)
                if self.rng.random() < 0.10 and (SNAPSHOT - signed).days > 20:
                    others = [s for s in self.pool(l) if s not in [b["stir"] for b in l["bids"]]]
                    self.subs.append(dict(cid=c["id"], stir=self.pick(others),
                                          sum=int(round(c["price"] * self.u(0.1, 0.3) / 1000) * 1000),
                                          date=signed + dt.timedelta(days=self.ri(5, 20))))
            final_dl = max([c["deadline"]] + [a[2] for a in c["amends"] if a[2]])
            final_price = ([a[1] for a in c["amends"] if a[1]] or [c["price"]])[-1]
            if l is self.s6a:
                c["status"], c["end"], c["paid"] = "completed", c["deadline"] - dt.timedelta(days=5), final_price
            elif final_dl < SNAPSHOT - dt.timedelta(days=20) and l not in self.s5_setup:
                if not l["designed"] and self.rng.random() < 0.01:
                    end = signed + (final_dl - signed) * self.u(0.3, 0.7)
                    c["status"], c["end"] = "terminated", end
                    c["paid"] = int(round(final_price * self.u(0.2, 0.5) / 1000) * 1000)
                else:
                    end = min(final_dl + dt.timedelta(days=self.ri(-15, 15)), SNAPSHOT - dt.timedelta(days=1))
                    c["status"], c["end"], c["paid"] = "completed", end, final_price
            else:
                c["status"] = "active"
                if l in self.s5_setup:
                    prog = 0.30
                else:
                    prog = max(0.0, min(0.95, (SNAPSHOT - signed).days / max(1, (final_dl - signed).days)))
                    prog *= self.u(0.6, 1.0)
                c["paid"] = int(round(final_price * prog / 1000) * 1000)
            self.contracts.append(c)
            l["contract"] = c

    def random_amend(self, c):
        signed, dl = c["signed"], c["deadline"]
        latest = min(dl, SNAPSHOT - dt.timedelta(days=5))
        if (latest - signed).days < 40 or self.rng.random() >= 0.25:
            return
        def day(lo=30):
            return signed + dt.timedelta(days=self.ri(lo, max(lo, (latest - signed).days)))
        r = self.rng.random()
        p = c["price"]
        if r < 0.02:      # рост цены >10%
            c["amends"] = [(day(), int(round(p * self.u(1.12, 1.25) / 1000) * 1000), None, "dopolnitelnye raboty")]
        elif r < 0.75:    # одно допсоглашение, цена до +9.5%
            c["amends"] = [(day(), int(round(p * self.u(1.01, 1.095) / 1000) * 1000), None,
                            self.pick(AMEND_REASONS[:4]))]
        elif r < 0.88:    # продление срока
            c["amends"] = [(day(), None, dl + dt.timedelta(days=self.ri(30, 90)), "prodlenie sroka iz-za pogodnyh usloviy")]
        else:             # два допсоглашения
            d1 = day()
            d2 = min(d1 + dt.timedelta(days=self.ri(20, 60)), SNAPSHOT - dt.timedelta(days=1))
            p1 = int(round(p * self.u(1.01, 1.05) / 1000) * 1000)
            c["amends"] = [(d1, p1, None, self.pick(AMEND_REASONS[:4])),
                           (d2, int(round(p1 * self.u(1.0, 1.04) / 1000) * 1000), None, self.pick(AMEND_REASONS[:4]))]

    def load(self, stir, award, new_price):
        tot = new_price
        for c in self.contracts:
            if c["stir"] == stir and c["signed"] < award and (c["end"] is None or c["end"] > award):
                tot += max(0, c["price"] - c["paid"])
        return tot

    # ---------- финансы ----------
    def make_financials(self):
        self.fin = []
        wins = {}
        for l in self.lots:
            wins.setdefault(l["winner"], []).append(l)
        for s in self.firm_order:
            f = self.firms[s]
            if s == self.ids["S3"] or s in self.v_nofin:
                continue  # однодневка: отчётности нет
            if s == self.v["V9"]:
                self.fin.append(self.fin_row(s, 2024, 400_000_000, 9, 60_000_000, 0))
                self.fin.append(self.fin_row(s, 2025, 350_000_000, 8, 55_000_000, 0))
                continue
            if s == self.ids["F5"]:
                self.fin.append(self.fin_row(s, 2024, 12_000_000_000, 140, 3_100_000_000, 0))
                self.fin.append(self.fin_row(s, 2025, 2_000_000_000, 24, 2_600_000_000, 0))
                continue
            if s == self.ids["Q"]:
                self.fin.append(self.fin_row(s, 2025, 0, 4, 0, 900_000_000))
                continue
            if s == self.ids["T4F"]:
                self.fin.append(self.fin_row(s, 2025, 150_000_000, 6, 30_000_000, 0))
                continue
            base = math.exp(self.rng.normal(math.log(2.5e9), 0.8))
            for y in (2024, 2025):
                if f["reg"].year > y or (f["liq"] and f["liq"].year <= y):
                    continue
                need = max([self.load(s, l["award"], l["wprice"]) for l in wins.get(s, []) if l["award"].year == y + 1]
                           or [0])
                rev = max(base * self.u(0.85, 1.25), need * self.u(1.4, 2.2))
                rev = int(round(rev / 1e6) * 1e6)
                emp = max(3, int(round(rev / self.u(70e6, 140e6))))
                fa = int(round(rev * self.u(0.1, 0.45) / 1e6) * 1e6)
                extra = int(round(rev * self.u(0.1, 0.3) / 1e6) * 1e6) if self.rng.random() < 0.15 else 0
                self.fin.append(self.fin_row(s, y, rev, emp, fa, extra))

    @staticmethod
    def fin_row(s, y, rev, emp, fa, extra):
        return dict(company_stir=s, year=y, revenue_uzs=rev, employees=emp, fixed_assets_uzs=fa,
                    extra_financing_uzs=extra)

    # ---------- дела, запросы оператору, решения ----------
    def make_cases(self):
        ids = self.ids
        req_n = [0]

        def req(case, lot, a, b, calls, msgs, basis):
            req_n[0] += 1
            self.contacts.append(dict(request_id=f"REQ-2026-{req_n[0]:04d}", case_id=case, legal_basis=basis,
                                      stir_a=a, stir_b=b, period_from=lot["pub"] - dt.timedelta(days=30),
                                      period_to=lot["award"] + dt.timedelta(days=30), n_calls=calls,
                                      n_messages=msgs, source="SYNTHETIC_OPERATOR"))
        for lot in self.s1[-3:]:
            for a, b in [(ids["S1A"], ids["S1B"]), (ids["S1A"], ids["S1C"]), (ids["S1B"], ids["S1C"])]:
                req("CASE-0002", lot, a, b, self.ri(8, 19), self.ri(12, 30), "Sud ruxsatnomasi №12/2026 (DEMO)")
        pairs = []
        for lot in self.t5:
            st = [b["stir"] for b in lot["bids"] if not b["disq"]]
            pairs += [(lot, st[0], st[1]), (lot, st[1], st[2])]
        for (lot, a, b), (calls, msgs) in zip(pairs, [(0, 0), (1, 0), (1, 1), (0, 2)]):
            req("CASE-0008", lot, a, b, calls, msgs, "Sud ruxsatnomasi №19/2026 (DEMO)")

        for lot in self.lots:
            plan = lot.get("plan") or {}
            for a, b in plan.get("contacts", []):
                req(plan["case"], lot, a, b, self.ri(6, 14), self.ri(8, 25), "Sud ruxsatnomasi №27/2026 (DEMO)")
        self.decisions.append(dict(case_id="CASE-0012", tender=self.v2[0], stir=self.v["V2W"], decision="confirmed",
                                   date=D(2025, 8, 20), basis="Qo‘mita qarori №58 (DEMO)"))

        last_s1 = self.s1[-1]
        for s in (ids["S1A"], ids["S1B"], ids["S1C"]):
            self.decisions.append(dict(case_id="CASE-0002", tender=last_s1, stir=s, decision="confirmed",
                                       date=D(2026, 11, 20), basis="Qo‘mita qarori №118 (DEMO)"))
        self.decisions.append(dict(case_id="CASE-0003", tender=self.s2, stir=ids["S2W"], decision="confirmed",
                                   date=D(2026, 11, 24), basis="Qo‘mita qarori №121 (DEMO)"))
        self.decisions.append(dict(case_id="CASE-0004", tender=self.s3, stir=ids["S3"], decision="warning",
                                   date=D(2026, 10, 2), basis="Qo‘mita ogohlantirishi №37 (DEMO)"))
        self.decisions.append(dict(case_id="CASE-0006", tender=self.s4, stir=ids["S4W"], decision="confirmed",
                                   date=D(2026, 10, 20), basis="Qo‘mita qarori №109 (DEMO)"))
        self.decisions.append(dict(case_id="CASE-0007", tender=self.t1, stir=self.t1["winner"], decision="rejected",
                                   date=D(2025, 12, 1), basis="Qo‘mita xulosasi №71 (DEMO)"))
        lot = self.t5[0]
        self.decisions.append(dict(case_id="CASE-0008", tender=lot, stir=lot["winner"], decision="rejected",
                                   date=D(2026, 11, 26), basis="Qo‘mita xulosasi №124 (DEMO)"))

    # ---------- ключ ответов ----------
    def make_answer_key(self):
        ids = self.ids
        K = self.key

        def lvl1(fired, pts=None):
            pts = pts or {}
            if "C1" in fired:
                return "urgent"
            return level(sum(pts.get(f, W1[f]) for f in fired))

        def lvl2(fired):
            return level(sum(W2[f] for f in fired))

        def row(scen, et, eid, fired, not_fired, lev, note):
            K.append(dict(scenario_id=scen, entity_type=et, entity_id=eid, expected_fired=";".join(fired),
                          expected_not_fired=";".join(not_fired), expected_level=lev, note=note))

        for i, l in enumerate(self.s1):
            f = ["C1", "C2", "C6", "C7"] + (["D5"] if self.d5(l) else []) + (["D8"] if i >= 1 else [])
            row("S1", "tender", l["id"], f, [], lvl1(f), l["note"] + ("; D8=4" if i >= 1 else ""))
        for l in self.s1[-3:]:
            row("S1", "contract", l["cid"], ["C8"], [], lvl2(["C8"]), "20+ контактов между участниками (ответ оператора)")
        for s, n in [(ids["S1A"], "лидер картеля, общий учредитель с B, берёт крупные лоты"),
                     (ids["S1B"], "общий учредитель с A"), (ids["S1C"], "третий участник ротации")]:
            row("S1", "company", s, ["C1", "C2", "C6", "C7", "C8"], [], "urgent", n)

        f = ["C1", "A4", "A1", "A3"]
        row("S2", "tender", self.s2["id"], f, [], lvl1(f), "член комиссии = директор победителя; 6 рабочих дней")
        row("S2", "company", ids["S2W"], f, [], "urgent", "победитель, директор входит в комиссию заказчика")

        f = ["D1", "D2", "D7", "D4"]
        row("S3", "tender", self.s3["id"], f, [], lvl1(f, {"D1": 8}), "D1=8; фирме 4 мес., фонд 2 млрд при лоте 3 млрд, ОКЭД 46.73")
        row("S3", "company", ids["S3"], f, [], lvl1(f, {"D1": 8}), "однодневка, в налоговом списке с 2026-05-15")

        row("S4", "tender", self.s4["id"], ["B4"], [], lvl1(["B4"]), "старт в 1,7 раза выше рынка")
        f2 = ["C4", "B3", "B5"]
        row("S4", "contract", self.s4["cid"], f2, [], lvl2(f2), "3 допсоглашения, +18%, срок продлён; субподряд 35% проигравшему")
        row("S4", "company", ids["S4W"], ["B4"] + f2, [], lvl2(f2), "победитель с раздутой ценой")
        row("S4", "company", ids["S4L"], ["C4"], [], lvl2(f2), "проигравший, получил субподряд 35%")

        for l in self.s5_setup:
            row("S5", "tender", l["id"], [], [], "low", "договор, который создаёт нагрузку (активен до 2027-03-31)")
        f = ["D7", "D5"]
        row("S5", "tender", self.s5["id"], f, [], lvl1(f), "выручка 2025 = 2 млрд, активных договоров 5 на 9 млрд")
        row("S5", "company", ids["F5"], f, [], lvl1(f), "выручка упала с 12 до 2 млрд")

        f = ["C2", "C7"]
        row("S6", "tender", self.s6a["id"], f, [], lvl1(f), "лот 2025 г., по нему решение confirmed (CASE-0001)")
        f = ["D8", "D1"]
        row("S6", "tender", self.s6b["id"], f, [], lvl1(f, {"D8": 8, "D1": 4}), "D8=8 (наследование через директора); D1=4")
        row("S6", "company", ids["P"], ["C2", "C7"], [], "low", "ликвидирована 2025-09-30 после решения confirmed")
        row("S6", "company", ids["Q"], ["D8", "D1"], [], "low", "новая фирма с тем же директором")

        for l in self.s7:
            f = ["D5"] if self.d5(l) else []
            row("S7", "tender", l["id"], f, [], lvl1(f), "лот постоянного победителя у заказчика")
        row("S7", "company", ids["W"], ["D5"], [], "low", "≈80% закупок заказчика за последние 12 мес.")

        row("T1", "tender", self.t1["id"], [], SCORE1, "low", "4 фирмы в одном бизнес-центре, разные офисы")
        row("T2", "tender", self.t2["id"], [], SCORE1, "low", "две заявки в последний день с разницей 3 часа")
        row("T3", "contract", self.t3["cid"], [], SCORE2, "low", "одно допсоглашение +6%")
        row("T4", "tender", self.t4["id"], ["D1"], [x for x in SCORE1 if x != "D1"], "low",
            "D1=4; фирме 5 мес., лот 45 млн, фонд 10 млн")
        for l in self.t5:
            row("T5", "contract", l["cid"], [], SCORE2, "low", "пары участников с 0–2 контактами")
        row("T6", "tender", self.t6["id"], [], SCORE1, "low", "две одинаковые цены ровно на пределе скидки 5%")

        # витрина V1–V9
        def vrow(scen, l, f, note, pts=None):
            f = f + (["D5"] if self.d5(l) and "D5" not in f else [])
            row(scen, "tender", l["id"], f, [], lvl1(f, pts), note)

        def crow(scen, l, f, note):
            row(scen, "contract", l["cid"], f, [], lvl2(f), note)
        for i, l in enumerate(self.v1):
            vrow("V1", l, ["A1", "C2", "C6", "C7"] + (["D8"] if i else []), "пара с общим адресом, лот %d из 4" % (i + 1))
            crow("V1", l, ["B3", "C4"] + (["C8"] if i else []) + (["B5"] if i % 2 else []),
                 "+15% после подписания, субподряд 30% проигравшему")
        for i, l in enumerate(self.v2):
            vrow("V2", l, ["C1", "A1", "A3", "A4", "B4"] + (["D8"] if i else []),
                 "директор победителя в комиссии; 7 рабочих дней" + ("; D8=8" if i else ""), {"D8": 8})
        for i, l in enumerate(self.v3):
            f = ["D1", "D2", "D4", "D7"] + (["A1"] if i % 2 else []) + (["A3"] if i < 2 else [])
            d1 = 8 if i % 2 == 0 else 4
            vrow("V3", l, f, f"однодневка, ОКЭД 46.73, налоговый список; D1={d1}", {"D1": d1})
        for i, l in enumerate(self.v4):
            vrow("V4", l, ["B4"], "старт в 1,75 раза выше рынка")
            crow("V4", l, ["B3", "B5"] + (["C4"] if i == 3 else []), "два допсоглашения, рост цены >10%")
        for l in self.v5:
            vrow("V5", l, [], "постоянный победитель у заказчика")
        for i, l in enumerate(self.v7):
            vrow("V7", l, ["A1", "A3", "C2", "C7"] + (["D8"] if i else []), "отбор за 3 рабочих дня, общий IP")
        for i, l in enumerate(self.v8):
            vrow("V8", l, ["C1", "C2", "C6", "C7", "A1", "A3", "A4", "B4"] + (["D8"] if i else []),
                 "общий учредитель и телефон" + ("; D8=8" if i else ""), {"D8": 8})
            crow("V8", l, ["C8"], "контакты участников по ответу оператора")
        for i, l in enumerate(self.v9):
            vrow("V9", l, ["A1", "D2", "D7"] + (["D4"] if i == 2 else []), "выручка 350 млн при лотах 600–800 млн")

        for l in self.req_lots:
            if l["tailored"] is not None:
                row("BG", "tender", l["id"], ["A4"], [], "low", "заточенные требования, фон")
            else:
                row("BG", "tender", l["id"], [], ["A4"], "low", "нормальные требования, фон")

    # ---------- выгрузка ----------
    def write(self, out):
        out = Path(out)
        out.mkdir(parents=True, exist_ok=True)
        F = self.firms

        def w(name, cols, rows):
            with open(out / name, "w", encoding="utf-8", newline="") as fh:
                wr = csv.writer(fh, lineterminator="\n")
                wr.writerow(cols + ["is_synthetic"])
                for r in rows:
                    wr.writerow([fmt(r[c]) for c in cols] + ["true"])

        w("companies.csv", ["company_stir", "company_name", "registration_date", "charter_capital_uzs", "okved",
                            "region", "address", "phone_hash", "email_hash", "status", "liquidated_date"],
          [dict(company_stir=s, company_name=F[s]["name"], registration_date=F[s]["reg"],
                charter_capital_uzs=F[s]["capital"], okved=F[s]["okved"], region=F[s]["region"],
                address=F[s]["address"], phone_hash=F[s]["phone"], email_hash=F[s]["email"],
                status=F[s]["status"], liquidated_date=F[s]["liq"]) for s in sorted(F)])
        w("company_persons.csv", ["company_stir", "person_hash", "role", "share_pct", "date_from", "date_to"],
          sorted(self.persons, key=lambda r: (r["company_stir"], r["role"], r["date_from"], r["person_hash"])))
        w("customers.csv", ["customer_stir", "customer_name", "region"],
          [dict(customer_stir=c["stir"], customer_name=c["name"], region=c["region"])
           for c in sorted(self.customers, key=lambda c: c["stir"])])
        L = self.lots
        w("tenders.csv", ["tender_id", "title", "customer_stir", "region", "category", "method", "published_date",
                          "bid_deadline", "award_date", "starting_price_uzs", "winner_stir", "winning_price_uzs",
                          "portal_bidders", "unit", "volume"],
          [dict(tender_id=l["id"], title=l["title"], customer_stir=l["cust"], region=l["region"],
                category=l["category"], method=l["method"], published_date=l["pub"], bid_deadline=l["deadline"],
                award_date=l["award"], starting_price_uzs=l["start"], winner_stir=l["winner"],
                winning_price_uzs=l["wprice"], portal_bidders=sum(1 for b in l["bids"] if not b["disq"]),
                unit=l["unit"], volume=(f"{l['volume']:.3f}" if l["unit"] == "km" else l["volume"])) for l in L])
        bids, docs, comm = [], [], []
        for l in L:
            for b in sorted(l["bids"], key=lambda b: b["ts"]):
                bids.append(dict(tender_id=l["id"], company_stir=b["stir"], bid_price_uzs=b["price"],
                                 submitted_at=b["ts"], ip_hash=b["ip"], device_hash=b["dev"], ecp_cert_hash=b["ecp"],
                                 is_winner=b["win"], is_reserve=b["reserve"], is_disqualified=b["disq"]))
                sh = l["docs_shared"]
                for kind, ext, soft in [("smeta", "xlsx", ["Microsoft Excel 16.0", "LibreOffice Calc 7.6", "WPS Spreadsheets 11.2"]),
                                        ("texnik_taklif", "docx", ["Microsoft Word 16.0", "LibreOffice Writer 7.6", "WPS Writer 11.2"])]:
                    created = b["ts"] - dt.timedelta(seconds=self.ri(3600, 48 * 3600))
                    if sh:
                        base = int(sh["base"], 16) ^ (1 << (hash_bit(kind) % 64))
                        flips = self.rng.choice(64, size=self.ri(0, 1), replace=False)
                        for fl in flips:
                            base ^= 1 << int(fl)
                        simh, author, sw = f"{base:016x}", sh["author"], soft[0]
                    else:
                        simh, author, sw = self.simhash(), F[b["stir"]]["author"], self.pick(soft)
                    docs.append(dict(tender_id=l["id"], company_stir=b["stir"], file_name=f"{kind}_{l['id']}.{ext}",
                                     file_author=author, software=sw, created_at=created, text_simhash=simh))
            staff = self.cust_staff[l["cust"]]
            n = self.ri(3, 5)
            idx = self.rng.choice(len(staff), size=n, replace=False)
            members = [staff[int(i)] for i in idx]
            if l.get("insider"):
                members[-1] = l["insider"]
            for j, m in enumerate(members):
                comm.append(dict(tender_id=l["id"], member_hash=m,
                                 role="chair" if j == 0 else ("secretary" if j == 1 else "member")))
        w("bids.csv", ["tender_id", "company_stir", "bid_price_uzs", "submitted_at", "ip_hash", "device_hash",
                       "ecp_cert_hash", "is_winner", "is_reserve", "is_disqualified"], bids)
        w("commission_members.csv", ["tender_id", "member_hash", "role"], comm)
        w("bid_documents.csv", ["tender_id", "company_stir", "file_name", "file_author", "software", "created_at",
                                "text_simhash"], docs)
        reqs = []
        for l in sorted([x for x in L if x.get("tailored") is not None or x in self.req_lots], key=lambda x: x["id"]):
            text, reason = requirements_text(self, l)
            reqs.append(dict(tender_id=l["id"], requirements_text=text, is_tailored=l.get("tailored") is not None,
                             tailoring_reason=reason))
        w("requirements.csv", ["tender_id", "requirements_text", "is_tailored", "tailoring_reason"], reqs)
        mrows = []
        m = D(2025, 1, 1)
        while m <= D(2026, 11, 1):
            for c in CATEGORIES:
                for r in REGIONS:
                    mrows.append(dict(category=c, region=r, unit=UNIT[c], price_uzs_per_unit=self.market_price(c, r, m),
                                      date=m))
            m = add_months(m, 1)
        w("market_prices.csv", ["category", "region", "unit", "price_uzs_per_unit", "date"], mrows)
        w("okved_map.csv", ["category", "allowed_okved_prefix"],
          [dict(category=c, allowed_okved_prefix=p) for c in CATEGORIES for p in OKVED_MAP[c]])
        w("financials.csv", ["company_stir", "year", "revenue_uzs", "employees", "fixed_assets_uzs",
                             "extra_financing_uzs"], sorted(self.fin, key=lambda r: (r["company_stir"], r["year"])))
        w("tax_risk.csv", ["company_stir", "listed_from", "listed_to"],
          [dict(company_stir=t["stir"], listed_from=t["from"], listed_to=t["to"])
           for t in sorted(self.tax, key=lambda t: (t["stir"], t["from"]))])
        w("contracts.csv", ["contract_id", "tender_id", "winner_stir", "signed_date", "price_uzs", "deadline",
                            "actual_end_date", "status", "paid_uzs"],
          [dict(contract_id=c["id"], tender_id=c["lot"]["id"], winner_stir=c["stir"], signed_date=c["signed"],
                price_uzs=c["price"], deadline=c["deadline"], actual_end_date=c["end"], status=c["status"],
                paid_uzs=c["paid"]) for c in self.contracts])
        w("amendments.csv", ["contract_id", "amendment_no", "date", "new_price_uzs", "new_deadline", "reason"],
          [dict(contract_id=c["id"], amendment_no=i + 1, date=a[0], new_price_uzs=a[1], new_deadline=a[2],
                reason=a[3]) for c in self.contracts for i, a in enumerate(c["amends"])])
        w("subcontracts.csv", ["contract_id", "subcontractor_stir", "sum_uzs", "date"],
          [dict(contract_id=s["cid"], subcontractor_stir=s["stir"], sum_uzs=s["sum"], date=s["date"])
           for s in sorted(self.subs, key=lambda s: s["cid"])])
        w("contacts.csv", ["request_id", "case_id", "legal_basis", "stir_a", "stir_b", "period_from", "period_to",
                           "n_calls", "n_messages", "source"], self.contacts)
        w("inspector_decisions.csv", ["case_id", "tender_id", "company_stir", "decision", "decision_date", "basis"],
          [dict(case_id=d["case_id"], tender_id=d["tender"]["id"], company_stir=d["stir"], decision=d["decision"],
                decision_date=d["date"], basis=d["basis"]) for d in self.decisions])
        w("answer_key.csv", ["scenario_id", "entity_type", "entity_id", "expected_fired", "expected_not_fired",
                             "expected_level", "note"], self.key)


def hash_bit(s):
    return int(hashlib.sha256(s.encode()).hexdigest()[:4], 16)


def level(score):
    return "low" if score < 25 else ("medium" if score < 50 else "high")


def fmt(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, dt.datetime):
        return v.isoformat()
    if isinstance(v, dt.date):
        return v.isoformat()
    return str(v)


# ---------- тексты технических требований (A4) ----------
TAILOR = [
    ("Для выполнения работ участник обязан иметь в собственности строительную технику марки «{brand}» "
     "(модель строго указана в дефектном акте); предложение иной техники или аналога не рассматривается.",
     "конкретная марка техники без «или аналог»"),
    ("Участник должен иметь действующую лицензию на работы с источниками ионизирующего излучения, а также "
     "лицензию на проведение взрывных работ.",
     "редкая лицензия, не нужная для этих работ"),
    ("Обязателен опыт выполнения ровно таких же работ на объекте «{obj}» по заказу этого же заказчика в 2025 году, "
     "подтверждённый актом приёмки.",
     "опыт на конкретном объекте у этого же заказчика"),
    ("Мобилизация техники и персонала на объект — не позднее 2 (двух) календарных дней с даты подписания договора; "
     "при нарушении срока договор расторгается в одностороннем порядке.",
     "нереальный срок мобилизации (2 дня)"),
    ("Участник обязан иметь собственный офис, зарегистрированный не менее 3 лет в {district}, на расстоянии не более "
     "500 м от объекта.",
     "требование офиса в конкретном районе"),
]
REQ_BLOCKS = [
    "Предмет закупки: {title}. Объём работ: {vol} {unit} согласно проектно-сметной документации, утверждённой заказчиком.",
    "К участию допускаются юридические лица, зарегистрированные в Республике Узбекистан, имеющие вид деятельности, "
    "соответствующий предмету закупки, и не находящиеся в стадии ликвидации или банкротства.",
    "Участник должен подтвердить опыт выполнения аналогичных по характеру работ за последние три года на сумму не "
    "менее {exp} сумов (договоры и акты приёмки), при этом аналогичными считаются работы любого заказчика.",
    "Квалификация персонала: ответственный производитель работ с высшим строительным образованием и стажем не менее "
    "пяти лет; инженер по технике безопасности; рабочие необходимых специальностей в количестве, достаточном для "
    "соблюдения графика.",
    "Материально-техническая база: участник предоставляет перечень техники и оборудования, находящихся в "
    "собственности или в аренде; допускается привлечение техники по договору аренды, марка и модель не "
    "ограничиваются, предлагается техника с характеристиками не ниже указанных в смете или аналог.",
    "Срок выполнения работ: {months} месяцев с даты подписания договора. Мобилизация на объект — в течение 10 рабочих "
    "дней после подписания договора и получения аванса.",
    "Гарантийный срок на выполненные работы — не менее 24 месяцев с даты подписания акта приёмки. Применяемые "
    "материалы должны иметь сертификаты соответствия национальным стандартам.",
    "Участник предоставляет банковскую гарантию исполнения договора в размере 5 процентов от цены договора либо "
    "вносит обеспечение на счёт заказчика.",
    "Оплата производится поэтапно по фактически выполненным объёмам на основании актов выполненных работ; аванс — "
    "не более 30 процентов от цены договора.",
    "Работы выполняются без прекращения функционирования объекта, с соблюдением санитарных норм и требований "
    "пожарной безопасности; участник согласует график работ с заказчиком.",
    "Документы заявки подаются в электронном виде через площадку, подписываются электронной цифровой подписью "
    "руководителя участника. Неполный комплект документов является основанием для отклонения заявки.",
]
BRANDS = ["Putzmeister M 38-5", "Liebherr LTM 1050-3.1", "Vögele SUPER 1800-3i"]
DISTRICTS = ["Мирабадском районе", "центральной части города", "махалле «Гулобод»"]


def requirements_text(g, lot):
    vol = lot["volume"] if lot["unit"] == "m2" else f"{lot['volume']:.3f}"
    unit = "м²" if lot["unit"] == "m2" else "км"
    months = 3 if lot["wprice"] < 2e8 else (6 if lot["wprice"] < 1e9 else 10)
    blocks = [REQ_BLOCKS[0].format(title=lot["title"], vol=vol, unit=unit), REQ_BLOCKS[1],
              REQ_BLOCKS[2].format(exp=f"{int(lot['start'] * 0.5 // 1_000_000) * 1_000_000:,}".replace(",", " "))]
    rest = REQ_BLOCKS[3:]
    pick = [rest[int(i)] for i in sorted(g.rng.choice(len(rest), size=g.ri(5, 7), replace=False))]
    blocks += [b.format(months=months) for b in pick]
    t = lot.get("tailored")
    reason = ""
    if t is not None:
        tmpl, reason = TAILOR[t]
        sent = tmpl.format(brand=g.pick(BRANDS), obj=g.pick(MFY) + " MFY guzari",
                           district=g.pick(DISTRICTS))
        if t == 0:
            blocks = [b for b in blocks if not b.startswith("Материально-техническая")]
        if t == 3:
            blocks = [b for b in blocks if not b.startswith("Срок выполнения")]
            blocks.append(f"Срок выполнения работ: {months} месяцев с даты подписания договора.")
        if t == 2:
            blocks = [b for b in blocks if not b.startswith("Участник должен подтвердить опыт")]
        blocks.insert(3, sent)
    text = " ".join(blocks)
    n = len(text.split())
    i = 0
    while n < 150:
        text += " " + rest[i % len(rest)].format(months=months)
        n = len(text.split())
        i += 1
    return text, reason


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[2] / "data" / "synthetic"))
    a = ap.parse_args()
    g = Gen(a.seed)
    g.build()
    g.write(a.out)
    print(f"OK: {len(g.lots)} лотов, {len(g.firms)} фирм, {len(g.customers)} заказчиков -> {a.out}")


if __name__ == "__main__":
    main()
