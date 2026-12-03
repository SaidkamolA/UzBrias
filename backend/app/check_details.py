"""Полные данные за одной проверкой лота: что именно нашли и из каких записей.

Карточка лота показывает короткую причину («27 раз созванивались»). Здесь — исходные записи за ней:
звонки и переписка пары фирм (ответ оператора, номер запроса, основание), файлы заявок с автором,
время подачи, допсоглашения, субподряды и т. д. Ответ двуязычный: подписи {"uz", "ru"}, значения уже
отформатированы. Используется API (`/tenders/{id}/checks/{check_id}`) и ИИ-инспектором (get_check_details).

Исходные таблицы есть у синтетического демо-набора (data/synthetic) и у выгрузки Комитета
(artifacts_committee/tables: тот же формат после bidrig.normalize). Для других источников
возвращается причина и показатели, которые сохранил пайплайн, с пометкой, что полных записей нет.
"""

from __future__ import annotations

import datetime as dt
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd

from bidrig import rules

from app import data as data_mod

L = dict[str, str]  # {"uz": ..., "ru": ...}


def _l(uz: str, ru: str) -> L:
    return {"uz": uz, "ru": ru}


# ------------------------------------------------------------------------------ исходные таблицы


@lru_cache(maxsize=1)
def _tables(path: str) -> dict[str, pd.DataFrame]:
    out = {}
    for name in ["tenders", "bids", "companies", "company_persons", "commission_members", "bid_documents",
                 "contracts", "amendments", "subcontracts", "contacts", "tax_risk", "requirements",
                 "market_prices", "okved_map"]:
        p = Path(path) / f"{name}.csv"
        if p.exists():
            out[name] = pd.read_csv(p, dtype=str, keep_default_na=False)
    return out


def _raw() -> dict[str, pd.DataFrame] | None:
    if data_mod.source() not in ("synthetic", "committee"):
        return None
    t = _tables(str(data_mod.data_dir()))
    return t if "tenders" in t and "bids" in t else None


# ------------------------------------------------------------------------------ форматирование


def _money(v: Any) -> str:
    try:
        return f"{float(v):,.0f}".replace(",", " ") + " so‘m"
    except (TypeError, ValueError):
        return "—"


def _int(v: Any) -> str:
    try:
        return f"{int(float(v)):,}".replace(",", " ")
    except (TypeError, ValueError):
        return "—"


def _date(v: Any) -> str:
    s = str(v or "").strip()
    return s[:10] if s else "—"


def _dtime(v: Any) -> str:
    s = str(v or "").strip()
    if not s:
        return "—"
    try:
        return dt.datetime.fromisoformat(s).strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        return s


def _short(h: Any) -> str:
    """Хэш (телефон, e-mail, IP, лицо) — первые 8 знаков: сравнивать можно, восстановить нельзя."""
    s = str(h or "").strip()
    return f"#{s[:8]}" if s else "—"


def _hl(v: Any, on: bool = True) -> dict:
    """Ячейка, которую выделить: именно она дала срабатывание."""
    return {"v": v, "hl": bool(on)}


def _table(title: L, cols: list[L], rows: list[list]) -> dict:
    return {"title": title, "cols": cols, "rows": rows}


# ------------------------------------------------------------------------------ контекст лота


class _Lot:
    def __init__(self, t: dict[str, pd.DataFrame], tid: str, name):
        self.t, self.tid, self._name = t, tid, name
        r = t["tenders"][t["tenders"].tender_id == tid]
        self.row = r.iloc[0].to_dict() if not r.empty else {}
        self.bids = t["bids"][t["bids"].tender_id == tid]
        self.firms = list(dict.fromkeys(self.bids.company_stir))
        self.winner = self.row.get("winner_stir", "")
        c = t.get("contracts")
        cr = c[c.tender_id == tid] if c is not None else pd.DataFrame()
        self.contract = cr.iloc[0].to_dict() if not cr.empty else {}

    def firm(self, stir: Any) -> str:
        s = str(stir or "")
        n = self._name(s)
        return f"{n} ({s})" if n and n != s else s

    def role(self, stir: str) -> L:
        b = self.bids[self.bids.company_stir == stir]
        if stir == self.winner:
            return _l("g‘olib", "победитель")
        if not b.empty and b.iloc[0].is_disqualified == "true":
            return _l("chetlatilgan", "отстранён")
        if not b.empty:
            return _l("yutqazgan ishtirokchi", "проигравший участник")
        return _l("lotda qatnashmagan", "не участвовал в лоте")

    def company(self, stir: Any) -> dict:
        c = self.t.get("companies")
        if c is None:
            return {}
        r = c[c.company_stir == str(stir)]
        return r.iloc[0].to_dict() if not r.empty else {}


