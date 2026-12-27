"""The daily forecasts: when they may be made, how they are scored, and what the lessons show."""

import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from conftest import LESSONS, make_cfg

from robot import __main__ as robot
from robot import forecast
from robot.finnhub import PriceError
from robot.forecast import Forecast, ForecastError
from robot.limits import Refused

CLOSE = timedelta(hours=21)  # 16:00 in New York, in winter


def morning_of(world, day, close, before, last=None):
    """08:47 in New York, when the last quote is still the close of the trading day before."""
    day = datetime.fromisoformat(day).replace(tzinfo=timezone.utc)
    last = datetime.fromisoformat(last).replace(tzinfo=timezone.utc) if last else day - timedelta(days=1)
    world.now = day + timedelta(hours=13, minutes=47)
    world.quotes["TEST"] = {"c": close, "pc": before, "t": int((last + CLOSE).timestamp()), "dp": 0}


def test_a_forecast_is_scored_the_next_morning(world, cfg):
    morning_of(world, "2026-03-03", 100, 99)
    first = world.morning(cfg)
    assert first["can_forecast_today"] and first["last_scored_day"] is None
    assert [(r["up"], r["low"], r["high"]) for r in first["simple_rule_today"]] == [(50, -2.5, 2.5)]
    world.predict(cfg, up=60, low=-2, high=2.5, lessons="L1")
    world.predict(cfg, up=30, low=-1, high=1, by="no_lessons")

    morning_of(world, "2026-03-04", 103, 100)
    second = world.morning(cfg)
    assert second["last_scored_day"] == "2026-03-03"
    mine, helper = (next(r for r in second["what_happened"] if r["by"] == by) for by in ("claude", "no_lessons"))
    assert (mine["move"], mine["direction_right"], mine["inside"]) == (3, True, False)
    assert mine["chance_error"] == pytest.approx(0.16) and mine["range_error"] == pytest.approx(4.5 + 5)
    assert (helper["direction_right"], helper["inside"]) == (False, False)
    assert second["score"]["claude"]["direction_right"] == "1 of 1"
    assert second["score"]["simple"]["direction_right"] == "0 of 0"  # 50 is not a call
    lessons = world.files.lessons.read_text()
    assert "- **Evidence:** used in 1 forecast. Direction right 1 of 1, inside the range 0 of 1." in lessons
    assert "- **Evidence:** used in 0 forecasts. Against the helper without lessons: too early to tell." in lessons
    assert "| Claude, with the lessons | 1 | 1 of 1 | 0 of 1 | 0.16 | 9.5 |" in lessons
    assert lessons.endswith("## Dropped lessons\n\nNone.\n")


def test_running_the_morning_twice_changes_nothing(world, cfg):
    morning_of(world, "2026-03-03", 100, 99)
    world.morning(cfg)
    before = [p.read_text() for p in (world.files.forecasts, world.files.lessons, world.files.journal)]
    world.morning(cfg)
    assert [p.read_text() for p in (world.files.forecasts, world.files.lessons, world.files.journal)] == before


def test_monday_is_compared_with_friday(world, cfg):
    morning_of(world, "2026-03-09", 100, 99, last="2026-03-06")
    world.now -= timedelta(hours=1)  # New York moved its clocks the day before
    world.morning(cfg)
    world.predict(cfg)
    world.quotes["TEST"] = {"c": 101, "pc": 100, "t": int(datetime(2026, 3, 9, 20, tzinfo=timezone.utc).timestamp())}
    world.now += timedelta(days=1)
    assert {r["move"] for r in world.morning(cfg)["what_happened"]} == {1}


def test_early_trades_today_are_not_taken_for_a_close(world, cfg):
    morning_of(world, "2026-03-03", 250, 100, last="2026-03-03")
    world.quotes["TEST"]["t"] = int(world.now.timestamp())
    world.morning(cfg)
    assert world.notes()["closes"] == {"TEST": {"2026-03-02": 100}}


def test_missing_last_close_stops_the_morning(world, cfg):
    morning_of(world, "2026-03-04", 100, 99, last="2026-03-02")
    with pytest.raises(PriceError, match="last close"):
        world.morning(cfg)
    assert not world.files.forecasts.exists()


def test_a_forecast_cannot_be_changed(world, cfg):
    morning_of(world, "2026-03-03", 100, 99)
    world.morning(cfg)
    world.predict(cfg, up=60)
    before = world.files.forecasts.read_text()
    with pytest.raises(ForecastError, match="cannot be changed"):
        world.predict(cfg, up=40)
    assert world.files.forecasts.read_text() == before


@pytest.mark.parametrize(
    "now, words",
    [
        ("2026-03-03T14:30", "already opened"),
        ("2026-03-03T22:00", "already opened"),
        ("2026-03-07T13:47", "closed today"),
        ("2026-12-25T13:47", "closed today"),
    ],
)
def test_no_forecast_after_the_open_or_on_a_closed_day(world, cfg, now, words):
    morning_of(world, "2026-03-03", 100, 99)
    world.morning(cfg)
    world.now = datetime.fromisoformat(now).replace(tzinfo=timezone.utc)
    with pytest.raises(Refused, match=words):
        world.predict(cfg)
    late = world.morning(cfg)
    assert not late["can_forecast_today"] and words in late["why_not"]
    assert len(forecast.read(world.files.forecasts)) == 1


