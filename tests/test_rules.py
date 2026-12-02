"""Scoreboard v1.1 (bidrig/rules.py): caps, levels, legal edge cases."""
import datetime as dt

import pytest

from bidrig import rules as R


def ids(result):
    return {r["id"] for r in result["fired"]}


def test_scoreboard_has_21_checks_and_deck_caps():
    assert len(R.CHECKS) == 21
    assert R.GROUP_CAPS == {"A": 35, "B": 25, "C": 40, "D": 25}
    assert {c.id for c in R.CHECKS.values() if c.critical} == {"C1", "D3", "D6"}


def test_missing_inputs_are_not_computable_not_zero_risk():
    res = R.score_lot({"lot_id": "x"})
    assert res["score"] == 0 and res["level"] == "low"
    assert res["computed"] == []
    assert len(res["not_computable"]) == 21


@pytest.mark.parametrize("score,level", [(0, "low"), (24, "low"), (25, "medium"), (49, "medium"),
                                         (50, "high"), (100, "high")])
def test_level_bands(score, level):
    assert R.level_for(score, []) == level


def test_critical_check_forces_urgent_whatever_the_score():
    ctx = R.build_context([], dishonest=[{"firm_id": "F1", "start": "2026-01-01", "end": "2027-12-31"}])
    res = R.score_lot({"lot_id": "x", "winner_id": "F1", "award_date": "2026-05-05"}, ctx)
    assert ids(res) == {"D3"} and res["score"] == 15 and res["level"] == "urgent"


def test_ban_outside_its_dates_does_not_fire():
    ctx = R.build_context([], dishonest=[{"firm_id": "F1", "start": "2026-06-01", "end": "2027-12-31"}])
    res = R.score_lot({"winner_id": "F1", "award_date": "2026-05-05"}, ctx, only={"D3"})
    assert res["fired"] == [] and res["computed"] == ["D3"]


def test_group_cap_limits_one_group():
    flags = {"C1": True, "C2": True, "C4": True}
    lot = {"flags": flags, "bids": [{"bidder_id": "a", "price": 100, "is_winner": False},
                                    {"bidder_id": "b", "price": 90, "is_winner": True}],
           "start_price": 100, "win_price": 90}
    res = R.score_lot(lot)
    # C1 15 + C2 10 + C4 10 + C5 10 (cover bid at start price) = 45 -> capped at 40
    assert ids(res) == {"C1", "C2", "C4", "C5"}
    assert res["groups"]["C"] == 40 and res["score"] == 40 and res["level"] == "urgent"


def test_total_is_capped_at_100():
    results = [{"id": c, "group": c[0], "status": "fired", "points": R.CHECKS[c].points} for c in R.CHECKS]
    agg = R.aggregate(results)
    assert agg["groups"] == R.GROUP_CAPS and agg["score"] == 100


# ---------------------------------------------------------------- A3: legal deadlines (DX 53, 58, 66)

def test_working_days_skip_weekends_and_holidays():
    # Fri 2026-12-04 -> Wed 2026-12-09: Mon 7, Tue 8 is a holiday (Constitution day), Wed 9 -> 2 days
    assert R.working_days("2026-12-04", "2026-12-09") == 2


@pytest.mark.parametrize("deadline,fires", [("2026-03-17", False),   # exactly 12 working days
                                            ("2026-03-16", True)])   # 11 working days
def test_tender_minimum_12_working_days(deadline, fires):
    # published Fri 2026-02-27; 8 and 21 March 2026 fall on a weekend -> no effect
    lot = {"method": "tender", "published": "2026-02-27", "bid_deadline": deadline}
    wd = R.working_days("2026-02-27", deadline)
    res = R.score_lot(lot, only={"A3"})
    assert (wd < 12) == fires
    assert (ids(res) == {"A3"}) == fires


def test_tender_maximum_30_working_days():
    lot = {"method": "tender", "published": "2026-01-05", "bid_deadline": "2026-03-31"}
    assert ids(R.score_lot(lot, only={"A3"})) == {"A3"}


def test_selection_minimum_5_working_days():
    ok = {"method": "selection", "published": "2026-11-02", "bid_deadline": "2026-11-09"}   # 5 WD
    short = {"method": "selection", "published": "2026-11-02", "bid_deadline": "2026-11-06"}  # 4 WD
    assert R.score_lot(ok, only={"A3"})["fired"] == []
    assert ids(R.score_lot(short, only={"A3"})) == {"A3"}


def test_construction_deadline_has_no_procurement_law_minimum():
    lot = {"method": "construction", "published": "2026-12-02", "bid_deadline": "2026-12-03"}
    assert R.score_lot(lot, only={"A3"})["not_computable"]


# ---------------------------------------------------------------- A5: split purchase at the legal limit

def _sel(i, day, price):
    return {"lot_id": i, "method": "selection", "buyer_type": "budget", "buyer_id": "B", "category": "repair",
            "published": day, "start_price": price}