# ------------------------------------------------------------------------------ проверки


def _a1(x: _Lot) -> dict:
    rows = [[x.firm(b["company_stir"]), _money(b["bid_price_uzs"]), _dtime(b["submitted_at"]), x.role(b["company_stir"])]
            for b in x.bids.sort_values("bid_price_uzs", key=lambda s: s.astype(float)).to_dict("records")]
    return {
        "facts": [
            {"k": _l("Portalda ishtirokchilar", "Участников на портале"), "v": _int(x.row.get("portal_bidders")), "hl": True},
            {"k": _l("Chegara", "Порог"), "v": f"≤ {rules.A1_MAX_BIDDERS}"},
            {"k": _l("Boshlang‘ich narx", "Стартовая цена"), "v": _money(x.row.get("starting_price_uzs"))},
        ],
        "tables": [_table(_l("Takliflar", "Заявки"),
                          [_l("Firma", "Фирма"), _l("Taklif", "Ставка"), _l("Topshirilgan", "Подана"), _l("Holat", "Статус")],
                          rows)],
    }


def _a3(x: _Lot) -> dict:
    pub, dl = x.row.get("published_date"), x.row.get("bid_deadline")
    wd = low = None
    try:
        wd = rules.working_days(dt.date.fromisoformat(pub), dt.date.fromisoformat(dl))
        low = rules.MIN_WORKING_DAYS.get(x.row.get("method"))
    except (TypeError, ValueError):
        pass
    return {"facts": [
        {"k": _l("Xarid usuli", "Способ закупки"), "v": x.row.get("method") or "—"},
        {"k": _l("E’lon qilingan", "Опубликован"), "v": _date(pub)},
        {"k": _l("Takliflar muddati", "Срок подачи заявок"), "v": _date(dl)},
        {"k": _l("Ish kunlari", "Рабочих дней"), "v": _int(wd), "hl": True},
        {"k": _l("Qonun bo‘yicha kamida", "Минимум по закону"), "v": _int(low)},
    ]}


def _c1(x: _Lot) -> dict:
    p = x.t.get("company_persons")
    if p is None:
        return {}
    com = x.t.get("commission_members")
    members = set(com[com.tender_id == x.tid].member_hash) if com is not None else set()
    people = p[p.company_stir.isin(x.firms) & p.role.isin(["founder", "director"])]
    firms_of = people.groupby("person_hash").company_stir.nunique().to_dict()
    rows = []
    for r in people.sort_values("company_stir").to_dict("records"):
        h = r["person_hash"]
        rows.append([x.firm(r["company_stir"]),
                     _l("ta’sischi", "учредитель") if r["role"] == "founder" else _l("rahbar", "директор"),
                     _hl(_short(h), firms_of.get(h, 0) > 1 or h in members),
                     f"{_date(r['date_from'])} — {_date(r['date_to']) if r['date_to'] else '…'}",
                     _hl(_l("ha", "да"), True) if h in members else _l("yo‘q", "нет")])
    return {"tables": [_table(_l("Ta’sischilar va rahbarlar", "Учредители и директора"),
                              [_l("Firma", "Фирма"), _l("Roli", "Роль"), _l("Shaxs (xesh)", "Лицо (хэш)"),
                               _l("Davr", "Период"), _l("Komissiya a’zosi", "Член комиссии")], rows)],
            "note": _l("Shaxslar xesh ko‘rinishida: bir xil xesh — bir xil shaxs.",
                       "Лица показаны хэшем: одинаковый хэш — один и тот же человек.")}


