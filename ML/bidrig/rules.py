"""UzBrias scoring, as in the presentation (slides «Tender davomida» and «Tenderdan keyin»).

Every lot gets TWO separate scores, each 0-100. There are no levels: lots are ranked by score.

    1. During the tender (from the notice until the contract is signed), 14 checks, together exactly 100
    2. After the tender (contract execution),                            4 checks, together exactly 100

These are the defaults. Checks can be switched off, their points and the thresholds below changed for all
tenders at once (bidrig.criteria, saved as criteria.json next to the artifacts); a switched-off check does not
run at all. A phase score is still capped at 100.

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
    winner_open_load (unpaid part of the firm's other active contracts), contract_price,
    persons: {bidder_id: set of founder/director ids}, commission: set of commission member ids,
    winner_linked: set of firms sharing a founder or director with the winner (D8),
    contacts: {bidder_id: {"phone", "address", "email", "ip": value or list}},
    documents: {bidder_id: [(file_author, text_simhash hex)]}, subcontractors: [firm ids],
    communications: [{"a", "b", "from", "to", "n"}] (operator answers within a lawful investigation),
    flags: {"A4"|"B4"|"C1"|"C4"|"C6"|"C8"|"D2": bool}, flag_reasons: {id: text}
Batch context (build_context): lots of each buyer and winner, the tax risk list (with dates when known),
inspector decisions, and the reputation (D8): the average during-tender score, without D8, of the lots
the firm or its linked firms bid on in the 24 months before.
"""
from __future__ import annotations

import datetime as dt
from bisect import bisect_right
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
    enabled: bool = True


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
DEFAULT_CHECKS = dict(CHECKS)
# Checks that run, by phase. Rebuilt in place by refresh() (bidrig.criteria), so imports of the dict stay valid.
PHASE_CHECKS = {DURING: [], AFTER: []}


def refresh():
    for p in PHASE_CHECKS:
        PHASE_CHECKS[p][:] = [c for c in CHECKS.values() if c.phase == p and c.enabled]


refresh()

# Thresholds (slide wording in brackets)
A1_MAX_BIDDERS = 2            # «ishtirokchilar soni minimal (2 ta)»: 1 or 2 bidders
C7_MINUTES = 5                # «+- 5 daqiqa»; on 3 000 construction lots this fires in 23% (1 minute: 5.7%)
D1_YOUNG, D1_NEW = 12, 6      # months
D1_CAPITAL_SHARE = .5         # full D1 points: younger than D1_NEW and charter capital >= this share of the lot
D5_SHARE, D5_DAYS, D5_MIN_LOTS = .70, 365, 5
D7_DAYS = 365                 # contracts won in the last 12 months count as the current load
D8_DAYS = 730
D8_HIGH, D8_LOW = 50, 25      # average earlier score: >= HIGH -> full D8 points, >= LOW -> half
B3_RISE = .10
B5_MIN_AGREEMENTS = 2
B4_MARKUP = 1.5              # starting price at least 1.5 x market price
C6_SIMHASH_BITS = 3          # documents of two bidders: same author, or text simhash within 3 bits
C8_MIN_CONTACTS = 10         # calls + messages between two bidders over the lot period
# Minimum working days for bids. The law sets them for tender/selection/auction; construction tenders on
# tender.mc.uz have their own rules, so there only an unrealistic period (< 5 working days) fires.
MIN_WORKING_DAYS = {"tender": 12, "selection": 5, "auction": 5, "construction": 5}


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


def working_days(start, end, holidays=()):
    """Working days (Mon-Fri) from the announcement day (inclusive) to the deadline day (exclusive)."""
    return int(np.busday_count(_date(start), _date(end), holidays=[_date(h) for h in holidays]))


def add_months(day, months):
    y, m = day.year + (day.month - 1 + months) // 12, (day.month - 1 + months) % 12 + 1
    last = [31, 29 if y % 4 == 0 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1]
    return dt.date(y, m, min(day.day, last))


def _values(v):
    if isinstance(v, (list, tuple, set, frozenset)):
        return [x for x in v if _present(x)]
    return [v] if _present(v) else []


def months(days):
    """Days of a window as months for the reason texts (365 -> 12, 730 -> 24)."""
    return round(days / 30.44)


