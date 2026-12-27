"""The playback of 2026: it must never show the future, and a decision must stay as it was made."""

import copy
from datetime import date, datetime, time, timedelta

import pytest

from robot import replay
from robot.forecast import ForecastError
from robot.ledger import NEW_YORK

ANSWER = {"up": 50, "low": -3.0, "high": 3.0, "action": "hold", "usd": None, "lessons": "", "reason": "x"}


@pytest.fixture
def market():
    first = date(2025, 6, 2)
    days = [(first + timedelta(n)) for n in range(600) if (first + timedelta(n)).weekday() < 5]
    days = [d.isoformat() for d in days if d <= date(2026, 12, 24)]
    price = {d: [100 + i % 7, 109 + i % 7, 95, 100 + (i * 3) % 7] for i, d in enumerate(days)}
    others = {s: {d: 50 + (i * k) % 5 for i, d in enumerate(days)} for k, s in enumerate(("SPY", "ENPH", "NXT"), 1)}
    news = [
        {"at": datetime.combine(date.fromisoformat(d), t, NEW_YORK).timestamp(), "headline": h + d, "summary": ""}
        for d in days
        for t, h in ((time(8, 0), "First Solar early "), (time(8, 50), "First Solar late "))
    ]
    return replay.Market(days, price, others, news, ["2026-02-24"])


def spoil(market, day):
    """The same market, with everything from this day's 08:45 on changed."""
    m = copy.deepcopy(market)
    for d in m.days:
        if d >= day:
            m.price[d] = [1, 2, 0.5, 1.5]
            for prices in m.others.values():
                prices[d] = 1
    for n in m.news:
        if n["at"] >= datetime.combine(date.fromisoformat(day), time(8, 45), NEW_YORK).timestamp():
            n["headline"] = "First Solar FUTURE"
    return m


@pytest.mark.parametrize("name", ["practice", "with-1"])
def test_no_morning_depends_on_the_future(market, name):
    rows = []
    for n, day in enumerate(market.stops(name)):
        seen, spoiled = replay.morning(market, name, rows), replay.morning(spoil(market, day), name, rows)
        assert seen == spoiled and "FUTURE" not in seen
        assert f"First Solar early {day}" in seen and f"First Solar late {day}" not in seen
        rows.append({"day": day, **{k: str(v or "") for k, v in ANSWER.items()}})
        if n % 9 == 3:
            rows[-1] |= {"action": "buy", "usd": "1"}
    assert replay.morning(market, name, rows).startswith("FINISHED")


def test_practice_and_test_do_not_overlap(market):
    assert max(market.stops("practice")) < "2026-11-01" <= min(market.stops("with-1"))
    assert "2026-02-25" in market.stops("practice")  # the morning after earnings


def test_decisions_are_locked_in_order_and_money_is_limited(market, tmp_path):
    def decide(**changes):
        replay.decide(market, "a", ANSWER | changes, tmp_path)

    decide(action="buy", usd=6.0)
    with pytest.raises(replay.ReplayError, match="only"):
        decide(action="buy", usd=6.0)
    with pytest.raises(replay.ReplayError, match="at least"):
        decide(action="sell", usd=0.5)
    with pytest.raises(ForecastError):
        decide(up=0)
    decide(action="sell", usd=99.0)
    rows = replay.read("a", tmp_path)
    assert [r["day"] for r in rows] == market.stops("a")[:2]
    first, second = (market.price[r["day"]][0] for r in rows)
    cash, shares = replay.account(market, rows, rows[-1]["day"])
    assert cash == pytest.approx(4 + 6 * second / first, abs=1e-5) and shares == pytest.approx(0, abs=1e-6)


def test_score_separates_timing_from_simply_owning_less(market, tmp_path):
    for _ in market.stops("half"):
        replay.decide(market, "half", ANSWER | {"action": "hold"}, tmp_path)
    nothing = replay.score(market, "half", tmp_path)
    assert (nothing["ends_with_usd"], nothing["average_share_in_stock_pct"], nothing["gain_from_timing_pct"]) == (10, 0, 0)

    replay.decide(market, "all", ANSWER | {"action": "buy", "usd": 10.0}, tmp_path)
    everything = replay.score(market, "all", tmp_path)
    assert everything["ends_with_usd"] == everything["just_holding_usd"]
    assert everything["gain_from_timing_pct"] == pytest.approx(0, abs=1e-6)
    assert everything["finished"] is False