def _c2(x: _Lot) -> dict:
    ips = x.bids.groupby("company_stir").ip_hash.agg(lambda s: sorted({v for v in s if v})).to_dict()
    vals = {f: {**{k: x.company(f).get(c, "") for k, c in
                   (("phone", "phone_hash"), ("email", "email_hash"), ("address", "address"))}, "ip": ips.get(f, [])}
            for f in x.firms}
    count: dict[tuple, int] = {}
    for v in vals.values():
        for k in ("phone", "email", "address"):
            if v[k]:
                key = (k, v[k].strip().lower())
                count[key] = count.get(key, 0) + 1
        for ip in v["ip"]:
            count[("ip", ip)] = count.get(("ip", ip), 0) + 1

    def cell(k: str, shown: str, raw: str):
        return _hl(shown, count.get((k, raw.strip().lower()), 0) > 1) if raw else "—"

    rows = [[x.firm(f), cell("phone", _short(v["phone"]), v["phone"]), cell("email", _short(v["email"]), v["email"]),
             cell("address", v["address"], v["address"]),
             _hl(", ".join(_short(i) for i in v["ip"]) or "—", any(count.get(("ip", i), 0) > 1 for i in v["ip"]))]
            for f, v in vals.items()]
    return {"tables": [_table(_l("Ishtirokchilar rekvizitlari", "Реквизиты участников"),
                              [_l("Firma", "Фирма"), _l("Telefon", "Телефон"), _l("E-mail", "E-mail"),
                               _l("Manzil", "Адрес"), _l("IP (shu lotda)", "IP (в этом лоте)")], rows)],
            "note": _l("Telefon, e-mail va IP xesh ko‘rinishida. Ajratilgan kataklar bir nechta ishtirokchida bir xil.",
                       "Телефон, e-mail и IP показаны хэшем. Выделенные ячейки совпадают у нескольких участников.")}


def _c6(x: _Lot) -> dict:
    d = x.t.get("bid_documents")
    docs = d[d.tender_id == x.tid] if d is not None else pd.DataFrame()
    if docs.empty:
        return {}
    by_author = docs.groupby("file_author").company_stir.nunique().to_dict()
    rows = [[x.firm(r["company_stir"]), r["file_name"], _hl(r["file_author"], by_author.get(r["file_author"], 0) > 1),
             r["software"], _dtime(r["created_at"]), _short(r["text_simhash"])]
            for r in docs.sort_values(["company_stir", "created_at"]).to_dict("records")]
    return {"tables": [_table(_l("Taklif fayllari (metama’lumotlar)", "Файлы заявок (метаданные)"),
                              [_l("Firma", "Фирма"), _l("Fayl", "Файл"), _l("Muallif (kompyuter)", "Автор (компьютер)"),
                               _l("Dastur", "Программа"), _l("Yaratilgan", "Создан"), _l("Matn izi", "Отпечаток текста")],
                              rows)],
            "note": _l(f"Belgi fayl muallifi bir xil bo‘lsa yoki matn izlari {rules.C6_SIMHASH_BITS} bitdan kam farq "
                       "qilsa ishlaydi.",
                       f"Признак срабатывает, если у файлов один автор или отпечатки текста отличаются не более чем на "
                       f"{rules.C6_SIMHASH_BITS} бит.")}


