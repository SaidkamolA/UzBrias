"""Scoring as in the presentation: two separate 0-100 scores, 14 + 4 checks, no levels."""
import datetime as dt

import pytest

from bidrig import rules as R


def fired(res, phase=R.DURING):
    return {f["id"] for f in res[phase]["fired"]}


def test_two_scores_each_sum_to_exactly_100():
    assert len(R.PHASE_CHECKS[R.DURING]) == 14 and len(R.PHASE_CHECKS[R.AFTER]) == 4
    assert sum(c.points for c in R.PHASE_CHECKS[R.DURING]) == 100
    assert sum(c.points for c in R.PHASE_CHECKS[R.AFTER]) == 100
    pts = {c.id: c.points for c in R.CHECKS.values()}
    assert pts == {"A1": 8, "C1": 12, "A3": 4, "C2": 8, "A4": 8, "C6": 8, "B4": 8, "C7": 6, "D1": 8, "D4": 4,
                   "D2": 4, "D7": 8, "D8": 8, "D5": 6, "B3": 30, "C4": 25, "C8": 30, "B5": 15}


def test_missing_inputs_are_not_computed_not_zero_risk():
    res = R.score_lot({"lot_id": "x"})
    for phase in (R.DURING, R.AFTER):
        assert res[phase]["score"] == 0 and res[phase]["computed"] == []
    assert len(res[R.DURING]["not_computable"]) == 14 and len(res[R.AFTER]["not_computable"]) == 4


def test_all_after_checks_fire_to_100():
    flags = {k: True for k in ("A4", "B4", "C1", "C4", "C6", "C8", "D2")}
    lot = {"flags": flags, "n_bidders": 2, "contract_price_final": 200, "win_price": 100, "n_agreements": 3}
    res = R.score_lot(lot)
    assert res[R.AFTER]["score"] == 100
    assert fired(res) >= {"A1", "A4", "B4", "C1", "C6", "D2"}


@pytest.mark.parametrize("n,state", [(1, True), (2, True), (3, False)])
def test_a1_minimal_participants(n, state):
    assert (fired(R.score_lot({"n_bidders": n}, only={"A1"})) == {"A1"}) == state


def test_a3_unrealistic_deadline_construction():
    short = {"method": "construction", "published": "2026-12-02", "bid_deadline": "2026-12-04"}   # 2 WD
    ok = {"method": "construction", "published": "2026-12-02", "bid_deadline": "2026-12-10"}      # 5 WD (8 Dec off)
    assert fired(R.score_lot(short, only={"A3"})) == {"A3"}
    assert fired(R.score_lot(ok, only={"A3"})) == set()


@pytest.mark.parametrize("deadline,fires", [("2026-03-17", False), ("2026-03-16", True)])
def test_a3_tender_12_working_days(deadline, fires):
    lot = {"method": "tender", "published": "2026-02-27", "bid_deadline": deadline}
    assert (fired(R.score_lot(lot, only={"A3"})) == {"A3"}) == fires


def test_c7_submission_minutes():
    def lot(sec):
        return {"bids": [{"bidder_id": "a", "submitted_at": "2026-11-01 10:00:00"},
                         {"bidder_id": "b", "submitted_at": f"2026-11-01 10:{sec // 60:02d}:{sec % 60:02d}"}]}
    assert fired(R.score_lot(lot(299), only={"C7"})) == {"C7"}
    assert fired(R.score_lot(lot(301), only={"C7"})) == set()
    dates_only = {"bids": [{"bidder_id": "a", "submitted_at": "2026-11-01"},
                           {"bidder_id": "b", "submitted_at": "2026-11-01"}]}
    assert R.score_lot(dates_only, only={"C7"})[R.DURING]["computed"] == []


def test_c2_shared_phone():
    lot = {"bids": [{"bidder_id": "a"}, {"bidder_id": "b"}],
           "contacts": {"a": {"phone": "+998 90 1"}, "b": {"phone": "+998 90 1"}}}
    assert fired(R.score_lot(lot, only={"C2"})) == {"C2"}


