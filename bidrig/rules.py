"""UzBrias scoreboard v1.1: 21 checks in 4 groups, score 0-100.

This module is the single source of truth for the scale shown in the deck:

    A  Competition restricted   cap 35
    B  Price                    cap 25
    C  Collusion                cap 40
    D  Shell firms, links       cap 25

    score = min(100, sum of capped groups)
    level = urgent (any critical check fired: C1, D3, D6)
            high   50-100
            medium 25-49
            low    0-24

Every check returns one of three states:
    fired   -> points are added and a reason is given with its legal basis
    clear   -> the check ran on real inputs and found nothing
    na      -> the inputs are missing; never counted as 0 risk, reported as coverage

A lot is a plain dict. Field names (all optional, missing -> the check is "na"):

    lot_id, source, method ("tender" | "selection" | "auction" | "eshop" | "construction"),
    buyer_type ("budget" | "corporate"), item_type ("goods" | "works" | "services"),
    buyer_id, winner_id, category, subject,
    start_price, win_price, contract_price_final, n_bidders,
    published (date), bid_deadline (date), award_date (date),
    price_weight, tech_weight (percent), points_method (bool), min_tech_score (number or None),
    floor_price (legal minimum price, if any),
    market_price (expected total at market prices, for B4),
    bids: [{"bidder_id", "price", "is_winner", "is_reserve", "is_disqualified"}],
    winner_registered (date), winner_charter_capital (soum), winner_activity_matches (bool),
    flags: {"A4": bool, "C1": bool, "C2": bool, "C4": bool, "D6": bool}  # filled by other modules

History-based checks (A2, A5, C3, D5) read a Context built once per batch with build_context().

Check IDs follow the deck. analyze.py in the data folder used A5/A6 the other way round
(A5 = heavy technical weight, A6 = split purchase); here A5 = split purchase, A6 = points method.
"""
from __future__ import annotations

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np

# --------------------------------------------------------------------------------------------
# Scoreboard definition
# --------------------------------------------------------------------------------------------

GROUP_CAPS = {"A": 35, "B": 25, "C": 40, "D": 25}
LEVEL_BANDS = ((50, "high"), (25, "medium"), (0, "low"))
LEVEL_NAMES = {
    "urgent": {"uz": "Shoshilinch", "ru": "Срочно"},
    "high": {"uz": "Yuqori", "ru": "Высокий"},
    "medium": {"uz": "O‘rta", "ru": "Средний"},
    "low": {"uz": "Past", "ru": "Низкий"},
}


@dataclass(frozen=True)
class Check:
    id: str
    points: int
    title_uz: str
    title_ru: str
    law: str
    stage: str  # "notice" (can run at announcement), "result" (after award), "contract" (after signing)
    critical: bool = False

    @property
    def group(self) -> str:
        return self.id[0]