def _c7(x: _Lot) -> dict:
    b = x.bids.assign(ts=pd.to_datetime(x.bids.submitted_at, errors="coerce", utc=True)).dropna(subset=["ts"])
    recs = b.sort_values("ts").to_dict("records")
    limit = rules.C7_MINUTES * 60
    gaps = [(recs[i]["ts"] - recs[i - 1]["ts"]).total_seconds() for i in range(1, len(recs))]
    rows = []
    for i, r in enumerate(recs):
        before = gaps[i - 1] if i else None
        close = (before is not None and before <= limit) or (i < len(gaps) and gaps[i] <= limit)
        rows.append([x.firm(r["company_stir"]), _hl(_dtime(r["submitted_at"]), close),
                     "—" if before is None else _hl(f"{before / 60:.1f}", before <= limit), _money(r["bid_price_uzs"])])
    return {"facts": [{"k": _l("Chegara", "Порог"), "v": f"≤ {rules.C7_MINUTES} min"}],
            "tables": [_table(_l("Takliflar topshirilgan vaqt bo‘yicha", "Заявки по времени подачи"),
                              [_l("Firma", "Фирма"), _l("Topshirilgan", "Подана"),
                               _l("Oldingisidan farq, daq.", "Разница с предыдущей, мин"), _l("Taklif", "Ставка")], rows)]}


def _b4(x: _Lot) -> dict:
    mp, r = x.t.get("market_prices"), x.row
    unit = None
    if mp is not None and r.get("published_date"):
        m = mp[(mp.category == r.get("category")) & (mp.region == r.get("region")) & (mp.unit == r.get("unit"))
               & (mp.date == r["published_date"][:7] + "-01")]
        unit = float(m.iloc[0].price_uzs_per_unit) if not m.empty else None
    market = unit * float(r.get("volume") or 0) if unit else None
    start = float(r.get("starting_price_uzs") or 0)
    return {"facts": [
        {"k": _l("Boshlang‘ich narx", "Стартовая цена"), "v": _money(start)},
        {"k": _l("Hajm", "Объём"), "v": f"{r.get('volume')} {r.get('unit')}"},
        {"k": _l("Bozor narxi (birlik)", "Рыночная цена за единицу"), "v": _money(unit)},
        {"k": _l("Bozor bo‘yicha jami", "По рынку всего"), "v": _money(market)},
        {"k": _l("Nisbat", "Отношение"), "v": f"{start / market:.2f}×" if market else "—", "hl": True},
        {"k": _l("Chegara", "Порог"), "v": f"≥ {rules.B4_MARKUP}×"},
    ]}


def _d1(x: _Lot) -> dict:
    c = x.company(x.winner)
    return {"facts": [
        {"k": _l("G‘olib", "Победитель"), "v": x.firm(x.winner)},
        {"k": _l("Ro‘yxatdan o‘tgan", "Зарегистрирована"), "v": _date(c.get("registration_date")), "hl": True},
        {"k": _l("G‘olib deb topilgan", "Дата победы"), "v": _date(x.row.get("award_date"))},
        {"k": _l("Ustav fondi", "Уставный фонд"), "v": _money(c.get("charter_capital_uzs"))},
        {"k": _l("Boshlang‘ich narx", "Стартовая цена"), "v": _money(x.row.get("starting_price_uzs"))},
    ]}


def _d2(x: _Lot) -> dict:
    om = x.t.get("okved_map")
    allowed = list(om[om.category == x.row.get("category")].allowed_okved_prefix) if om is not None else []
    return {"facts": [
        {"k": _l("G‘olib", "Победитель"), "v": x.firm(x.winner)},
        {"k": _l("Xarid toifasi", "Категория закупки"), "v": x.row.get("category") or "—"},
        {"k": _l("G‘olib IFUT kodi", "Код ОКЭД победителя"), "v": x.company(x.winner).get("okved") or "—", "hl": True},
        {"k": _l("Mos kodlar", "Подходящие коды"), "v": ", ".join(allowed) or "—"},
    ]}


def _d4(x: _Lot) -> dict:
    tr = x.t.get("tax_risk")
    recs = tr[tr.company_stir == x.winner].to_dict("records") if tr is not None else []
    rows = [[x.firm(r["company_stir"]), _date(r["listed_from"]), _date(r["listed_to"]) if r["listed_to"] else "…"]
            for r in recs]
    return {"facts": [{"k": _l("G‘olib deb topilgan", "Дата победы"), "v": _date(x.row.get("award_date"))}],
            "tables": [_table(_l("Soliq xavfi ro‘yxati", "Список налогового риска"),
                              [_l("Firma", "Фирма"), _l("Kiritilgan", "Внесена"), _l("Chiqarilgan", "Исключена")], rows)]}


