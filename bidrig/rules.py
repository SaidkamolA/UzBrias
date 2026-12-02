"""UzBrias scoring, as in the presentation (slides «Tender davomida» and «Tenderdan keyin»).

Every lot gets TWO separate scores, each 0-100. There are no levels: lots are ranked by score.

    1. During the tender (from the notice until the contract is signed), 14 checks, together exactly 100
    2. After the tender (contract execution),                            4 checks, together exactly 100

A score is the sum of the checks that fired. Every check returns one of three states:
    fired -> its points are added, with a reason (Uzbek) and the legal basis
    clear -> the check ran on real inputs and found nothing
    na    -> the inputs are missing; never counted as 0 risk, shown as "not computed"

A lot is a plain dict; every field is optional (missing -> the check is "na"):
    lot_id, source, method ("tender" | "selection" | "auction" | "eshop" | "construction"),
    buyer_id, winner_id, category, subject, start_price, win_price, n_bidders,
    published, bid_deadline, award_date (dates),
    bids: [{"bidder_id", "price", "is_winner", "is_disqualified", "submitted_at" (datetime)}],
    winner_registered (date), winner_charter_capital, winner_capacity (soum the firm can carry),
    market_price, contract_price_final, n_agreements, term_extended (bool),
    contacts: {bidder_id: {"phone", "address", "email", "ip"}},
    flags: {"A4"|"B4"|"C1"|"C4"|"C6"|"C8"|"D2": bool}, flag_reasons: {id: text}
Batch context (build_context): earlier lots of each buyer and winner, the two public registers,
and the reputation (D8) built from earlier scores.
"""
from __future__ import annotations

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np

DURING, AFTER = "during", "after"


@dataclass(frozen=True)
class Check:
    id: str
    phase: str
    points: int          # maximum points (D1 and D8 have two steps)
    title_uz: str
    title_ru: str
    law: str
    source: str          # data the check needs


CHECKS = {c.id: c for c in [
    # ---- 1. During the tender: 14 checks, 100 points
    Check("A1", DURING, 8, "Ishtirokchilar soni minimal (2 ta)", "Минимум участников (2)", "DX qonuni 61, 68-m.", "bids"),
    Check("C1", DURING, 12, "Lotda yoki komissiyada o‘zaro bog‘liq shaxslar",
          "Связанные лица в лоте или комиссии", "Raqobat qonuni 19-m.; DX qonuni 13-m.", "owners"),
    Check("A3", DURING, 4, "Muddat nereal darajada qisqa", "Нереально короткий срок подачи", "DX qonuni 53, 58, 66-m.",
          "deadlines"),
    Check("C2", DURING, 8, "Umumiy telefon, manzil, e-mail, IP", "Общие телефон, адрес, e-mail, IP",
          "Raqobat qonuni 19-m.", "contacts"),
    Check("A4", DURING, 8, "Talablar bitta firma uchun yozilgan", "Требования написаны под одну фирму",
          "DX qonuni 5, 30-m.", "spec"),
    Check("C6", DURING, 8, "Takliflar hujjatlari o‘xshash uslubda", "Документы заявок в одном стиле",
          "Raqobat qonuni 19-m.", "documents"),
    Check("B4", DURING, 8, "Boshlang‘ich narx bozordan juda qimmat", "Стартовая цена намного выше рынка",
          "DX qonuni 29-m.", "market"),
    Check("C7", DURING, 6, "Takliflar bir necha daqiqa farq bilan topshirilgan", "Заявки поданы с разницей в минуты",
          "Raqobat qonuni 19-m.", "bids"),
    Check("D1", DURING, 8, "Yangi firma", "Новая фирма", "DX qonuni 30-m.", "registry"),
    Check("D4", DURING, 4, "Soliq xavfi ro‘yxatida", "В списке налоговых рисков", "Soliq kodeksi", "tax"),
    Check("D2", DURING, 4, "Faoliyat turi predmetga mos emas", "Вид деятельности не соответствует предмету",
          "DX qonuni 30-m.", "activity"),
    Check("D7", DURING, 8, "Imkoniyatdan ortiq yuk", "Нагрузка выше возможностей фирмы", "DX qonuni 30-m.", "capacity"),
    Check("D8", DURING, 8, "Reputatsiya: oldingi tenderlardagi o‘rtacha ball", "Репутация: средний балл в прошлых тендерах",
          "—", "history"),
    Check("D5", DURING, 6, "Doimiy g‘olib: bir buyurtmachidan qayta-qayta yutadi",
          "Постоянный победитель у одного заказчика", "Raqobat qonuni 19-m.", "award"),
    # ---- 2. After the tender: 4 checks, 100 points
    Check("B3", AFTER, 30, "Imzodan keyin narx >10% oshgan", "Цена выросла >10% после подписания",
          "DX qonuni 71-m. 14-b.", "contract"),
    Check("C4", AFTER, 25, "Yutqazgan ishtirokchi g‘olibga subpudratchi", "Проигравший стал субподрядчиком",
          "Raqobat qonuni 19-m.", "subcontracts"),
    Check("C8", AFTER, 30, "Ishtirokchilar o‘zaro qo‘ng‘iroqlashgan yoki yozishgan",
          "Участники созванивались или переписывались", "Raqobat qonuni 19-m. (faqat qonuniy tekshiruvda)",
          "communications"),
    Check("B5", AFTER, 15, "2+ qo‘shimcha kelishuv yoki muddat uzaytirilgan",
          "2+ доп. соглашения или продление срока", "DX qonuni 71-m.", "contract"),
]}
PHASE_CHECKS = {p: [c for c in CHECKS.values() if c.phase == p] for p in (DURING, AFTER)}
assert sum(c.points for c in PHASE_CHECKS[DURING]) == 100 and sum(c.points for c in PHASE_CHECKS[AFTER]) == 100