def half(cid):
    """The lower step of D1 and D8: half of the check's points (4 of the default 8)."""
    return max(1, round(CHECKS[cid].points / 2))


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
    risky: dict = field(default_factory=dict)     # firm -> [(listed_from, listed_to)], None = no dates known
    has_risky: bool = False
    decisions: list = field(default_factory=list)  # [(firm, date)] inspector decisions «confirmed»
    part: dict = field(default_factory=lambda: defaultdict(list))   # firm -> [(date, lot_id)] lots it bid on
    base: dict = field(default_factory=dict)       # lot_id -> during-tender score without D8
    _sorted: dict = field(default_factory=dict)    # (kind, key) -> (sorted dates, lots): window lookups in O(log n)

    def window(self, kind, key, start, end):
        """Lots of a buyer (kind="buyer") or a winner ("winner") with start < date <= end, by binary search,
        so real volumes (100k+ lots, buyers with thousands of lots) do not cost O(n²)."""
        idx = self._sorted.get((kind, key))
        if idx is None:
            rows = sorted(((d, i, r) for i, r in enumerate((self.by_buyer if kind == "buyer" else self.by_winner)
                                                            .get(key, [])) if (d := _day(r))), key=lambda x: x[:2])
            idx = self._sorted[(kind, key)] = ([d for d, _, _ in rows], [r for _, _, r in rows])
        days, rows = idx
        return rows[bisect_right(days, start):bisect_right(days, end)]

    def buyer_window(self, lot, start, end):
        """D5 in O(log n): awarded lots of the lot's buyer with start < date <= end (the lot itself included) ->
        (count, total value, count of the lot's winner, its value), from prefix sums per buyer and per winner."""
        buyer, winner = str(lot["buyer_id"]), str(lot["winner_id"])
        idx = self._sorted.get(("d5", buyer))
        if idx is None:
            rows = sorted(((d, i, r) for i, r in enumerate(self.by_buyer.get(buyer, []))
                           if _present(r.get("winner_id")) and (d := _day(r))), key=lambda x: x[:2])

            def prefix(items):
                days, cum = [], [0.0]
                for d, _, r in items:
                    days.append(d)
                    cum.append(cum[-1] + _d5_value(r))
                return days, cum
            per = defaultdict(list)
            for item in rows:
                per[str(item[2]["winner_id"])].append(item)
            idx = self._sorted[("d5", buyer)] = (prefix(rows), {w: prefix(v) for w, v in per.items()},
                                                 {r.get("lot_id") for _, _, r in rows if r.get("lot_id") is not None}
                                                 | {id(r) for _, _, r in rows})

        def span(days, cum):
            lo, hi = bisect_right(days, start), bisect_right(days, end)
            return hi - lo, cum[hi] - cum[lo]
        (all_days, all_cum), per, members = idx
        n, total = span(all_days, all_cum)
        n_mine, mine = span(*per[winner]) if winner in per else (0, 0.0)
        if id(lot) not in members and lot.get("lot_id") not in members:   # a lot scored outside its batch
            v = _d5_value(lot)
            n, total, n_mine, mine = n + 1, total + v, n_mine + 1, mine + v
        return n, total, n_mine, mine


def _d5_value(r):
    return _num(r.get("contract_price")) or _num(r.get("win_price")) or 0


def _day(lot):
    return _date(lot.get("award_date") or lot.get("published"))