def _d8(x: _Lot, score) -> dict:
    award = x.row.get("award_date") or ""
    try:
        day = dt.date.fromisoformat(award[:10])
    except ValueError:
        return {}
    since = (day - dt.timedelta(days=rules.D8_DAYS)).isoformat()
    lots = set(x.t["bids"][x.t["bids"].company_stir == x.winner].tender_id) - {x.tid}
    tn = x.t["tenders"]
    prior = tn[tn.tender_id.isin(lots) & (tn.award_date >= since) & (tn.award_date < award)].sort_values("award_date")
    rows = [[{"v": r["tender_id"], "link": f"/tenders/{r['tender_id']}"}, _date(r["award_date"]), r["title"],
             _l("ha", "да") if r["winner_stir"] == x.winner else _l("yo‘q", "нет"), score(r["tender_id"])]
            for r in prior.to_dict("records")]
    return {"facts": [{"k": _l("Firma", "Фирма"), "v": x.firm(x.winner)},
                      {"k": _l("Davr", "Период"), "v": f"{since} — {award[:10]}"}],
            "tables": [_table(_l("Firmaning oldingi tenderlari", "Прежние тендеры фирмы"),
                              [_l("Lot", "Лот"), _l("Sana", "Дата"), _l("Predmet", "Предмет"),
                               _l("Yutganmi", "Выиграла"), _l("Ball", "Балл")], rows)]}


_AM_COLS = [_l("№", "№"), _l("Sana", "Дата"), _l("Yangi summa", "Новая сумма"), _l("Yangi muddat", "Новый срок"),
            _l("Sabab", "Причина")]


def _amendments(x: _Lot) -> pd.DataFrame:
    a, cid = x.t.get("amendments"), x.contract.get("contract_id")
    if a is None or not cid:
        return pd.DataFrame()
    return a[a.contract_id == cid].sort_values("amendment_no", key=lambda s: s.astype(int))


def _amend_rows(x: _Lot) -> list[list]:
    return [[r["amendment_no"], _date(r["date"]), _money(r["new_price_uzs"]) if r["new_price_uzs"] else "—",
             _hl(_date(r["new_deadline"])) if r["new_deadline"] else "—", r["reason"] or "—"]
            for r in _amendments(x).to_dict("records")]


def _b3(x: _Lot) -> dict:
    signed = float(x.contract.get("price_uzs") or x.row.get("winning_price_uzs") or 0)
    am = _amendments(x)
    prices = [float(p) for p in (am.new_price_uzs if not am.empty else []) if p]
    final = prices[-1] if prices else signed
    rise = (final / signed - 1) * 100 if signed else None
    return {"facts": [
        {"k": _l("Shartnoma", "Договор"), "v": f"{x.contract.get('contract_id') or '—'}, "
                                              f"{_date(x.contract.get('signed_date'))}"},
        {"k": _l("Imzolangandagi summa", "Сумма при подписании"), "v": _money(signed)},
        {"k": _l("Oxirgi summa", "Итоговая сумма"), "v": _money(final)},
        {"k": _l("O‘sish", "Рост"), "v": f"+{rise:.1f}%" if rise is not None else "—", "hl": True},
        {"k": _l("Chegara", "Порог"), "v": f"{rules.B3_RISE * 100:.0f}%"},
    ], "tables": [_table(_l("Qo‘shimcha kelishuvlar", "Дополнительные соглашения"), _AM_COLS, _amend_rows(x))]}


def _b5(x: _Lot) -> dict:
    rows = _amend_rows(x)
    return {"facts": [
        {"k": _l("Kelishuvlar soni", "Число допсоглашений"), "v": str(len(rows)), "hl": len(rows) >= rules.B5_MIN_AGREEMENTS},
        {"k": _l("Shartnoma muddati", "Срок по договору"), "v": _date(x.contract.get("deadline"))},
        {"k": _l("Haqiqiy tugash", "Фактическое окончание"), "v": _date(x.contract.get("actual_end_date"))},
        {"k": _l("Shartnoma holati", "Статус договора"), "v": x.contract.get("status") or "—"},
    ], "tables": [_table(_l("Qo‘shimcha kelishuvlar", "Дополнительные соглашения"), _AM_COLS, rows)]}