# Thresholds (slide wording in brackets)
A1_MAX_BIDDERS = 2            # «ishtirokchilar soni minimal (2 ta)»: 1 or 2 bidders
C7_MINUTES = 5                # «+- 5 daqiqa»; on 3 000 construction lots this fires in 23% (1 minute: 5.7%)
D1_YOUNG, D1_NEW = 12, 6      # months
D5_SHARE, D5_DAYS, D5_MIN_LOTS = .70, 365, 5
D7_DAYS = 365                 # contracts won in the last 12 months count as the current load
D8_DAYS, D8_STEPS = 730, ((50, 8), (25, 4))
B3_RISE = .10
# Minimum working days for bids. The law sets them for tender/selection/auction; construction tenders on
# tender.mc.uz have their own rules, so there only an unrealistic period (< 5 working days) fires.
MIN_WORKING_DAYS = {"tender": 12, "selection": 5, "auction": 5, "construction": 5}
FIXED_HOLIDAYS = ((1, 1), (3, 8), (3, 21), (5, 9), (9, 1), (10, 1), (12, 8))


# ------------------------------------------------------------------------------------------ helpers

def _date(v):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return None
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    s = str(v).strip()
    if not s or s.lower() in ("nan", "nat", "none"):
        return None
    return dt.date.fromisoformat(s[:10])


def _time(v):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return None
    if isinstance(v, dt.datetime):
        return v
    s = str(v).strip()
    if len(s) < 16:
        return None
    try:
        return dt.datetime.fromisoformat(s[:19].replace(" ", "T"))
    except ValueError:
        return None


