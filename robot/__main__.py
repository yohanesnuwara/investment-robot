"""Command line: python -m robot morning | facts | forecast | posts | look | buy | sell | hold | page | start"""

import argparse
import json
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from . import config, forecast, journal, ledger, limits, posts
from .finnhub import COMPARE_WITH, Finnhub, PriceError

ERRORS = (
    config.ConfigError,
    ledger.LedgerError,
    journal.JournalError,
    forecast.ForecastError,
    limits.Refused,
    PriceError,
)


@dataclass(frozen=True)
class Files:
    """Where the records are. Tests use other places."""

    trades: Path = ledger.DEFAULT_PATH
    journal: Path = journal.DEFAULT_PATH
    forecasts: Path = forecast.DEFAULT_PATH
    lessons: Path = forecast.LESSONS_PATH
    plan: Path = forecast.ROOT / "PLAN.md"
    practice: Path = forecast.ROOT / "practice" / "README.md"


def number(text):
    try:
        return Decimal(text)
    except InvalidOperation:
        raise argparse.ArgumentTypeError(f"{text!r} is not a number") from None


def main(argv=None):
    parser = argparse.ArgumentParser(prog="robot", description="Claude trades one stock with fake money.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("morning", help="score the forecasts that are finished, and get ready for new ones")
    sub.add_parser("facts", help="show the data on every stock to forecast")
    sub.add_parser("posts", help="count the public bets on StockTwits, for the second opinion")
    guess = sub.add_parser("forecast", help="say where a stock closes today, before the market opens")
    guess.add_argument("symbol")
    guess.add_argument("--by", choices=[who for who in forecast.WHO if who != "simple"], default="claude")
    guess.add_argument("--up", type=int, required=True, help="chance in percent that it closes higher")
    guess.add_argument("--low", type=number, required=True, help="low end of the 8 in 10 range, in percent")
    guess.add_argument("--high", type=number, required=True, help="high end, in percent")
    guess.add_argument("--lessons", default="", help='the lessons used, such as "L1 L3"')
    guess.add_argument("--reason", required=True)
    sub.add_parser("page", help="copy the forecasts, plan and lessons to the chart page's data")
    sub.add_parser("look", help="show the account, the market, the news and the last decisions")
    buy = sub.add_parser("buy", help="buy for an amount in dollars")
    buy.add_argument("--usd", type=number, required=True)
    sell = sub.add_parser("sell", help="sell for an amount in dollars, or everything")
    amount = sell.add_mutually_exclusive_group(required=True)
    amount.add_argument("--usd", type=number)
    amount.add_argument("--all", action="store_true")
    hold = sub.add_parser("hold", help="change nothing, and note why")
    for command in (buy, sell, hold):
        command.add_argument("--reason", required=True)
    sub.add_parser("start", help="start an empty decision journal").add_argument("company")
    args = parser.parse_args(argv)

    try:
        cfg = config.load()
        if args.command == "start":
            result = journal.start(cfg, args.company)
        elif args.command == "look":
            result = look(cfg, Finnhub())
        elif args.command == "morning":
            result = morning(cfg, Finnhub())
        elif args.command == "facts":
            result = facts(cfg, Finnhub())
        elif args.command == "posts":
            result = {s: posts.bets(s, datetime.now(timezone.utc)) for s in cfg.usual_up_days}
        elif args.command == "page":
            result = page(cfg)
        elif args.command == "forecast":
            result = predict(
                cfg, Finnhub(), args.symbol, args.by, args.up, args.low, args.high, args.lessons, args.reason
            )
        else:
            result = decide(cfg, Finnhub(), args.command, args.reason, getattr(args, "usd", None))
    except ERRORS as e:
        print(f"{'refused' if isinstance(e, limits.Refused) else 'error'}: {e}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=1, default=str, ensure_ascii=False))
    return 0


def quote(cfg, source, now):
    price, price_at, day = source.last_price(cfg.symbol)
    return limits.Quote(now, price, price_at, source.market_hours(now.astimezone(ledger.NEW_YORK).date()), day)


def records(cfg, files):
    trades = ledger.read(files.trades)
    return ledger.build(trades, cfg), journal.read(cfg, trades, files.journal)


def too_late(cfg, source, now):
    """The reason no forecast can be made for today, or None."""
    if not cfg.enabled:
        return "switched off in config.toml"
    now = now.astimezone(ledger.NEW_YORK)
    hours = source.market_hours(now.date())
    if not hours:
        return "the market is closed today"
    if now.time() >= hours[0]:
        return "the market has already opened, so a forecast for today would not be honest"
    return None


def morning(cfg, source, now=None, files=Files()):
    """Scores what is finished and writes the simple rule's forecasts for today."""
    now = now or datetime.now(timezone.utc)
    led, notes = records(cfg, files)
    today, late = now.astimezone(ledger.NEW_YORK).date(), too_late(cfg, source, now)
    for symbol in cfg.usual_up_days:
        closes = source.closes(symbol, now)
        if not late and source.trading_day_before(today) not in closes:
            raise PriceError(f"Finnhub does not have the last close of {symbol} yet")
        journal.add_closes(notes, symbol, closes, files.journal)
    if not late:
        made = {f.key for f in forecast.read(files.forecasts)}
        for symbol, up in cfg.usual_up_days.items():
            if (today, symbol, "simple") not in made:
                reach = source.usual_reach(symbol)
                rule = f"Up on {up} of 100 days in the past, and the usual size of its moves in the last 3 months."
                new = forecast.Forecast(today, symbol, "simple", up, -reach, reach, "", rule)
                forecast.append(new, files.forecasts)
    results = forecast.results(forecast.read(files.forecasts), notes["closes"])
    files.lessons.write_text(forecast.update_lessons(files.lessons.read_text(), results))
    last = max((r["day"] for r in results if r["move"] is not None), default=None)
    closes = notes["closes"][cfg.symbol]
    price = closes[max(closes)]
    return {
        "time": now.isoformat(timespec="seconds"),
        "can_forecast_today": late is None,
        "why_not": late,
        "last_scored_day": last,
        "what_happened": [r for r in results if r["day"] == last],
        "check_these": [r for r in results if "problem" in r],
        "score": forecast.score(results),
        "account": {
            "cash_usd": round(led.cash, 2),
            "shares": led.shares,
            "average_price": led.average_price and round(led.average_price, 4),
            "total_usd": round(led.value(Decimal(str(price))), 2),
        },
        "earlier_decisions": journal.look_back(notes, price),
        "simple_rule_today": [r for r in results if r["day"] == today.isoformat() and r["by"] == "simple"],
    }


def facts(cfg, source, now=None):
    now = now or datetime.now(timezone.utc)
    return {
        "time": now.isoformat(timespec="seconds"),
        "early_prices": {
            "about": "The newest price since the last close, on New York time. Few shares are traded"
            " while the market is closed, so it can still change a lot.",
        }
        | {s: early_price(source, s, now) for s in [*cfg.usual_up_days, *COMPARE_WITH]},
    } | {s: source.background(s, now) for s in cfg.usual_up_days}


def early_price(source, symbol, now):
    """How far a stock has moved since its last close, or why that is not known."""
    try:
        closes = source.closes(symbol, now)
        day = max(closes)
        closed_at = datetime.combine(day, source.market_hours(day)[1], ledger.NEW_YORK)
        newest = posts.last_price(symbol)
    except (PriceError, posts.PostsError) as e:
        return f"not available: {e}"
    if not newest or newest[1] <= closed_at:
        return "no price since the last close"
    price, at = newest
    return {
        "change_since_last_close_pct": round((price / closes[day] - 1) * 100, 2),
        "at": at.astimezone(ledger.NEW_YORK).isoformat(timespec="minutes"),
    }


def predict(cfg, source, symbol, by, up, low, high, lessons, reason, now=None, files=Files()):
    now = now or datetime.now(timezone.utc)
    if late := too_late(cfg, source, now):
        raise limits.Refused(late)
    today = now.astimezone(ledger.NEW_YORK).date()
    if (today, symbol, "simple") not in {f.key for f in forecast.read(files.forecasts)}:
        raise limits.Refused(f"{symbol} is not ready for a forecast today: run the morning command first")
    if by != "claude" and (today, symbol, "claude") not in {f.key for f in forecast.read(files.forecasts)}:
        raise limits.Refused("write Claude's own forecast first, so that no other view can change it")
    known = forecast.lesson_ids(files.lessons.read_text())
    if unknown := set(lessons.split()) - set(known):
        raise limits.Refused(f"LESSONS.md has no lesson {', '.join(sorted(unknown))}")
    if lessons and by != "claude":
        raise limits.Refused("only Claude's own forecast may use the lessons")
    new = forecast.Forecast(today, symbol, by, up, low, high, " ".join(lessons.split()), reason)
    forecast.append(new, files.forecasts)
    return new.__dict__


def page(cfg, files=Files()):
    _, notes = records(cfg, files)
    results = forecast.results(forecast.read(files.forecasts), notes["closes"])
    days = sorted({r["day"] for r in results})[-20:]
    plan, practice = (f.read_text() if f.exists() else "" for f in (files.plan, files.practice))
    journal.add_page(
        notes,
        forecasts=[r for r in results if r["day"] in days],
        plan=plan,
        lessons=files.lessons.read_text(),
        practice=practice.partition("\n## Results\n")[2],
        path=files.journal,
    )
    return {"forecasts": len(results), "plan": bool(plan)}


def look(cfg, source, now=None, files=Files()):
    now = now or datetime.now(timezone.utc)
    led, notes = records(cfg, files)
    q = quote(cfg, source, now)
    past = notes["decisions"]
    closed = limits.not_now(cfg, q)
    result = {
        "time": now.isoformat(timespec="seconds"),
        "can_act_now": closed is None,
        "why_not": closed,
        "symbol": cfg.symbol,
        "price": q.price,
        "price_time": q.price_at,
        "change_since_last_check_pct": round((float(q.price) / past[-1]["price"] - 1) * 100, 2) if past else None,
        "account": {
            "cash_usd": round(led.cash, 2),
            "shares": led.shares,
            "average_price": led.average_price and round(led.average_price, 4),
            "shares_worth_usd": round(led.shares * q.price, 2),
            "total_usd": round(led.value(q.price), 2),
            "trades_left_today": limits.trades_left(cfg, led, q),
        },
        "earlier_decisions": journal.look_back(notes, q.price),
    }
    # Outside market hours nothing can be decided, so the rest is not worth fetching.
    return result if closed else result | source.background(cfg.symbol, now)


def decide(cfg, source, action, reason, usd=None, now=None, files=Files()):
    now = now or datetime.now(timezone.utc)
    if not reason.strip():
        raise limits.Refused("every decision needs a reason")
    led, notes = records(cfg, files)
    q = quote(cfg, source, now)
    if action == "hold":
        if closed := limits.not_now(cfg, q):
            raise limits.Refused(closed)
    else:
        trade = ledger.Trade(now, cfg.symbol, action, limits.shares_for(cfg, led, q, action, usd), q.price, reason)
        ledger.append(trade, files.trades)
        led, usd = ledger.build(ledger.read(files.trades), cfg), trade.usd
    journal.add(notes, now=now, price=q.price, day=q.day, action=action, usd=usd, reason=reason, led=led, path=files.journal)
    return notes["decisions"][-1] | {"cash_usd": round(led.cash, 2), "shares": led.shares}


if __name__ == "__main__":
    sys.exit(main())