def _c4(x: _Lot) -> dict:
    s, cid = x.t.get("subcontracts"), x.contract.get("contract_id")
    subs = s[s.contract_id == cid] if s is not None and cid else pd.DataFrame()
    losers = {f for f in x.firms if f != x.winner}
    rows = []
    for r in subs.to_dict("records"):
        f = r["subcontractor_stir"]
        b = x.bids[x.bids.company_stir == f]
        rows.append([_hl(x.firm(f), f in losers), x.role(f), _money(b.iloc[0].bid_price_uzs) if not b.empty else "—",
                     _money(r["sum_uzs"]), _date(r["date"])])
    return {"facts": [{"k": _l("G‘olib", "Победитель"), "v": x.firm(x.winner)},
                      {"k": _l("Shartnoma", "Договор"), "v": f"{cid or '—'}, {_money(x.contract.get('price_uzs'))}"}],
            "tables": [_table(_l("Subpudratchilar", "Субподрядчики"),
                              [_l("Firma", "Фирма"), _l("Lotdagi roli", "Роль в лоте"), _l("Uning taklifi", "Её ставка"),
                               _l("Subpudrat summasi", "Сумма субподряда"), _l("Sana", "Дата")], rows)]}


def _c8(x: _Lot) -> dict:
    c = x.t.get("contacts")
    firms = set(x.firms)
    recs = c[c.stir_a.isin(firms) & c.stir_b.isin(firms) & (c.stir_a != c.stir_b)] if c is not None else pd.DataFrame()
    pub, award = x.row.get("published_date", ""), x.row.get("award_date", "")
    rows = []
    for r in recs.to_dict("records"):
        n = int(r["n_calls"] or 0) + int(r["n_messages"] or 0)
        hit = r["period_from"] <= pub and r["period_to"] >= award and n >= rules.C8_MIN_CONTACTS
        rows.append([x.firm(r["stir_a"]), x.firm(r["stir_b"]), f"{_date(r['period_from'])} — {_date(r['period_to'])}",
                     _int(r["n_calls"]), _int(r["n_messages"]), _hl(_int(n), hit), r["request_id"],
                     f"{r['legal_basis']} · {r['case_id']}"])
    return {"facts": [
        {"k": _l("Lot davri", "Период лота"), "v": f"{_date(pub)} — {_date(award)}"},
        {"k": _l("Chegara", "Порог"), "v": f"≥ {rules.C8_MIN_CONTACTS}"},
    ], "tables": [_table(_l("Operator javobi: ishtirokchilar o‘rtasidagi aloqalar", "Ответ оператора: контакты участников"),
                         [_l("Firma A", "Фирма A"), _l("Firma B", "Фирма B"), _l("Davr", "Период"),
                          _l("Qo‘ng‘iroqlar", "Звонки"), _l("Xabarlar", "Сообщения"), _l("Jami", "Всего"),
                          _l("So‘rov", "Запрос"), _l("Asos", "Основание")], rows)],
        "note": _l("Faqat qonuniy tekshiruv doirasida (sud ruxsatnomasi bilan) olinadi. Suhbat mazmuni yo‘q — faqat "
                   "soni. Demo ma’lumotlar sun’iy.",
                   "Запрашивается только в рамках законной проверки (по разрешению суда). Содержания разговоров нет — "
                   "только количество. В демо данные синтетические.")}


def _a4(x: _Lot) -> dict:
    rq = x.t.get("requirements")
    r = rq[rq.tender_id == x.tid] if rq is not None else pd.DataFrame()
    if r.empty:
        return {}
    r = r.iloc[0]
    return {"facts": [{"k": _l("Nega bitta firma uchun", "Почему под одну фирму"), "v": r.tailoring_reason or "—",
                       "hl": True}],
            "text": {"title": _l("Talablar matni", "Текст требований"), "body": r.requirements_text}}