def test_d1_steps():
    # under 6 months and charter capital >= half of the starting price -> 8; under 12 months -> 4
    lot = {"award_date": "2026-06-01", "winner_registered": "2026-03-01", "start_price": 100, "winner_charter_capital": 50}
    assert R.score_lot(lot, only={"D1"})[R.DURING]["score"] == 8
    lot["winner_charter_capital"] = 10
    assert R.score_lot(lot, only={"D1"})[R.DURING]["score"] == 4
    lot["winner_registered"] = "2025-05-01"
    assert R.score_lot(lot, only={"D1"})[R.DURING]["score"] == 0


def _lots(winners, buyer="B"):
    return [{"lot_id": str(i), "buyer_id": buyer, "winner_id": w, "win_price": 100,
             "award_date": (dt.date(2026, 1, 1) + dt.timedelta(days=10 * i)).isoformat()}
            for i, w in enumerate(winners)]


def test_d5_constant_winner():
    res = R.score_lots(_lots("WWWWWW"))
    assert "D5" not in fired(res[3])            # only 4 lots so far: not computed
    assert "D5" in fired(res[5])                # 6/6 won by W
    res = R.score_lots(_lots("WWWVVW"))
    assert "D5" not in fired(res[5])            # W has 4/6 = 67%


def test_d7_capacity():
    lots = _lots("WWW")
    for lot in lots:
        lot["winner_capacity"] = 250
    res = R.score_lots(lots)
    assert "D7" not in fired(res[1]) and "D7" in fired(res[2])          # 12-month wins 300 > 250
    lot = {"winner_id": "W", "win_price": 100, "winner_capacity": 250, "winner_open_load": 200}
    assert fired(R.score_lot(lot, only={"D7"})) == {"D7"}               # this lot + unpaid active contracts


def test_d8_reputation_from_earlier_lots_without_d8():
    lots = _lots("WWW")
    lots[0]["flags"] = {"C1": True, "A4": True, "C6": True}            # 28 points on the first lot
    res = R.score_lots(lots)
    assert "D8" in res[0][R.DURING]["not_computable"]
    assert {f["id"]: f["points"] for f in res[1][R.DURING]["fired"]}.get("D8") == 4    # average 28 -> 4
    lots[2]["winner_linked"] = {"V"}
    res = R.score_lots(lots, decisions=[("V", "2026-01-05")])           # confirmed case of a linked firm
    assert {f["id"]: f["points"] for f in res[2][R.DURING]["fired"]}.get("D8") == 8


def test_d4_register_with_dates():
    ctx = R.build_context([], risky={"W": [("2026-01-01", "2026-03-01")]})
    assert fired(R.score_lot({"winner_id": "W", "award_date": "2026-02-01"}, ctx, only={"D4"})) == {"D4"}
    assert fired(R.score_lot({"winner_id": "W", "award_date": "2026-04-01"}, ctx, only={"D4"})) == set()


def test_d4_register():
    ctx = R.build_context([], risky=["W"])
    assert fired(R.score_lot({"winner_id": "W"}, ctx, only={"D4"})) == {"D4"}


@pytest.mark.parametrize("final,state", [(111, "fired"), (110, "clear"), (1000, "na")])
def test_b3_rise_and_typos(final, state):
    res = R.score_lot({"win_price": 100, "contract_price_final": final}, only={"B3"})[R.AFTER]
    got = "fired" if res["fired"] else ("clear" if res["computed"] else "na")
    assert got == state


def test_b5_agreements_or_extension():
    assert fired(R.score_lot({"n_agreements": 2}, only={"B5"}), R.AFTER) == {"B5"}
    assert fired(R.score_lot({"n_agreements": 1, "term_extended": True}, only={"B5"}), R.AFTER) == {"B5"}
    assert fired(R.score_lot({"n_agreements": 1, "term_extended": False}, only={"B5"}), R.AFTER) == set()
