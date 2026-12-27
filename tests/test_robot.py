"""Runs the whole robot against the stand-in from conftest.py."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from conftest import make_cfg

from robot import __main__ as robot
from robot import journal
from robot.finnhub import PriceError
from robot.journal import JournalError
from robot.ledger import COLUMNS, LedgerError
from robot.limits import Refused


def test_buys_and_sells_in_parts(world, cfg):
    assert world.do(cfg, "buy", 6)["cash_usd"] == 4
    world.now, world.price = world.now + timedelta(hours=1), 120
    result = world.do(cfg, "sell", 3)
    assert (result["cash_usd"], result["shares"]) == (7, Decimal("0.035"))
    account = world.look(cfg)["account"]
    assert (account["average_price"], account["shares_worth_usd"], account["total_usd"]) == (
        100,
        Decimal("4.20"),
        Decimal("11.20"),
    )
    assert world.trades() == [
        "2026-03-02T15:00:00+00:00,TEST,buy,0.060000000,100,because",
        "2026-03-02T16:00:00+00:00,TEST,sell,0.025000000,120,because",
    ]


def test_average_price_of_two_buys(world, cfg):
    world.do(cfg, "buy", 5)
    world.price = 125
    world.do(cfg, "buy", 5)
    assert round(world.look(cfg)["account"]["average_price"], 2) == Decimal("111.11")


def test_sell_all_leaves_nothing(world, cfg):
    world.price = 33.37
    world.do(cfg, "buy", 10)
    world.price = 41.03
    result = world.do(cfg, "sell")
    assert result["shares"] == 0 and result["cash_usd"] > 12


def test_journal_compares_with_just_holding(world, cfg):
    world.do(cfg, "hold", reason="waiting")
    world.price = 80
    world.do(cfg, "buy", 10)
    world.price = 120
    world.do(cfg, "hold")
    notes = world.notes()["decisions"]
    assert [(d["action"], d["claude"], d["just_holding"]) for d in notes] == [
        ("hold", 10, 10),
        ("buy", 10, 8),
        ("hold", 15, 12),
    ]
    assert notes[0]["reason"] == "waiting"


def test_look_shows_everything_and_changes_nothing(world, cfg):
    world.do(cfg, "buy", 5, reason="cheap")
    before = world.trades(), world.notes()
    world.price = 110
    seen = world.look(cfg)
    assert seen["can_act_now"] and seen["change_since_last_check_pct"] == 10
    assert seen["earlier_decisions"][-1]["reason"] == "cheap"
    assert [n["headline"] for n in seen["news"]] == [f"Headline {n}" for n in range(15)]
    assert seen["figures"]["beta"] == Decimal("0.9")
    assert seen["filings"] == [{"form": "8-K", "date": "2026-02-20", "url": "https://sec.test/x"}]
    assert not any(str(part).startswith("not available") for part in seen.values())
    assert (world.trades(), world.notes()) == before


def test_one_missing_source_does_not_hide_the_rest(world, cfg):
    world.broken["/stock/metric"] = 403
    seen = world.look(cfg)
    assert "403" in seen["figures"] and len(seen["news"]) == 15


@pytest.mark.parametrize(
    "action, usd, words",
    [
        ("buy", 10.01, "only \\$10.00 is left"),
        ("buy", 0.99, "smallest trade"),
        ("buy", -5, "smallest trade"),
        ("buy", "NaN", "smallest trade"),
        ("sell", 5, "use --all"),
        ("sell", None, "nothing to sell"),
    ],
)
def test_impossible_trades_are_refused(world, cfg, action, usd, words):
    with pytest.raises(Refused, match=words):
        world.do(cfg, action, usd)
    assert world.trades() == [] and world.notes()["decisions"] == []


def test_cannot_spend_the_same_money_twice(world, cfg):
    world.do(cfg, "buy", 7)
    with pytest.raises(Refused, match="only \\$3.00"):
        world.do(cfg, "buy", 4)


def test_daily_limit_starts_again_the_next_day(world, cfg):
    world.do(cfg, "buy", 5)
    world.do(cfg, "sell")
    with pytest.raises(Refused, match="daily trade limit"):
        world.do(cfg, "buy", 5)
    world.do(cfg, "hold")  # holding is always possible
    world.now += timedelta(days=1)
    world.do(cfg, "buy", 5)


@pytest.mark.parametrize("action", ["buy", "sell", "hold"])
@pytest.mark.parametrize("case, words", [("off", "switched off"), ("closed", "closed"), ("old", "too old")])
def test_nothing_is_decided_when_blocked(world, cfg, action, case, words):
    world.do(cfg, "buy", 5)
    if case == "off":
        cfg = make_cfg(enabled=False)
    elif case == "closed":
        world.now = datetime(2026, 3, 2, 21, 0, tzinfo=timezone.utc)
    else:
        world.price_age = timedelta(minutes=16)
    world.asked.clear()
    seen = world.look(cfg)
    assert not seen["can_act_now"] and words in seen["why_not"]
    assert "/company-news" not in world.asked
    with pytest.raises(Refused, match=words):
        world.do(cfg, action, None if action == "sell" else 2)
    assert len(world.trades()) == len(world.notes()["decisions"]) == 1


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
    assert world.look(cfg)["can_act_now"] == is_open


def test_a_reason_is_required_and_kept_exactly(world, cfg):
    with pytest.raises(Refused, match="needs a reason"):
        world.do(cfg, "hold", reason="  ")
    reason = 'said "stop", then\nmore, <b>é</b>'
    world.do(cfg, "buy", 5, reason=reason)
    assert world.look(cfg)["earlier_decisions"][-1]["reason"] == reason


def test_problems_with_the_price_stop_the_robot(world, cfg):
    world.broken["/quote"] = 401
    with pytest.raises(PriceError, match="401"):
        world.do(cfg, "buy", 5)
    assert world.trades() == []


def test_unknown_stock_has_no_price(world):
    from robot.finnhub import Finnhub

    with pytest.raises(PriceError, match="no price for NOPE"):
        Finnhub().last_price("NOPE")


def test_switching_stock_with_old_records_is_refused(world, cfg):
    world.do(cfg, "buy", 5)
    with pytest.raises(LedgerError, match="trades.csv is for TEST"):
        world.do(make_cfg(symbol="OTHER"), "buy", 5)


def test_old_copy_of_either_record_is_noticed(world, cfg):
    old = world.journal_path.read_text()
    world.do(cfg, "buy", 5)
    new = world.journal_path.read_text()
    world.journal_path.write_text(old)
    with pytest.raises(JournalError, match="old copy"):
        world.do(cfg, "buy", 5)
    world.journal_path.write_text(new)
    world.trades_path.unlink()
    with pytest.raises(JournalError, match="old copy"):
        world.do(cfg, "buy", 5)


def test_journal_is_never_silently_restarted(world, cfg):
    with pytest.raises(JournalError, match="already exists"):
        journal.start(cfg, "Test Co", world.journal_path)
    world.journal_path.unlink()
    with pytest.raises(JournalError, match="missing"):
        world.do(cfg, "buy", 5)
    assert world.trades() == []


@pytest.mark.parametrize(
    "line",
    [
        "2026-03-02T15:00:00+00:00,TEST,sell,0.1,100,nothing held",
        "2026-03-02T15:00:00+00:00,TEST,buy,0.2,100,more than the budget",
        "2026-03-02T15:00:00+00:00,TEST,short,0.1,100,x",
        "2026-03-02T15:00:00+00:00,TEST,buy,-0.1,100,x",
        "2026-03-02T15:00:00+00:00,TEST,buy,NaN,100,x",
        "2026-03-02T15:00:00,TEST,buy,0.1,100,no time zone",
        "2026-03-02T15:00:00+00:00,TEST,buy,0.1",
        "<<<<<<< HEAD",
    ],
)
def test_damaged_record_stops_the_robot(world, cfg, line):
    world.trades_path.write_text(",".join(COLUMNS) + "\n" + line + "\n")
    with pytest.raises(LedgerError):
        world.do(cfg, "buy", 5)
    assert world.trades() == [line]


def test_look_back_keeps_old_trades_and_says_what_the_price_did(world, cfg):
    world.do(cfg, "buy", 5, reason="first")
    for _ in range(12):
        world.price += 10
        world.do(cfg, "hold")
    seen = world.look(cfg)["earlier_decisions"]
    assert len(seen) == 11 and seen[0]["reason"] == "first"
    assert (seen[0]["price_change_since_pct"], seen[-1]["price_change_since_pct"]) == (120, 0)


def test_impact_is_recorded_and_a_broken_one_stops_buying(world, cfg):
    world.do(cfg, "buy", 5, impact="weaker")
    with pytest.raises(Refused, match="impact reason is broken"):
        world.do(cfg, "buy", 5, impact="broken")
    world.do(cfg, "sell", impact="broken")
    assert [(d["action"], d["impact"]) for d in world.notes()["decisions"]] == [("buy", "weaker"), ("sell", "broken")]


@pytest.mark.parametrize(
    "argv",
    [
        ["buy", "--reason", "x", "--impact", "holds"],
        ["sell", "--reason", "x", "--impact", "holds"],
        ["hold", "--impact", "holds"],
        ["hold", "--reason", "x"],
        ["hold", "--reason", "x", "--impact", "maybe"],
        ["buy", "--usd", "x", "--reason", "x", "--impact", "holds"],
    ],
)
def test_incomplete_commands_are_refused(argv):
    with pytest.raises(SystemExit):
        robot.main(argv)