def build_context(lots, risky=None, decisions=None):
    """risky: firm ids, or {firm: [(listed_from, listed_to)]}; decisions: [(firm, date)] confirmed cases."""
    ctx = Context()
    for lot in lots:
        if _present(lot.get("buyer_id")):
            ctx.by_buyer[str(lot["buyer_id"])].append(lot)
        if _present(lot.get("winner_id")):
            ctx.by_winner[str(lot["winner_id"])].append(lot)
        day = _day(lot)
        firms = {str(b["bidder_id"]) for b in lot.get("bids") or []}
        if _present(lot.get("winner_id")):
            firms.add(str(lot["winner_id"]))
        for f in firms:
            if day:
                ctx.part[f].append((day, lot.get("lot_id")))
    if risky is not None:
        ctx.has_risky = True
        ctx.risky = ({str(k): v for k, v in risky.items()} if isinstance(risky, dict)
                     else {str(x): None for x in risky})
    ctx.decisions = [(str(f), _date(d)) for f, d in decisions or []]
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
    """Related persons: the same director or founder behind two bidders of one lot, or a bidder's director or
    founder sitting on the lot's procurement commission. persons: {bidder_id: set of person ids}."""
    flag = (lot.get("flags") or {}).get("C1")
    if flag:
        return _fired("C1", (lot.get("flag_reasons") or {}).get("C1", CHECKS["C1"].title_uz))
    persons = lot.get("persons") or {}
    bids = [str(b["bidder_id"]) for b in (lot.get("bids") or []) if not b.get("is_disqualified")]
    known = [b for b in bids if b in persons]
    commission = set(lot.get("commission") or ())
    for b in known:
        if persons[b] & commission:
            return _fired("C1", "Ishtirokchining rahbari yoki ta’sischisi xarid komissiyasi a’zosi.", {"bidder": b})
    if len(known) < 2 and not (known and commission):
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
            for v in _values(value):
                key = (kind, str(v).strip().lower())
                if key in seen and seen[key] != str(b["bidder_id"]):
                    return _fired("C2", f"Ikki ishtirokchida umumiy {kind} bor.", {"kind": kind})
                seen[key] = str(b["bidder_id"])
    return _clear("C2")


def check_C6(lot, ctx):
    docs = lot.get("documents")
    if docs is None:
        return _flag("C6", lot)
    bids = [str(b["bidder_id"]) for b in (lot.get("bids") or []) if not b.get("is_disqualified")]
    known = [b for b in dict.fromkeys(bids) if docs.get(b)]
    if len(known) < 2:
        return _na("C6", "bid documents of at least two bidders unknown")
    for i, a in enumerate(known):
        for b in known[i + 1:]:
            for au1, h1 in docs[a]:
                for au2, h2 in docs[b]:
                    if _present(au1) and au1 == au2:
                        return _fired("C6", "Ikki ishtirokchining hujjatlari bitta muallif tomonidan tayyorlangan.",
                                      {"bidders": [a, b], "author": au1})
                    try:
                        bits = bin(int(h1, 16) ^ int(h2, 16)).count("1")
                    except (TypeError, ValueError):
                        continue
                    if bits <= C6_SIMHASH_BITS:
                        return _fired("C6", "Ikki ishtirokchi hujjatlarining matni deyarli bir xil.",
                                      {"bidders": [a, b], "simhash_bits": bits})
    return _clear("C6")


def check_B4(lot, ctx):
    market, start = _num(lot.get("market_price")), _num(lot.get("start_price"))
    if market is None or start is None or market <= 0:
        return _flag("B4", lot)
    k = start / market
    if k >= B4_MARKUP:
        return _fired("B4", f"Boshlang‘ich narx bozor narxidan {k:.1f} barobar yuqori.", {"ratio": round(k, 2)})
    return _clear("B4")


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
    cap, start = _num(lot.get("winner_charter_capital")), _num(lot.get("start_price"))
    if add_months(reg, D1_NEW) > day and cap is not None and start is not None and cap >= D1_CAPITAL_SHARE * start:
        share = "yarmidan" if D1_CAPITAL_SHARE == .5 else f"{100 * D1_CAPITAL_SHARE:.0f}% idan"
        return _fired("D1", f"G‘olib {months:.0f} oy oldin tuzilgan va ustav fondi lot narxining {share} katta.",
                      {"months": round(months, 1)})
    if add_months(reg, D1_YOUNG) > day:
        return _fired("D1", f"G‘olib {months:.0f} oy oldin tuzilgan.", {"months": round(months, 1)}, points=half("D1"))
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
    w = str(lot["winner_id"])
    if w not in ctx.risky:
        return _clear("D4")
    spans, day = ctx.risky[w], _day(lot)
    if spans is None:   # list without dates: the firm is on it now
        return _fired("D4", "G‘olib soliq xavfi ro‘yxatida.")
    if day is None:
        return _na("D4", "award date unknown")
    for start, end in spans:
        if _date(start) and _date(start) <= day and (not _date(end) or _date(end) >= day):
            return _fired("D4", f"G‘olib bo‘lgan kuni firma soliq xavfi ro‘yxatida edi ({_date(start)} dan).")
    return _clear("D4")