CHECKS = {c.id: c for c in [
    Check("A1", 15, "Bitta ishtirokchi", "Один участник", "DX qonuni 55, 61, 68-m.", "result"),
    Check("A2", 10, "Savdo o‘tmadi → 90 kunda bitta ishtirokchiga berildi",
          "Несостоявшаяся процедура → за 90 дней передана единственному участнику", "DX qonuni 55, 61, 68-m.", "result"),
    Check("A3", 5, "Muddat qonundan qisqa", "Срок подачи короче нормы закона", "DX qonuni 53, 58, 66-m.", "notice"),
    Check("A4", 10, "Talablar bitta firmaga yozilgan", "Требования написаны под одну фирму", "DX qonuni 5, 30-m.", "notice"),
    Check("A5", 10, "Xarid bo‘lib yuborilgan", "Дробление закупки", "DX qonuni 46, 49, 52, 56, 64-m.", "notice"),
    Check("A6", 5, "Ball usulida minimal ball yo‘q", "Балльная оценка без минимального балла", "DX qonuni 69-m.", "notice"),
    Check("B1", 10, "Chegirma ≤2% (narx ulushi ≥50%)", "Скидка ≤2% при весе цены ≥50%", "Raqobat qonuni 19-m.", "result"),
    Check("B2", 5, "Anomal past narx: ≥40% arzon", "Аномально низкая цена: ≥40% ниже старта", "DX qonuni 69-m.", "result"),
    Check("B3", 10, "Imzodan keyin narx >10% oshgan", "Цена выросла >10% после подписания", "DX qonuni 71-m. 14-b.", "contract"),
    Check("B4", 10, "Boshlang‘ich narx bozordan 1,5× qimmat", "Стартовая цена в 1,5× выше рынка", "DX qonuni 29-m.", "notice"),
    Check("C1", 15, "Bir lotda umumiy ega yoki rahbar", "Общий владелец или руководитель в одном лоте",
          "Raqobat qonuni 19-m.", "result", critical=True),
    Check("C2", 10, "Umumiy telefon, manzil, e-mail, IP", "Общие телефон, адрес, e-mail, IP", "Raqobat qonuni 19-m.", "result"),
    Check("C3", 10, "Bir guruh navbat bilan yutadi", "Ротация победителей в одной группе", "Raqobat qonuni 19-m.", "result"),
    Check("C4", 10, "Yutqazgan g‘olibga subpudratchi", "Проигравший стал субподрядчиком", "Raqobat qonuni 19-m.", "contract"),
    Check("C5", 10, "Takliflar juda yaqin yoki teng qadamli", "Подозрительная структура ставок", "Raqobat qonuni 19-m.", "result"),
    Check("D1", 10, "Yangi firma", "Новая фирма", "DX qonuni 30-m.", "result"),
    Check("D2", 5, "Faoliyat turi predmetga mos emas", "Вид деятельности не соответствует предмету", "DX qonuni 30-m.", "result"),
    Check("D3", 15, "Insofsiz ijrochi yutgan", "Победил недобросовестный исполнитель", "DX qonuni 48-m.", "result",
          critical=True),
    Check("D4", 3, "Soliq xavfi ro‘yxatida", "В списке налоговых рисков", "Soliq kodeksi", "result"),
    Check("D5", 5, "Buyurtmachi xarajatining >70% bitta firmaga", "Более 70% расходов заказчика у одной фирмы",
          "Raqobat qonuni 19-m.", "result"),
    Check("D6", 15, "Komissiya a’zosi = g‘olib egasi", "Член комиссии = владелец победителя",
          "DX qonuni 13-m. (manfaatlar to‘qnashuvi)", "result", critical=True),
]}

# --------------------------------------------------------------------------------------------
# Legal norms (law/norms.md in the data folder; Procurement Law ZRU-684)
# --------------------------------------------------------------------------------------------

# Base calculation amount (BRV). Only values we have confirmed; dates before the first entry -> None.
BRV = ((dt.date(2026, 9, 1), 440_000), (dt.date(2026, 1, 1), 412_000))

# Minimum working days between announcement and bid deadline.
MIN_WORKING_DAYS = {"tender": 12, "selection": 5, "auction": 5}
MAX_WORKING_DAYS = {"tender": 30}

# Upper limit of each method in BRV: (budget buyer, corporate buyer).
METHOD_LIMIT_BRV = {
    ("auction", "goods"): (6_000, 25_000),
    ("selection", None): (6_000, 25_000),
    ("eshop", "goods"): (2_500, 25_000),
    ("eshop", "works"): (50, 100),
    ("eshop", "services"): (50, 100),
}

# Fixed public holidays (month, day). Movable holidays (Ramazon and Qurbon hayit) are passed in.
FIXED_HOLIDAYS = ((1, 1), (3, 8), (3, 21), (5, 9), (9, 1), (10, 1), (12, 8))


def brv_on(day):
    day = _date(day)
    if day is None:
        return None
    for start, value in BRV:
        if day >= start:
            return value
    return None