def test_split_purchase_reaching_the_limit_fires():
    limit = 6_000 * 412_000  # selection, budget buyer, before 01.09.2026
    lots = [_sel("1", "2026-05-01", limit * .6), _sel("2", "2026-05-20", limit * .5)]
    res = R.score_lots(lots)
    assert res[0]["fired"] == [] and ids(res[1]) >= {"A5"}


def test_split_purchase_below_limit_or_outside_window_is_clear():
    limit = 6_000 * 412_000
    lots = [_sel("1", "2026-03-01", limit * .6), _sel("2", "2026-05-20", limit * .5)]
    assert "A5" not in ids(R.score_lots(lots)[1])
    lots = [_sel("1", "2026-05-01", limit * .3), _sel("2", "2026-05-20", limit * .3)]
    assert "A5" not in ids(R.score_lots(lots)[1])


def test_brv_changes_on_1_september_2026():
    assert R.method_limit("selection", None, "budget", "2026-08-31") == 6_000 * 412_000
    assert R.method_limit("selection", None, "budget", "2026-09-01") == 6_000 * 440_000
    assert R.method_limit("selection", None, "budget", "2025-12-31") is None


# ---------------------------------------------------------------- B: price

def test_b1_needs_competition_and_price_weight():
    base = {"start_price": 100, "win_price": 99, "n_bidders": 3}
    assert ids(R.score_lot({**base, "method": "auction"}, only={"B1"})) == {"B1"}
    assert ids(R.score_lot({**base, "method": "tender", "price_weight": 30}, only={"B1"})) == set()
    assert R.score_lot({**base, "method": "tender"}, only={"B1"})["computed"] == []  # weight unknown
    assert ids(R.score_lot({**base, "method": "auction", "n_bidders": 1}, only={"B1"})) == set()


def test_b2_at_40_percent():
    assert ids(R.score_lot({"start_price": 100, "win_price": 60}, only={"B2"})) == {"B2"}
    assert ids(R.score_lot({"start_price": 100, "win_price": 61}, only={"B2"})) == set()


@pytest.mark.parametrize("final,state", [(111, "fired"), (110, "clear"), (1000, "na"), (100_000, "na")])
def test_b3_rise_and_decimal_typos(final, state):
    res = R.score_lot({"win_price": 100, "contract_price_final": final}, only={"B3"})
    got = "fired" if res["fired"] else ("clear" if res["computed"] else "na")
    assert got == state


# ---------------------------------------------------------------- C and D

def test_c3_rotation_inside_one_buyer():
    def lot(i, day, winner):
        return {"lot_id": i, "buyer_id": "B", "award_date": day, "winner_id": winner,
                "bids": [{"bidder_id": x, "price": 1} for x in "XYZ"]}
    lots = [lot("1", "2026-01-10", "X"), lot("2", "2026-02-10", "Y"), lot("3", "2026-03-10", "Z")]
    res = R.score_lots(lots)
    assert "C3" not in ids(res[1]) and "C3" in ids(res[2])


def test_c5_too_close_bids():
    bids = [{"bidder_id": i, "price": p} for i, p in zip("abc", (1000, 1001, 1002))]
    assert ids(R.score_lot({"bids": bids, "start_price": 2000}, only={"C5"})) == {"C5"}


def test_d1_new_firm_points():
    lot = {"award_date": "2026-06-01", "winner_registered": "2026-03-01", "win_price": 10,
           "winner_charter_capital": 1}
    assert R.score_lot(lot, only={"D1"})["score"] == 10
    lot["winner_charter_capital"] = 100
    assert R.score_lot(lot, only={"D1"})["score"] == 5
    lot["winner_registered"] = "2024-01-01"
    assert R.score_lot(lot, only={"D1"})["score"] == 0


def test_d5_uses_only_earlier_lots_of_the_same_buyer():
    lots = [{"lot_id": str(i), "buyer_id": "B", "winner_id": "W" if i < 9 else "V", "win_price": 1,
             "award_date": (dt.date(2026, 1, 1) + dt.timedelta(days=i)).isoformat()} for i in range(12)]
    res = R.score_lots(lots)
    assert res[9]["not_computable"]["D5"]           # only 9 earlier lots
    assert "D5" not in ids(res[10])                 # 10 earlier, W has 9/10 = 90% but winner is V
    lots[11]["winner_id"] = "W"
    assert "D5" in ids(R.score_lots(lots)[11])


def test_c5_ignores_bids_sitting_at_the_legal_floor():
    bids = [{"bidder_id": i, "price": p} for i, p in zip("abcd", (950, 950, 950, 951))]
    lot = {"bids": bids, "start_price": 1000, "floor_price": 950}
    assert R.score_lot(lot, only={"C5"})["fired"] == []            # bids bunched at the floor are normal
    lot["bids"][3]["price"] = 1000
    lot["win_price"] = 950
    assert ids(R.score_lot(lot, only={"C5"})) == {"C5"}             # but a loser exactly at start is a cover bid