def check_D5(lot, ctx):
    if not _present(lot.get("winner_id")) or not _present(lot.get("buyer_id")):
        return _na("D5", "winner or buyer unknown")
    day = _day(lot)
    if day is None:
        return _na("D5", "date unknown")
    # Window (award - 365 days; award], the current lot and same-day lots included; share by contract value.
    n, total, n_mine, mine = ctx.buyer_window(lot, day - dt.timedelta(days=D5_DAYS), day)
    if n < D5_MIN_LOTS:
        return _na("D5", f"buyer has fewer than {D5_MIN_LOTS} awarded lots in {months(D5_DAYS)} months")
    if total <= 0:
        return _na("D5", "contract values unknown")
    share = mine / total
    if share > D5_SHARE:
        return _fired("D5", f"So‘nggi {months(D5_DAYS)} oyda buyurtmachining {n} ta xaridi summasining {100 * share:.0f}% "
                            f"({n_mine} ta lot) shu firmaga tushgan.", {"share": round(share, 3), "lots": n})
    return _clear("D5")


def check_D7(lot, ctx):
    """Load above capacity. With contract data: this lot + the unpaid part of the firm's other active contracts
    (winner_open_load) against last year's revenue + extra financing (winner_capacity). Without it: the firm's
    contracts of the last 12 months."""
    cap = _num(lot.get("winner_capacity"))
    if cap is None or not _present(lot.get("winner_id")):
        return _na("D7", "firm budget (capacity) not connected")
    price = _num(lot.get("win_price")) or 0
    open_load = _num(lot.get("winner_open_load"))
    if open_load is not None:
        load, what = price + open_load, "faol shartnomalar qoldig‘i bilan"
    else:
        day = _day(lot)
        prior = [] if day is None else [   # earlier lots, at most D7_DAYS before (same as _earlier)
            r for r in ctx.window("winner", str(lot["winner_id"]), day - dt.timedelta(days=D7_DAYS + 1),
                                  day - dt.timedelta(days=1))
            if r is not lot and r.get("lot_id") != lot.get("lot_id")]
        load, what = sum(_num(r.get("win_price")) or 0 for r in prior) + price, f"{months(D7_DAYS)} oydagi shartnomalar"
    if load > cap:
        return _fired("D7", f"Firmaning yuki ({what}) {load:,.0f} so‘m, imkoniyati {cap:,.0f} so‘m."
                      .replace(",", " "), {"load": load, "capacity": cap})
    return _clear("D7")


def check_D8(lot, ctx):
    if not _present(lot.get("winner_id")):
        return _na("D8", "winner unknown")
    day = _day(lot)
    if day is None:
        return _na("D8", "date unknown")
    group = {str(lot["winner_id"])} | {str(x) for x in lot.get("winner_linked") or ()}
    since = day - dt.timedelta(days=D8_DAYS)
    hist = {lid for f in group for d, lid in ctx.part.get(f, [])
            if since <= d < day and lid != lot.get("lot_id") and lid in ctx.base}
    confirmed = [f for f, d in ctx.decisions if f in group and d and since <= d < day]
    if confirmed:
        return _fired("D8", f"Firma (yoki uning ta’sischisi / rahbari bilan bog‘liq firma) bo‘yicha {months(D8_DAYS)} oy ichida "
                            "inspektor qarori «tasdiqlandi».", {"firms": sorted(set(confirmed))})
    if not hist:
        return _na("D8", "no earlier tenders of this firm")
    avg = sum(ctx.base[x] for x in hist) / len(hist)
    for threshold, pts in ((D8_HIGH, CHECKS["D8"].points), (D8_LOW, half("D8"))):
        if avg >= threshold:
            return _fired("D8", f"Firmaning oldingi {len(hist)} ta tenderdagi o‘rtacha bali {avg:.0f}.",
                          {"average": round(avg, 1), "tenders": len(hist)}, points=pts)
    return _clear("D8")


def check_B3(lot, ctx):
    w, f = _num(lot.get("contract_price")) or _num(lot.get("win_price")), _num(lot.get("contract_price_final"))
    if w is None or f is None or w <= 0 or f <= 0:
        return _na("B3", "final contract price unknown")
    k = f / w
    if any(abs(k - m) / m < .001 for m in (10, 100, 1000)):
        return _na("B3", "decimal typo in the agreement sum (data quality)")
    if k > 1 + B3_RISE:
        return _fired("B3", f"Shartnoma summasi imzodan keyin {100 * (k - 1):.0f}% oshgan "
                            f"(chegara {100 * B3_RISE:.0f}%).",
                      {"ratio": k})
    return _clear("B3")