def method_limit(method, item_type, buyer_type, day):
    """Upper value limit in soum for a method on a date, or None if unknown."""
    brv = brv_on(day)
    key = (method, item_type) if (method, item_type) in METHOD_LIMIT_BRV else (method, None)
    if brv is None or key not in METHOD_LIMIT_BRV or buyer_type not in ("budget", "corporate"):
        return None
    budget, corporate = METHOD_LIMIT_BRV[key]
    return (budget if buyer_type == "budget" else corporate) * brv


def working_days(start, end, extra_holidays=()):
    """Working days from start (exclusive) to end (inclusive), Mon-Fri minus holidays."""
    start, end = _date(start), _date(end)
    years = range(start.year, end.year + 1)
    holidays = [dt.date(y, m, d) for y in years for m, d in FIXED_HOLIDAYS] + [_date(h) for h in extra_holidays]
    return int(np.busday_count(start + dt.timedelta(days=1), end + dt.timedelta(days=1), holidays=holidays))


# --------------------------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------------------------

def _date(v):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return None
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    if hasattr(v, "date") and callable(v.date):  # pandas Timestamp
        try:
            return v.date()
        except (TypeError, ValueError):
            return None
    s = str(v).strip()
    if not s or s.lower() in ("nan", "nat", "none"):
        return None
    return dt.date.fromisoformat(s[:10])