def _num(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return None if np.isnan(x) else x


def _present(v):
    return v is not None and not (isinstance(v, float) and np.isnan(v)) and str(v) not in ("", "nan", "None")


def working_days(start, end, extra_holidays=()):
    """Working days from start (exclusive) to end (inclusive), Mon-Fri minus holidays."""
    start, end = _date(start), _date(end)
    years = range(start.year, end.year + 1)
    holidays = [dt.date(y, m, d) for y in years for m, d in FIXED_HOLIDAYS] + [_date(h) for h in extra_holidays]
    return int(np.busday_count(start + dt.timedelta(days=1), end + dt.timedelta(days=1), holidays=holidays))


def _fired(cid, reason, evidence=None, points=None):
    c = CHECKS[cid]
    return {"id": cid, "phase": c.phase, "status": "fired", "points": c.points if points is None else points,
            "max": c.points, "title_uz": c.title_uz, "title_ru": c.title_ru, "law": c.law, "reason": reason,
            "evidence": evidence or {}}


def _clear(cid):
    return {"id": cid, "phase": CHECKS[cid].phase, "status": "clear", "points": 0, "max": CHECKS[cid].points}


def _na(cid, why):
    return {"id": cid, "phase": CHECKS[cid].phase, "status": "na", "points": 0, "max": CHECKS[cid].points,
            "why": why, "source": CHECKS[cid].source}


def _flag(cid, lot):
    v = (lot.get("flags") or {}).get(cid)
    if v is None:
        return _na(cid, "no data source connected")
    return _fired(cid, (lot.get("flag_reasons") or {}).get(cid, CHECKS[cid].title_uz)) if v else _clear(cid)


# ------------------------------------------------------------------------------------------ context

@dataclass
class Context:
    by_buyer: dict = field(default_factory=lambda: defaultdict(list))
    by_winner: dict = field(default_factory=lambda: defaultdict(list))
    risky: set = field(default_factory=set)
    has_risky: bool = False
    reputation: dict = field(default_factory=lambda: defaultdict(list))   # firm -> [(date, past score)]


def _day(lot):
    return _date(lot.get("award_date") or lot.get("published"))


def build_context(lots, risky=None):
    ctx = Context()
    for lot in lots:
        if _present(lot.get("buyer_id")):
            ctx.by_buyer[str(lot["buyer_id"])].append(lot)
        if _present(lot.get("winner_id")):
            ctx.by_winner[str(lot["winner_id"])].append(lot)
    if risky is not None:
        ctx.has_risky, ctx.risky = True, {str(x) for x in risky}
    return ctx


def _earlier(rows, lot, days):
    day = _day(lot)
    if day is None:
        return None
    out = []
    for r in rows:
        rd = _day(r)
        if r is lot or r.get("lot_id") == lot.get("lot_id") or rd is None:
            continue
        if rd < day and (day - rd).days <= days:
            out.append(r)
    return out


# ------------------------------------------------------------------------------------------ checks

def check_A1(lot, ctx):
    n = _num(lot.get("n_bidders"))
    if n is None or n < 1:
        return _na("A1", "number of bidders unknown")
    if n <= A1_MAX_BIDDERS:
        return _fired("A1", f"Savdoda atigi {int(n)} ishtirokchi qatnashgan.", {"n_bidders": int(n)})
    return _clear("A1")


def check_A3(lot, ctx):
    method = lot.get("method")
    pub, deadline = _date(lot.get("published")), _date(lot.get("bid_deadline"))
    if method not in MIN_WORKING_DAYS:
        return _na("A3", f"no minimum known for method {method!r}")
    if pub is None or deadline is None or deadline < pub:
        return _na("A3", "announcement date or bid deadline unknown")
    wd, low = working_days(pub, deadline), MIN_WORKING_DAYS[method]
    if wd < low:
        return _fired("A3", f"Takliflar uchun {wd} ish kuni berilgan, kamida {low} kerak.",
                      {"working_days": wd, "minimum": low})
    return _clear("A3")


def check_C1(lot, ctx):
    """Related persons: the same director or founder (a person) behind two bidders of one lot.
    persons: {bidder_id: set of names}; a link to the procurement commission comes from the flag (Committee data)."""
    flag = (lot.get("flags") or {}).get("C1")
    if flag:
        return _fired("C1", (lot.get("flag_reasons") or {}).get("C1", CHECKS["C1"].title_uz))
    persons = lot.get("persons") or {}
    bids = [str(b["bidder_id"]) for b in (lot.get("bids") or []) if not b.get("is_disqualified")]
    known = [b for b in bids if b in persons]
    if len(known) < 2:
        return _na("C1", "owners and directors of the bidders unknown") if flag is None else _clear("C1")
    seen = {}
    for b in known:
        for name in persons[b]:
            if name in seen and seen[name] != b:
                return _fired("C1", "Ikki ishtirokchining rahbari yoki ta’sischisi bir shaxs.", {"bidders": [seen[name], b]})
            seen[name] = b
    return _clear("C1")


def check_C2(lot, ctx):
    contacts = lot.get("contacts") or {}
    bids = [b for b in (lot.get("bids") or []) if not b.get("is_disqualified")]
    if len([b for b in bids if str(b["bidder_id"]) in contacts]) < 2:
        return _na("C2", "bidder contacts not connected")
    seen = {}
    for b in bids:
        for kind, value in (contacts.get(str(b["bidder_id"])) or {}).items():
            if not value:
                continue
            key = (kind, str(value).strip().lower())
            if key in seen and seen[key] != str(b["bidder_id"]):
                return _fired("C2", f"Ikki ishtirokchida umumiy {kind} bor.", {"kind": kind})
            seen[key] = str(b["bidder_id"])
    return _clear("C2")


def check_C7(lot, ctx):
    times = sorted((_time(b.get("submitted_at")), str(b["bidder_id"])) for b in (lot.get("bids") or [])
                   if _time(b.get("submitted_at")))
    if len(times) < 2:
        return _na("C7", "bid submission times unknown")
    gaps = [((t2 - t1).total_seconds(), a, b) for (t1, a), (t2, b) in zip(times, times[1:]) if a != b]
    if not gaps:
        return _clear("C7")
    gap = min(g for g, _, _ in gaps)
    if gap <= C7_MINUTES * 60:
        return _fired("C7", f"Ikki ishtirokchi taklifini {gap / 60:.1f} daqiqa farq bilan topshirgan.",
                      {"gap_seconds": gap})
    return _clear("C7")


def check_D1(lot, ctx):
    reg, day = _date(lot.get("winner_registered")), _date(lot.get("award_date"))
    if reg is None or day is None:
        return _na("D1", "winner registration date unknown")
    if reg > day:
        return _na("D1", "registration date after the award (data error)")
    months = (day - reg).days / 30.44
    cap, price = _num(lot.get("winner_charter_capital")), _num(lot.get("win_price"))
    if months < D1_NEW and cap is not None and price is not None and price > cap:
        return _fired("D1", f"G‘olib {months:.0f} oy oldin tuzilgan, shartnoma ustav fondidan katta.",
                      {"months": months}, points=8)
    if months < D1_YOUNG:
        return _fired("D1", f"G‘olib {months:.0f} oy oldin tuzilgan.", {"months": months}, points=4)
    return _clear("D1")


def check_D2(lot, ctx):
    flag = (lot.get("flags") or {}).get("D2")
    v = lot.get("winner_activity_matches")
    if flag is None and v is None:
        return _na("D2", "winner activity code unknown")
    if flag or v is False:
        return _fired("D2", "G‘olibning faoliyat turi (IFUT) xarid predmetiga mos emas.")
    return _clear("D2")


def check_D4(lot, ctx):
    if not ctx.has_risky:
        return _na("D4", "tax risk list not connected")
    if not _present(lot.get("winner_id")):
        return _na("D4", "winner unknown")
    return _fired("D4", "G‘olib soliq xavfi ro‘yxatida.") if str(lot["winner_id"]) in ctx.risky else _clear("D4")


def check_D5(lot, ctx):
    if not _present(lot.get("winner_id")) or not _present(lot.get("buyer_id")):
        return _na("D5", "winner or buyer unknown")
    prior = _earlier(ctx.by_buyer.get(str(lot["buyer_id"]), []), lot, D5_DAYS)
    if prior is None:
        return _na("D5", "date unknown")
    done = [r for r in prior if _present(r.get("winner_id"))] + [lot]
    if len(done) < D5_MIN_LOTS:
        return _na("D5", f"buyer has fewer than {D5_MIN_LOTS} awarded lots in 12 months")
    mine = sum(1 for r in done if str(r["winner_id"]) == str(lot["winner_id"]))
    share = mine / len(done)
    if share > D5_SHARE:
        return _fired("D5", f"So‘nggi 12 oyda buyurtmachining {len(done)} ta xaridining {mine} tasini "
                            f"({100 * share:.0f}%) shu firma yutgan.", {"share": share, "lots": len(done)})
    return _clear("D5")


def check_D7(lot, ctx):
    cap = _num(lot.get("winner_capacity"))
    if cap is None or not _present(lot.get("winner_id")):
        return _na("D7", "firm budget (capacity) not connected")
    prior = _earlier(ctx.by_winner.get(str(lot["winner_id"]), []), lot, D7_DAYS) or []
    load = sum(_num(r.get("win_price")) or 0 for r in prior) + (_num(lot.get("win_price")) or 0)
    if load > cap:
        return _fired("D7", f"Firmaning 12 oydagi shartnomalari {load:,.0f} so‘m, imkoniyati {cap:,.0f} so‘m."
                      .replace(",", " "), {"load": load, "capacity": cap, "contracts": len(prior) + 1})
    return _clear("D7")


def check_D8(lot, ctx):
    if not _present(lot.get("winner_id")):
        return _na("D8", "winner unknown")
    day = _day(lot)
    past = [s for d, s in ctx.reputation.get(str(lot["winner_id"]), [])
            if day and d and d < day and (day - d).days <= D8_DAYS]
    if not past:
        return _na("D8", "no earlier scored tenders of this firm")
    avg = sum(past) / len(past)
    for threshold, pts in D8_STEPS:
        if avg >= threshold:
            return _fired("D8", f"Firmaning oldingi {len(past)} ta tenderdagi o‘rtacha bali {avg:.0f}.",
                          {"average": avg, "tenders": len(past)}, points=pts)
    return _clear("D8")


def check_B3(lot, ctx):
    w, f = _num(lot.get("win_price")), _num(lot.get("contract_price_final"))
    if w is None or f is None or w <= 0 or f <= 0:
        return _na("B3", "final contract price unknown")
    k = f / w
    if any(abs(k - m) / m < .001 for m in (10, 100, 1000)):
        return _na("B3", "decimal typo in the agreement sum (data quality)")
    if k > 1 + B3_RISE:
        return _fired("B3", f"Shartnoma summasi imzodan keyin {100 * (k - 1):.0f}% oshgan (chegara 10%).",
                      {"ratio": k})
    return _clear("B3")


def check_B5(lot, ctx):
    n, ext = _num(lot.get("n_agreements")), lot.get("term_extended")
    if n is None and ext is None:
        return _na("B5", "contract amendments unknown")
    if (n or 0) >= 2 or ext:
        return _fired("B5", "Shartnomaga 2 va undan ortiq qo‘shimcha kelishuv tuzilgan yoki muddat uzaytirilgan.",
                      {"n_agreements": n, "term_extended": bool(ext)})
    return _clear("B5")


CHECK_FUNCS = {cid: globals().get(f"check_{cid}") or (lambda lot, ctx, _c=cid: _flag(_c, lot)) for cid in CHECKS}


# ------------------------------------------------------------------------------------------ scoring

def _phase(results, phase):
    rows = [r for r in results if r["phase"] == phase]
    fired = sorted((r for r in rows if r["status"] == "fired"), key=lambda r: (-r["points"], r["id"]))
    return {"score": min(100, sum(r["points"] for r in fired)), "fired": fired,
            "computed": [r["id"] for r in rows if r["status"] != "na"],
            "not_computable": {r["id"]: r["why"] for r in rows if r["status"] == "na"}}


def score_lot(lot, ctx=None, only=None):
    ctx = ctx or Context()
    results = [CHECK_FUNCS[cid](lot, ctx) for cid in CHECKS if only is None or cid in only]
    return {"lot_id": lot.get("lot_id"), DURING: _phase(results, DURING), AFTER: _phase(results, AFTER)}


def score_lots(lots, risky=None):
    """Score in date order so that D8 (reputation) only uses earlier tenders of the firm."""
    lots = list(lots)
    ctx = build_context(lots, risky=risky)
    order = sorted(range(len(lots)), key=lambda i: _day(lots[i]) or dt.date.min)
    out = [None] * len(lots)
    for i in order:
        lot = lots[i]
        res = score_lot(lot, ctx)
        out[i] = res
        if _present(lot.get("winner_id")) and _day(lot):
            # Reputation keeps the higher of the two scores, without D8 itself so it cannot feed itself.
            own = res[DURING]["score"] - sum(f["points"] for f in res[DURING]["fired"] if f["id"] == "D8")
            ctx.reputation[str(lot["winner_id"])].append((_day(lot), max(own, res[AFTER]["score"])))
    return out
