"""Runs the whole robot against the stand-in Alpaca from conftest.py."""

from datetime import timedelta
from decimal import Decimal

import pytest
from conftest import make_cfg

from robot import alpaca
from robot.__main__ import run
from robot.alpaca import Alpaca, AlpacaError


def act(cfg, command="trade", reason=None):
    return run(command, cfg, Alpaca(), reason)


def posts(fake):
    return [body for method, _, _, body in fake.requests if method == "POST"]


def test_only_the_paper_address_is_in_the_code():
    assert alpaca.TRADING == "https://paper-api.alpaca.markets"


def test_buys_the_budget_once_then_holds(fake, cfg):
    assert act(cfg)["decision"] == "buy"
    assert posts(fake) == [
        {
            "symbol": "TEST",
            "side": "buy",
            "type": "market",
            "time_in_force": "day",
            "client_order_id": "robot-TEST-2026-03-02-1",
            "notional": "10.00",
        }
    ]
    fake.now += timedelta(hours=1)
    assert act(cfg)["decision"] == "hold"
    assert len(fake.orders) == 1


def test_check_places_no_order_and_shows_news(fake, cfg):
    report = act(cfg, "check")
    assert report["decision"] == "buy"
    assert report["news"][0]["headline"] == "Test headline"
    assert posts(fake) == []


@pytest.mark.parametrize(
    "price, decision",
    [("92.01", "hold"), ("92", "sell"), ("80", "sell"), ("114.99", "hold"), ("115", "sell")],
)
def test_sells_exactly_at_the_limits(fake, cfg, price, decision):
    act(cfg)
    fake.price = Decimal(price)
    assert act(cfg)["decision"] == decision
    assert (fake.position == 0) == (decision == "sell")


def test_waits_after_a_sale_then_buys_with_what_is_left(fake, cfg):
    act(cfg)
    fake.price = Decimal(90)
    act(cfg)
    fake.now += timedelta(days=4)
    assert "waiting until" in act(cfg)["reason"]
    fake.now += timedelta(days=2)
    assert act(cfg)["decision"] == "buy"
    assert posts(fake)[-1]["notional"] == "9.00"


def test_losses_can_never_exceed_the_budget(fake):
    cfg = make_cfg(rebuy_after_days=0)
    for _ in range(10):  # the money runs out after four
        fake.price = Decimal(100)
        act(cfg)
        fake.price = Decimal(50)
        report = act(cfg)
        fake.now += timedelta(days=1)
    assert "below Alpaca's $1 minimum" in act(cfg)["reason"]
    assert report["robot_usd"] >= 0


def test_gains_do_not_raise_the_stake(fake):
    cfg = make_cfg(rebuy_after_days=0)
    act(cfg)
    fake.price = Decimal(200)
    act(cfg)
    fake.now += timedelta(days=1)
    act(cfg)
    assert posts(fake)[-1]["notional"] == "10.00"


def test_compares_with_buy_and_hold(fake, cfg):
    act(cfg)
    fake.price = Decimal(90)
    act(cfg)
    fake.price = Decimal(120)
    report = act(cfg, "check")
    assert (report["robot_usd"], report["buy_and_hold_usd"]) == (Decimal("9.00"), Decimal("12.00"))


@pytest.mark.parametrize("command", ["trade", "sell"])
@pytest.mark.parametrize(
    "case, words",
    [
        ("off", "switched off"),
        ("closed", "market is closed"),
        ("mismatch", "needs a person"),
        ("open order", "still open"),
        ("daily limit", "daily order limit"),
    ],
)
def test_nothing_is_ordered_when_blocked(fake, cfg, command, case, words):
    act(cfg)
    fake.price = Decimal(50)  # far past the stop loss
    if case == "off":
        cfg = make_cfg(enabled=False)
    elif case == "closed":
        fake.is_open = False
    elif case == "mismatch":
        fake.position *= 2
    elif case == "open order":
        fake.orders.append(fake.orders[0] | {"client_order_id": "robot-x", "status": "new", "filled_qty": "0"})
    elif case == "daily limit":
        cfg = make_cfg(max_orders_per_day=1)
    report = act(cfg, command, "test")
    assert report["decision"] == "hold" and words in report["reason"]
    assert len(posts(fake)) == 1


def test_old_price_is_not_acted_on(fake, cfg):
    act(cfg)
    fake.price, fake.price_age = Decimal(50), timedelta(minutes=16)
    assert "too old" in act(cfg)["reason"]


def test_early_sale(fake, cfg):
    assert act(cfg, "sell", "bad news")["reason"] == "there is nothing to sell"
    act(cfg)
    assert act(cfg, "sell", "bad news")["reason"] == "early sale: bad news"
    assert fake.position == 0


def test_stock_without_fractional_shares_is_not_bought(fake, cfg):
    fake.fractionable = False
    assert act(cfg)["decision"] == "hold"


def test_partly_filled_then_canceled_order_counts(fake, cfg):
    fake.orders.append(
        {
            "client_order_id": "robot-TEST-2026-03-01-1",
            "side": "buy",
            "status": "canceled",
            "created_at": fake.stamp(fake.now - timedelta(days=1)),
            "filled_at": None,
            "filled_qty": "0.04",
            "filled_avg_price": "100",
        }
    )
    fake.position = Decimal("0.04")
    report = act(cfg)
    assert (report["decision"], report["shares"], report["entry_price"]) == ("hold", Decimal("0.04"), 100)


def test_manual_orders_are_not_counted_as_the_robots(fake, cfg):
    act(cfg)
    fake.orders[0]["client_order_id"] = "typed-by-hand"
    assert "needs a person" in act(cfg)["reason"]


def test_same_order_sent_twice_is_refused(fake):
    broker = Alpaca()
    broker.submit("TEST", "buy", "robot-TEST-1", usd=Decimal(5))
    with pytest.raises(AlpacaError, match="unique"):
        broker.submit("TEST", "buy", "robot-TEST-1", usd=Decimal(5))
    assert len(fake.orders) == 1


def test_unreadable_history_stops_the_robot(fake, cfg):
    act(cfg)
    fake.orders *= 500
    with pytest.raises(AlpacaError, match="too many past orders"):
        act(cfg)