def test_nothing_is_forecast_when_switched_off(world):
    cfg = make_cfg(enabled=False)
    morning_of(world, "2026-03-03", 100, 99)
    assert "switched off" in world.morning(cfg)["why_not"]
    with pytest.raises(Refused, match="switched off"):
        world.predict(cfg)


def test_order_and_lessons_are_checked(world, cfg):
    morning_of(world, "2026-03-03", 100, 99)
    with pytest.raises(Refused, match="morning command first"):
        world.predict(cfg)
    world.morning(cfg)
    with pytest.raises(Refused, match="morning command first"):
        world.predict(cfg, symbol="OTHER")
    with pytest.raises(Refused, match="own forecast first"):
        world.predict(cfg, by="others")
    with pytest.raises(Refused, match="no lesson L7"):
        world.predict(cfg, lessons="L1 L7")
    world.predict(cfg, lessons="L1  L2")
    with pytest.raises(Refused, match="only Claude's own"):
        world.predict(cfg, by="no_lessons", lessons="L1")
    world.predict(cfg, by="others")
    assert [(f.by, f.lessons) for f in forecast.read(world.files.forecasts)] == [
        ("simple", ""),
        ("claude", "L1 L2"),
        ("others", ""),
    ]


@pytest.mark.parametrize("bad", [{"up": 0}, {"up": 100}, {"low": 2, "high": 2}, {"high": 41}, {"low": "NaN"}])
def test_impossible_forecasts_are_refused(world, cfg, bad):
    morning_of(world, "2026-03-03", 100, 99)
    world.morning(cfg)
    with pytest.raises(ForecastError):
        world.predict(cfg, **bad)


def test_a_stock_split_is_reported_and_not_scored(world, cfg):
    morning_of(world, "2026-03-03", 100, 99)
    world.morning(cfg)
    world.predict(cfg)
    morning_of(world, "2026-03-04", 10, 9.9)
    world.quotes["TEST"]["pc"] = 100
    seen = world.morning(cfg)
    assert seen["last_scored_day"] is None and seen["score"] == {}
    assert "stock split" in seen["check_these"][0]["problem"]


@pytest.mark.parametrize("line", ["2026-03-03,TEST,claude,60,-2,2,", "x,TEST,claude,60,-2,2,,why", "<<<<<<< HEAD"])
def test_damaged_forecasts_stop_the_robot(world, cfg, line):
    morning_of(world, "2026-03-03", 100, 99)
    world.files.forecasts.write_text(",".join(forecast.COLUMNS) + "\n" + line + "\n")
    with pytest.raises(ForecastError, match="cannot be read"):
        world.morning(cfg)


def made_up(days, mine, theirs, move=1):
    """Results of Claude and the helper, for two stocks on each day."""
    first, out = date(2026, 1, 5), []
    for n in range(days):
        for symbol in ("A", "B"):
            for by, (up, reach) in (("claude", mine(n)), ("no_lessons", theirs(n))):
                out.append(Forecast(first + timedelta(n), symbol, by, up, Decimal(-reach), Decimal(reach), "", "x"))
    closes = {(first + timedelta(n - 1)).isoformat(): 100 * (1 + move / 100) ** n for n in range(days + 1)}
    return forecast.results(out, {"A": closes, "B": closes})


def test_verdicts_need_time_and_a_real_difference():
    def bold(n):
        return 70 + n % 3, 2

    def shy(n):
        return 45 + n % 5, 2

    assert forecast.compare(made_up(14, bold, shy), "no_lessons")["chance_error"] == "too early to tell"
    long = forecast.compare(made_up(15, bold, shy), "no_lessons")
    assert (long["forecasts"], long["days"]) == (30, 15)
    assert (long["chance_error"], long["range_error"]) == ("better", "no clear difference")
    assert forecast.compare(made_up(15, shy, bold), "no_lessons")["chance_error"] == "worse"

    def lucky(n):
        return (90 if n % 2 else 10), 2

    assert forecast.compare(made_up(15, lucky, shy), "no_lessons")["chance_error"] == "no clear difference"


def test_a_very_wide_range_does_not_win():
    wide = forecast.compare(made_up(15, lambda n: (50, 20 + n % 2), lambda n: (50, 2)), "no_lessons")
    assert wide["range_error"] == "worse"


@pytest.mark.parametrize(
    "broken",
    [
        LESSONS.replace("## L2.", "## L1."),
        LESSONS.replace("- **Evidence:** none", "", 1),
        LESSONS.replace("<!-- score -->\n", ""),
    ],
)
def test_a_damaged_lessons_file_is_noticed(broken):
    with pytest.raises(ForecastError, match="LESSONS.md"):
        forecast.update_lessons(broken, [])


def test_page_gets_forecasts_plan_and_lessons(world, cfg):
    morning_of(world, "2026-03-03", 100, 99)
    world.morning(cfg)
    world.predict(cfg)
    assert robot.page(cfg, world.files) == {"forecasts": 2, "plan": False}
    world.files.plan.write_text("# Plan\n")
    world.files.practice.write_text("# Practice\n\n## Results\n\nGood.\n")
    robot.page(cfg, world.files)
    notes = world.notes()
    assert notes["practice"] == "\nGood.\n"
    assert notes["plan"] == "# Plan\n" and notes["lessons"].startswith("# Lessons")
    assert [f["by"] for f in notes["forecasts"]] == ["simple", "claude"]
    json.dumps(notes, allow_nan=False)


def test_shipped_lessons_file_is_in_order():
    text = forecast.LESSONS_PATH.read_text()
    assert forecast.lesson_ids(text)
    forecast.update_lessons(text, [])