BUILDERS = {"A1": _a1, "A3": _a3, "A4": _a4, "C1": _c1, "C2": _c2, "C6": _c6, "C7": _c7, "B4": _b4, "D1": _d1,
            "D2": _d2, "D4": _d4, "B3": _b3, "B5": _b5, "C4": _c4, "C8": _c8}


# ------------------------------------------------------------------------------ сборка


def _evidence_facts(ev: dict | None) -> list[dict]:
    out = []
    for k, v in (ev or {}).items():
        if isinstance(v, float):
            v = f"{v:.3g}"
        elif isinstance(v, (list, tuple, set)):
            v = ", ".join(map(str, v))
        out.append({"k": _l(str(k), str(k)), "v": str(v)})
    return out


def check_details(store, tender_id: str, check_id: str) -> dict | None:
    """Карточка одной проверки лота. None — лот или проверка не найдены."""
    t = store.tender(tender_id)
    if t is None:
        return None
    tid = str(t.get("tender_id", tender_id))
    cid = str(check_id).strip().upper()
    check = next((c for c in store.checks.get(tid, []) if c.get("id") == cid), None)
    meta = rules.CHECKS.get(cid)
    if check is None and meta is None:
        return None
    check = check or {"id": cid, "status": "off" if meta is not None and not meta.enabled else "na"}
    out: dict[str, Any] = {
        "tender_id": tid, "id": cid, "status": check.get("status"),
        "points": check.get("points"), "max": check.get("max", meta.points if meta else None),
        "title": _l(meta.title_uz, meta.title_ru) if meta else _l(check.get("title_uz", cid), check.get("title_ru", cid)),
        "law": check.get("law") or (meta.law if meta else None),
        "reason": check.get("reason"), "why": check.get("why"),
        "facts": [], "tables": [], "full": False, "source": None,
    }
    raw = _raw()
    if raw is not None and (cid == "D8" or cid in BUILDERS):
        lot = _Lot(raw, tid, store.company_name)
        if cid == "D8":
            sc = dict(zip(store.tenders["tender_id"].astype(str), store.tenders["risk_score"])) \
                if "risk_score" in store.tenders else {}
            part = _d8(lot, lambda x: _int(sc.get(x)) if pd.notna(sc.get(x)) else "—")
        else:
            part = BUILDERS[cid](lot)
        if part:
            out.update(part, full=True, source=(
                _l("Qo‘mita ma’lumotlari", "Данные Комитета") if data_mod.source() == "committee"
                else _l("Sun’iy demo-to‘plam (data/synthetic)", "Синтетический демо-набор (data/synthetic)")))
    if not out["full"]:
        out["facts"] = _evidence_facts(check.get("evidence"))
        out["note"] = _l("Bu manba uchun to‘liq yozuvlar ulanmagan — faqat hisob natijasi ko‘rsatilgan.",
                         "Для этого источника полные записи не подключены — показан только итог расчёта.")
    return out


def as_plain(d: dict, lang: str = "ru") -> dict:
    """Та же карточка на одном языке — для ИИ-инспектора; значения, давшие срабатывание, — в списке triggered_by."""
    hits: list[str] = []

    def tr(v):
        if isinstance(v, dict) and set(v) == {"uz", "ru"}:
            return v[lang if lang in v else "ru"]
        if isinstance(v, dict) and "k" in v:
            text = f"{tr(v['k'])}: {tr(v['v'])}"
            if v.get("hl"):
                hits.append(text)
            return text
        if isinstance(v, dict) and "v" in v:
            text = str(tr(v["v"]))
            if v.get("hl"):
                hits.append(text)
            return text
        if isinstance(v, list):
            return [tr(i) for i in v]
        if isinstance(v, dict):
            return {k: tr(i) for k, i in v.items()}
        return v
    out = tr({k: v for k, v in d.items() if k != "full"})
    if d.get("status") == "fired" and hits:
        out["triggered_by"] = list(dict.fromkeys(hits))
    return out
