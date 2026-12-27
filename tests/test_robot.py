"""Runs the whole robot against the stand-in from conftest.py."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from conftest import make_cfg

from robot.finnhub import PriceError
from robot.ledger import COLUMNS, LedgerError


def test_buys_the_budget_once_then_holds(world, cfg):
    report = world.act(cfg)
    assert (report["decision"], report["traded"], report["shares"]) == ("buy", True, Decimal("0.1"))
    world.now += timedelta(hours=1)
    assert world.act(cfg)["decision"] == "hold"
    assert world.trades() == ["2026-03-02T15:00:00+00:00,TEST,buy,0.100000000,100,no shares held"]


def test_never_spends_more_than_the_budget(world, cfg):
    world.price = 333.37
    report = world.act(cfg)
    assert Decimal("9.99") < report["shares"] * report["entry_price"] <= 10


def test_check_makes_no_trade_and_shows_the_newest_news(world, cfg):
    report = world.act(cfg, "check")
    assert (report["decision"], report["traded"]) == ("buy", False)
    assert [n["headline"] for n in report["news"]] == [f"Headline {n}" for n in range(10)]
    assert world.requests[-1] == (
        "/company-news",
        {"symbol": ["TEST"], "from": ["2026-02-27"], "to": ["2026-03-02"]},
    )
    assert world.trades() == []


@pytest.mark.parametrize(
    "price, decision",
    [(92.01, "hold"), (92, "sell"), (70.01, "sell"), (114.99, "hold"), (115, "sell"), (129.99, "sell")],
)
def test_sells_exactly_at_the_limits(world, cfg, price, decision):
    world.act(cfg)
    world.price = price
    report = world.act(cfg)
    assert report["decision"] == decision
    assert (report["shares"] == 0) == (decision == "sell")


@pytest.mark.parametrize("price", [50, 70, 130, 1000])
def test_a_possible_stock_split_waits_for_a_person(world, cfg, price):
    world.act(cfg)
    world.price = price
    report = world.act(cfg)
    assert report["decision"] == "hold" and "stock split" in report["reason"]
    assert world.act(cfg, "sell", "checked: the fall is real")["traded"]


def test_waits_after_a_sale_then_buys_with_what_is_left(world, cfg):
    world.act(cfg)
    world.price = 90
    world.act(cfg)
    world.now += timedelta(days=4)
    assert "waiting until" in world.act(cfg)["reason"]
    world.now += timedelta(days=3)
    report = world.act(cfg)
    assert report["decision"] == "buy"
    assert report["shares"] * 90 == Decimal("9.00")


def test_losses_can_never_exceed_the_budget(world):
    cfg = make_cfg(rebuy_after_days=0)
    for _ in range(14):
        world.price = 100
        world.act(cfg)
        world.price = 71
        report = world.act(cfg)
        world.now += timedelta(days=7)
    assert "below the $1 minimum" in world.act(cfg)["reason"]
    assert 0 < report["robot_usd"] < 1


def test_gains_do_not_raise_the_stake(world):
    cfg = make_cfg(rebuy_after_days=0)
    world.act(cfg)
    world.price = 125
    world.act(cfg)
    world.now += timedelta(days=1)
    assert world.act(cfg)["shares"] * 125 == 10


def test_compares_with_buy_and_hold(world, cfg):
    world.act(cfg)
    world.price = 90
    world.act(cfg)
    world.price = 120
    report = world.act(cfg, "check")
    assert (report["robot_usd"], report["buy_and_hold_usd"]) == (Decimal("9.00"), Decimal("12.00"))


@pytest.mark.parametrize("command", ["trade", "sell"])
@pytest.mark.parametrize(
    "case, words",
    [("off", "switched off"), ("closed", "market is closed"), ("old", "too old"), ("limit", "daily trade limit")],
)
def test_no_trade_when_blocked(world, cfg, command, case, words):
    world.act(cfg)
    world.price = 80  # past the stop loss
    if case == "off":
        cfg = make_cfg(enabled=False)
    elif case == "closed":
        world.now = datetime(2026, 3, 2, 21, 0, tzinfo=timezone.utc)
    elif case == "old":
        world.price_age = timedelta(minutes=16)
    elif case == "limit":
        cfg = make_cfg(max_trades_per_day=1)
    report = world.act(cfg, command, "test")
    assert report["decision"] == "hold" and words in report["reason"]
    assert len(world.trades()) == 1


@pytest.mark.parametrize(
    "utc, is_open",
    [
        ("2026-03-02T14:29", False),  # winter: New York opens at 14:30 UTC
        ("2026-03-02T14:30", True),
        ("2026-03-02T20:59", True),
        ("2026-07-01T13:29", False),  # summer: 13:30 UTC
        ("2026-07-01T13:30", True),
        ("2026-07-01T20:00", False),
        ("2026-07-04T15:00", False),  # Saturday
        ("2026-12-24T17:59", True),  # closes early, at 13:00 in New York
        ("2026-12-24T18:00", False),
        ("2026-12-25T15:00", False),  # holiday
    ],
)
def test_market_hours_follow_new_york(world, cfg, utc, is_open):
    world.now = datetime.fromisoformat(utc).replace(tzinfo=timezone.utc)
    assert world.act(cfg)["traded"] == is_open


def test_early_sale(world, cfg):
    assert world.act(cfg, "sell", "bad news")["reason"] == "there is nothing to sell"
    world.act(cfg)
    report = world.act(cfg, "sell", 'said "stop", then\nmore')
    assert report["traded"] and report["shares"] == 0
    assert world.act(cfg, "check")["shares"] == 0  # the quoted reason reads back


def test_problems_with_the_price_source_stop_the_robot(world, cfg):
    with pytest.raises(PriceError, match="no price for NOPE"):
        world.act(make_cfg(symbol="NOPE"))
    world.status = 401
    with pytest.raises(PriceError, match="401"):
        world.act(cfg)
    assert world.trades() == []


def test_switching_stock_with_old_trades_is_refused(world, cfg):
    world.act(cfg)
    with pytest.raises(LedgerError, match="trades.csv is for TEST"):
        world.act(make_cfg(symbol="NOPE"))


@pytest.mark.parametrize(
    "line",
    [
        "2026-03-02T15:00:00+00:00,TEST,sell,0.1,100,nothing held",
        "2026-03-02T15:00:00+00:00,TEST,short,0.1,100,x",
        "2026-03-02T15:00:00+00:00,TEST,buy,-0.1,100,x",
        "2026-03-02T15:00:00+00:00,TEST,buy,NaN,100,x",
        "2026-03-02T15:00:00,TEST,buy,0.1,100,no time zone",
        "2026-03-02T15:00:00+00:00,TEST,buy,0.1",
        "<<<<<<< HEAD",
    ],
)
def test_damaged_record_stops_the_robot(world, cfg, line):
    world.path.write_text(",".join(COLUMNS) + "\n" + line + "\n")
    with pytest.raises(LedgerError):
        world.act(cfg)
    assert world.trades() == [line]