def _num(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return None if np.isnan(x) else x


def _present(v):
    return v is not None and not (isinstance(v, float) and np.isnan(v)) and str(v) not in ("", "nan", "None")


def _fired(cid, reason, evidence=None, points=None):
    c = CHECKS[cid]
    return {"id": cid, "group": c.group, "status": "fired", "points": c.points if points is None else points,
            "critical": c.critical, "title_uz": c.title_uz, "title_ru": c.title_ru, "law": c.law,
            "stage": c.stage, "reason": reason, "evidence": evidence or {}}


def _clear(cid):
    return {"id": cid, "group": cid[0], "status": "clear", "points": 0}


def _na(cid, why):
    return {"id": cid, "group": cid[0], "status": "na", "points": 0, "why": why}


def _flag(cid, lot):
    v = (lot.get("flags") or {}).get(cid)
    if v is None:
        return _na(cid, "no data source connected for this check")
    return _fired(cid, (lot.get("flag_reasons") or {}).get(cid, CHECKS[cid].title_ru)) if v else _clear(cid)


# --------------------------------------------------------------------------------------------
# Context for history-based checks
# --------------------------------------------------------------------------------------------

@dataclass
class Context:
    """Batch-level indexes. Every history lookup uses only records dated before the lot."""
    by_buyer: dict = field(default_factory=lambda: defaultdict(list))        # buyer -> [lot]
    failed_by_buyer: dict = field(default_factory=lambda: defaultdict(list))  # buyer -> [(date, words)]
    dishonest: dict = field(default_factory=lambda: defaultdict(list))        # firm -> [(start, end)]
    risky: set = field(default_factory=set)
    has_failed: bool = False
    has_dishonest: bool = False
    has_risky: bool = False


def _words(s):
    import re
    return set(re.findall(r"\w{4,}", str(s or "").lower()))


def build_context(lots, failed=None, dishonest=None, risky=None):
    """lots: iterable of lot dicts; failed: [{"buyer_id", "date", "subject"}];
    dishonest: [{"firm_id", "start", "end"}]; risky: iterable of firm ids."""
    ctx = Context()
    for lot in lots:
        if _present(lot.get("buyer_id")):
            ctx.by_buyer[str(lot["buyer_id"])].append(lot)
    for rows in ctx.by_buyer.values():
        rows.sort(key=lambda r: _date(r.get("award_date") or r.get("published")) or dt.date.min)
    if failed is not None:
        ctx.has_failed = True
        for f in failed:
            ctx.failed_by_buyer[str(f["buyer_id"])].append((_date(f["date"]), _words(f.get("subject"))))
    if dishonest is not None:
        ctx.has_dishonest = True
        for d in dishonest:
            ctx.dishonest[str(d["firm_id"])].append((_date(d.get("start")), _date(d.get("end"))))
    if risky is not None:
        ctx.has_risky = True
        ctx.risky = {str(x) for x in risky}
    return ctx


def _prior(ctx, lot, days=None):
    """Same buyer's lots dated before this one (optionally within `days`)."""
    day = _date(lot.get("award_date") or lot.get("published"))
    if day is None or not _present(lot.get("buyer_id")):
        return None
    rows = []
    for r in ctx.by_buyer.get(str(lot["buyer_id"]), []):
        rd = _date(r.get("award_date") or r.get("published"))
        if rd is None or r is lot or r.get("lot_id") == lot.get("lot_id"):
            continue
        if rd < day and (days is None or (day - rd).days <= days):
            rows.append(r)
    return rows


# --------------------------------------------------------------------------------------------
# Checks
# --------------------------------------------------------------------------------------------

def check_A1(lot, ctx):
    n = _num(lot.get("n_bidders"))
    if n is None:
        return _na("A1", "number of bidders unknown")
    return _fired("A1", "Savdoda faqat bitta ishtirokchi qatnashgan.", {"n_bidders": int(n)}) if n == 1 else _clear("A1")


def check_A2(lot, ctx, window=90, overlap=.5):
    if not ctx.has_failed:
        return _na("A2", "failed-procedure list not connected")
    n, day = _num(lot.get("n_bidders")), _date(lot.get("award_date"))
    if n is None or day is None or not _present(lot.get("buyer_id")):
        return _na("A2", "bidders, award date or buyer unknown")
    if n != 1:
        return _clear("A2")
    words = _words(lot.get("subject") or lot.get("category"))
    for fdate, fwords in ctx.failed_by_buyer.get(str(lot["buyer_id"]), []):
        if fdate and fdate < day <= fdate + dt.timedelta(days=window) and words and fwords \
                and len(words & fwords) / len(words | fwords) >= overlap:
            return _fired("A2", f"Shu buyurtmachining o‘xshash savdosi {fdate} da o‘tmagan, "
                                f"{(day - fdate).days} kundan keyin bitta ishtirokchiga berilgan.",
                          {"failed_date": str(fdate)})
    return _clear("A2")


def check_A3(lot, ctx, extra_holidays=()):
    method = lot.get("method")
    pub, deadline = _date(lot.get("published")), _date(lot.get("bid_deadline"))
    if method not in MIN_WORKING_DAYS:
        return _na("A3", f"no legal minimum known for method {method!r}")
    if pub is None or deadline is None:
        return _na("A3", "announcement date or bid deadline unknown")
    wd = working_days(pub, deadline, extra_holidays)
    low, high = MIN_WORKING_DAYS[method], MAX_WORKING_DAYS.get(method)
    if wd < low:
        return _fired("A3", f"Takliflar muddati {wd} ish kuni, qonun bo‘yicha kamida {low}.",
                      {"working_days": wd, "minimum": low})
    if high and wd > high:
        return _fired("A3", f"Takliflar muddati {wd} ish kuni, qonun bo‘yicha ko‘pi bilan {high}.",
                      {"working_days": wd, "maximum": high})
    return _clear("A3")


def check_A4(lot, ctx):
    return _flag("A4", lot)


def check_A5(lot, ctx, window=30):
    """Split purchase: same buyer, same category, same method within `window` days; each part is
    below the method's legal limit, together they reach it."""
    price, day = _num(lot.get("start_price")), _date(lot.get("published") or lot.get("award_date"))
    limit = method_limit(lot.get("method"), lot.get("item_type"), lot.get("buyer_type"), day)
    if price is None or limit is None:
        return _na("A5", "method limit or price unknown")
    if price >= limit:
        return _clear("A5")
    prior = _prior(ctx, lot, days=window)
    if prior is None:
        return _na("A5", "buyer or date unknown")
    parts = [r for r in prior if r.get("method") == lot.get("method") and r.get("category") == lot.get("category")
             and (_num(r.get("start_price")) or 0) < limit]
    total = price + sum(_num(r.get("start_price")) or 0 for r in parts)
    if parts and total >= limit:
        return _fired("A5", f"{window} kun ichida bir xil predmet {len(parts) + 1} qismga bo‘lingan: jami "
                            f"{total:,.0f} so‘m, usul chegarasi {limit:,.0f} so‘m.".replace(",", " "),
                      {"parts": len(parts) + 1, "total": total, "limit": limit})
    return _clear("A5")


def check_A6(lot, ctx):
    if lot.get("points_method") is not None and "min_tech_score" in lot:
        if lot["points_method"] and not _num(lot.get("min_tech_score")):
            return _fired("A6", "Ball usulida texnik bahoning minimal chegarasi belgilanmagan.")
        return _clear("A6")
    # Proxy used on etender data: technical weight >= 80% with at most 2 bidders.
    tw, n = _num(lot.get("tech_weight")), _num(lot.get("n_bidders"))
    if tw is None or n is None:
        return _na("A6", "evaluation method unknown")
    if tw >= 80 and n <= 2:
        return _fired("A6", f"Texnik baho ulushi {tw:.0f}%, ishtirokchilar {int(n)} ta: narx deyarli hal qilmaydi.",
                      {"tech_weight": tw, "n_bidders": int(n)})
    return _clear("A6")


def _discount(lot):
    s, w = _num(lot.get("start_price")), _num(lot.get("win_price"))
    if s is None or w is None or s <= 0 or w <= 0:
        return None
    return 1 - w / s


def _price_weight(lot):
    if lot.get("method") in ("auction", "eshop"):
        return 100.0
    return _num(lot.get("price_weight"))


def check_B1(lot, ctx):
    disc, n, pw = _discount(lot), _num(lot.get("n_bidders")), _price_weight(lot)
    if disc is None or n is None or pw is None:
        return _na("B1", "prices, bidders or price weight unknown")
    if n >= 2 and pw >= 50 and 0 <= disc <= .02:
        return _fired("B1", f"{int(n)} ishtirokchi bo‘lsa ham chegirma {100 * disc:.1f}%.",
                      {"discount": disc, "n_bidders": int(n)})
    return _clear("B1")


def check_B2(lot, ctx):
    disc = _discount(lot)
    if disc is None:
        return _na("B2", "start or winning price unknown")
    if disc >= .40:
        return _fired("B2", f"G‘olib narxi boshlang‘ichdan {100 * disc:.0f}% past: sifat yoki keyingi qo‘shimcha "
                            "kelishuv xavfi.", {"discount": disc})
    return _clear("B2")


def check_B3(lot, ctx):
    w, f = _num(lot.get("win_price")), _num(lot.get("contract_price_final"))
    if w is None or f is None or w <= 0 or f <= 0:
        return _na("B3", "final contract price unknown")
    k = f / w
    if any(abs(k - m) / m < .001 for m in (10, 100, 1000)):
        return _na("B3", "decimal typo in the agreement sum (data quality)")
    if k > 1.10:
        return _fired("B3", f"Shartnoma summasi imzodan keyin {100 * (k - 1):.0f}% oshgan (qonun chegarasi 10%).",
                      {"ratio": k})
    return _clear("B3")


def check_B4(lot, ctx):
    s, m = _num(lot.get("start_price")), _num(lot.get("market_price"))
    if s is None or m is None or m <= 0:
        return _na("B4", "market price reference not connected")
    if s / m > 1.5:
        return _fired("B4", f"Boshlang‘ich narx bozor narxidan {s / m:.1f} baravar yuqori.", {"ratio": s / m})
    return _clear("B4")


def check_C1(lot, ctx):
    return _flag("C1", lot)


def check_C2(lot, ctx):
    return _flag("C2", lot)


def _field(lot):
    bids = lot.get("bids") or []
    return tuple(sorted(str(b["bidder_id"]) for b in bids if not b.get("is_disqualified")))


def check_C3(lot, ctx, min_lots=3):
    """Rotation: the same set of 2+ bidders met at this buyer in `min_lots` lots (this one included)
    and every member won at least once."""
    flag = (lot.get("flags") or {}).get("C3")
    if flag:
        return _fired("C3", (lot.get("flag_reasons") or {}).get("C3", CHECKS["C3"].title_ru))
    fld = _field(lot)
    if len(fld) < 2 or not _present(lot.get("winner_id")):
        return _na("C3", "full bidder list unknown") if flag is None else _clear("C3")
    prior = _prior(ctx, lot)
    if prior is None:
        return _na("C3", "buyer or date unknown")
    same = [r for r in prior if _field(r) == fld and _present(r.get("winner_id"))]
    winners = {str(r["winner_id"]) for r in same} | {str(lot["winner_id"])}
    if len(same) + 1 >= min_lots and winners == set(fld):
        return _fired("C3", f"Shu {len(fld)} firma bu buyurtmachida {len(same) + 1} marta birga qatnashgan va "
                            "har biri navbat bilan yutgan.", {"lots": len(same) + 1, "members": list(fld)})
    return _clear("C3")


def check_C4(lot, ctx):
    return _flag("C4", lot)


def check_C5(lot, ctx):
    """Bid pattern inside one lot: a losing bid exactly at the start price while the winner is cheaper
    (cover bid), bids too close together, or bids in equal steps."""
    flag = (lot.get("flags") or {}).get("C5")
    if flag:
        return _fired("C5", (lot.get("flag_reasons") or {}).get("C5", CHECKS["C5"].title_ru))
    bids = [b for b in (lot.get("bids") or []) if not b.get("is_disqualified") and _num(b.get("price"))]
    if len(bids) < 2:
        return _na("C5", "fewer than 2 admitted bids with prices")
    prices = sorted(_num(b["price"]) for b in bids)
    start, win = _num(lot.get("start_price")), _num(lot.get("win_price")) or prices[0]
    if start and any(not b.get("is_winner") and abs(_num(b["price"]) - start) < .01 and win < start for b in bids):
        return _fired("C5", "Yutqazgan taklif aynan boshlang‘ich narxga teng, g‘olib arzonroq: «qopqoq» taklif belgisi.",
                      {"pattern": "cover_at_start"})
    # Where the law sets a minimum price (e.g. design work, Resolution 46), most honest bids sit exactly at
    # that floor, so closeness is only measured among bids above it.
    floor = _num(lot.get("floor_price"))
    if floor:
        prices = [p for p in prices if p > floor * 1.0001]
    if len(prices) >= 3:
        cv = float(np.std(prices) / np.mean(prices))
        steps = np.diff(prices)
        if cv < .005:
            return _fired("C5", f"Barcha takliflar bir-biriga juda yaqin (tarqoqlik {100 * cv:.2f}%).",
                          {"pattern": "too_close", "cv": cv})
        if steps.min() > 0 and (steps.max() - steps.min()) / steps.mean() < .01:
            return _fired("C5", "Takliflar teng qadam bilan joylashgan.", {"pattern": "equal_steps"})
    return _clear("C5")


def check_D1(lot, ctx):
    reg, day = _date(lot.get("winner_registered")), _date(lot.get("award_date"))
    if reg is None or day is None:
        return _na("D1", "winner registration date unknown")
    months = (day - reg).days / 30.44
    cap, price = _num(lot.get("winner_charter_capital")), _num(lot.get("win_price"))
    if months < 6 and cap is not None and price is not None and price > cap:
        return _fired("D1", f"G‘olib {months:.0f} oy oldin ro‘yxatdan o‘tgan, shartnoma ustav fondidan katta.",
                      {"months": months}, points=10)
    if months < 12:
        return _fired("D1", f"G‘olib {months:.0f} oy oldin ro‘yxatdan o‘tgan.", {"months": months}, points=5)
    return _clear("D1")


def check_D2(lot, ctx):
    v = lot.get("winner_activity_matches")
    if v is None:
        return _na("D2", "winner activity code not connected")
    return _clear("D2") if v else _fired("D2", "G‘olibning faoliyat turi xarid predmetiga mos emas.")


def check_D3(lot, ctx):
    if not ctx.has_dishonest:
        return _na("D3", "dishonest-supplier register not connected")
    day = _date(lot.get("award_date"))
    if day is None or not _present(lot.get("winner_id")):
        return _na("D3", "winner or award date unknown")
    for start, end in ctx.dishonest.get(str(lot["winner_id"]), []):
        if start and day >= start and (end is None or day <= end):
            return _fired("D3", f"G‘olib {start} dan insofsiz ijrochilar reyestrida (DX 48-m.), "
                                "taqiq muddati ichida yutgan.", {"ban_start": str(start), "ban_end": str(end)})
    return _clear("D3")


def check_D4(lot, ctx):
    if not ctx.has_risky:
        return _na("D4", "tax risk list not connected")
    if not _present(lot.get("winner_id")):
        return _na("D4", "winner unknown")
    return _fired("D4", "G‘olib soliq xavfi ro‘yxatida.") if str(lot["winner_id"]) in ctx.risky else _clear("D4")


def check_D5(lot, ctx, min_lots=10, share=.70):
    if not _present(lot.get("winner_id")):
        return _na("D5", "winner unknown")
    prior = _prior(ctx, lot)
    if prior is None:
        return _na("D5", "buyer or date unknown")
    done = [r for r in prior if _present(r.get("winner_id")) and _num(r.get("win_price"))]
    if len(done) < min_lots:
        return _na("D5", f"buyer has fewer than {min_lots} earlier awarded lots")
    total = sum(_num(r["win_price"]) for r in done)
    mine = sum(_num(r["win_price"]) for r in done if str(r["winner_id"]) == str(lot["winner_id"]))
    if total and mine / total > share:
        return _fired("D5", f"Buyurtmachining oldingi {len(done)} ta xaridi summasining {100 * mine / total:.0f}% "
                            "shu firmaga tushgan.", {"share": mine / total, "lots": len(done)})
    return _clear("D5")


def check_D6(lot, ctx):
    return _flag("D6", lot)


CHECK_FUNCS = {cid: globals()[f"check_{cid}"] for cid in CHECKS}

# --------------------------------------------------------------------------------------------
# Scoring
# --------------------------------------------------------------------------------------------


def level_for(score, critical):
    if critical:
        return "urgent"
    for low, name in LEVEL_BANDS:
        if score >= low:
            return name
    return "low"


def aggregate(results):
    """results: list of check results -> score, level, per-group totals."""
    raw = defaultdict(int)
    for r in results:
        if r["status"] == "fired":
            raw[r["group"]] += r["points"]
    groups = {g: min(raw.get(g, 0), cap) for g, cap in GROUP_CAPS.items()}
    score = min(100, sum(groups.values()))
    critical = [r["id"] for r in results if r["status"] == "fired" and CHECKS[r["id"]].critical]
    return {"score": score, "level": level_for(score, critical), "critical": critical, "groups": groups}


def score_lot(lot, ctx=None, only=None):
    """Run all checks (or `only`) on one lot. Returns score, level, fired reasons and coverage."""
    ctx = ctx or Context()
    results = [CHECK_FUNCS[cid](lot, ctx) for cid in CHECKS if only is None or cid in only]
    out = aggregate(results)
    fired = sorted((r for r in results if r["status"] == "fired"), key=lambda r: (-r["points"], r["id"]))
    out.update(lot_id=lot.get("lot_id"), fired=fired,
               computed=[r["id"] for r in results if r["status"] != "na"],
               not_computable={r["id"]: r["why"] for r in results if r["status"] == "na"})
    return out


def score_lots(lots, failed=None, dishonest=None, risky=None):
    lots = list(lots)
    ctx = build_context(lots, failed=failed, dishonest=dishonest, risky=risky)
    return [score_lot(lot, ctx) for lot in lots]