def check_B5(lot, ctx):
    n, ext = _num(lot.get("n_agreements")), lot.get("term_extended")
    if n is None and ext is None:
        return _na("B5", "contract amendments unknown")
    if (n or 0) >= B5_MIN_AGREEMENTS or ext:
        return _fired("B5", f"Shartnomaga {B5_MIN_AGREEMENTS} va undan ortiq qo‘shimcha kelishuv tuzilgan yoki "
                            "muddat uzaytirilgan.",
                      {"n_agreements": n, "term_extended": bool(ext)})
    return _clear("B5")


def check_C4(lot, ctx):
    subs = lot.get("subcontractors")
    if subs is None:
        return _flag("C4", lot)
    losers = {str(b["bidder_id"]) for b in lot.get("bids") or [] if not b.get("is_winner")}
    hit = sorted(losers & {str(s) for s in subs})
    if hit:
        return _fired("C4", "Yutqazgan ishtirokchi g‘olibga subpudratchi bo‘lgan.", {"subcontractors": hit})
    return _clear("C4")


def check_C8(lot, ctx):
    """Only operator answers obtained within a lawful investigation; a lot with no such request is not computed."""
    comms = lot.get("communications")
    if not comms:
        return _flag("C8", lot)
    pub, award = _date(lot.get("published")), _date(lot.get("award_date"))
    for c in comms:
        covers = pub and award and _date(c["from"]) <= pub and _date(c["to"]) >= award
        if covers and (_num(c.get("n")) or 0) >= C8_MIN_CONTACTS:
            return _fired("C8", f"Ikki ishtirokchi lot davomida {int(c['n'])} marta qo‘ng‘iroqlashgan yoki yozishgan "
                                "(operator javobi, qonuniy tekshiruv).", {"pair": [c["a"], c["b"]], "contacts": int(c["n"])})
    return _clear("C8")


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
    results = [CHECK_FUNCS[cid](lot, ctx) for cid, c in CHECKS.items() if c.enabled and (only is None or cid in only)]
    return {"lot_id": lot.get("lot_id"), DURING: _phase(results, DURING), AFTER: _phase(results, AFTER)}


# ------------------------------------------------------------------------------------------ final score and level
# The lot's final score (0-100) is what the inspection queue is sorted by:
#   rules = the higher of the two rule scores (during / after the tender)
#   with an ML signal p (0..1, bidrig.ml_signal):  score = (1 - ML_POINTS/100) * rules + ML_POINTS * p
#   without an ML signal (too few lots with price contrast): score = rules  (missing ML is never counted as 0)
ML_POINTS = 15
# Levels by the final score. Two strong checks (e.g. C1 12 + C2 8) reach "medium"; "urgent" needs several
# strong checks or a big after-tender signal (B3 30 + C8 30).
LEVELS = (("urgent", 60), ("high", 40), ("medium", 20), ("low", 0))
LEVEL_NAMES = {"urgent": ("Срочно", "Shoshilinch"), "high": ("Высокий", "Yuqori"),
               "medium": ("Средний", "O‘rta"), "low": ("Низкий", "Past")}


def combine(score_during, score_after, ml=None):
    """Final 0-100 score. ml: probability 0..1 or None. Returns (score, rules_part, ml_part)."""
    rules_score = max(score_during or 0, score_after or 0)
    if ml is None:
        return float(rules_score), float(rules_score), None
    rules_part = (1 - ML_POINTS / 100) * rules_score
    ml_part = ML_POINTS * float(ml)
    return round(rules_part + ml_part, 1), round(rules_part, 1), round(ml_part, 1)


def level(score):
    for name, low in LEVELS:
        if score is not None and score >= low:
            return name
    return "low"


def score_lots(lots, risky=None, decisions=None):
    """Two passes: the during-tender score without D8 for every lot, then D8 (reputation) from the lots the
    firm and its linked firms bid on in the 24 months before, so a score never feeds itself."""
    lots = list(lots)
    ctx = build_context(lots, risky=risky, decisions=decisions)
    without = set(CHECKS) - {"D8"}
    for lot in lots:
        ctx.base[lot.get("lot_id")] = score_lot(lot, ctx, only=without)[DURING]["score"]
    return [score_lot(lot, ctx) for lot in lots]
