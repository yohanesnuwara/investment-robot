"""Command line: python -m robot look | buy | sell | hold | start"""

import argparse
import json
import sys
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from . import config, journal, ledger, limits
from .finnhub import Finnhub, PriceError

ERRORS = (config.ConfigError, ledger.LedgerError, journal.JournalError, limits.Refused, PriceError)


def dollars(text):
    try:
        return Decimal(text)
    except InvalidOperation:
        raise argparse.ArgumentTypeError(f"{text!r} is not an amount") from None


def main(argv=None):
    parser = argparse.ArgumentParser(prog="robot", description="Claude trades one stock with fake money.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("look", help="show the account, the market, the news and the last decisions")
    buy = sub.add_parser("buy", help="buy for an amount in dollars")
    buy.add_argument("--usd", type=dollars, required=True)
    sell = sub.add_parser("sell", help="sell for an amount in dollars, or everything")
    amount = sell.add_mutually_exclusive_group(required=True)
    amount.add_argument("--usd", type=dollars)
    amount.add_argument("--all", action="store_true")
    hold = sub.add_parser("hold", help="change nothing, and note why")
    for command in (buy, sell, hold):
        command.add_argument("--reason", required=True)
        command.add_argument(
            "--impact", required=True, choices=journal.IMPACT, help="does the reason in IMPACT.md still hold?"
        )
    sub.add_parser("start", help="start an empty decision journal").add_argument("company")
    args = parser.parse_args(argv)

    try:
        cfg = config.load()
        if args.command == "start":
            result = journal.start(cfg, args.company)
        elif args.command == "look":
            result = look(cfg, Finnhub())
        else:
            result = decide(cfg, Finnhub(), args.command, args.reason, args.impact, getattr(args, "usd", None))
    except ERRORS as e:
        print(f"{'refused' if isinstance(e, limits.Refused) else 'error'}: {e}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=1, default=str, ensure_ascii=False))
    return 0


def quote(cfg, source, now):
    price, price_at = source.last_price(cfg.symbol)
    return limits.Quote(now, price, price_at, source.market_hours(now.astimezone(ledger.NEW_YORK).date()))


def look(cfg, source, now=None, trades_path=ledger.DEFAULT_PATH, journal_path=journal.DEFAULT_PATH):
    now = now or datetime.now(timezone.utc)
    trades = ledger.read(trades_path)
    led, notes = ledger.build(trades, cfg), journal.read(cfg, trades, journal_path)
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
        "earlier_decisions": look_back(past, float(q.price)),
    }
    # Outside market hours nothing can be decided, so the rest is not worth fetching.
    return result if closed else result | source.background(cfg.symbol, now)


def look_back(past, price):
    """Every trade and the last ten decisions, each with what the price has done since."""
    shown = [d for i, d in enumerate(past) if d["action"] != "hold" or i >= len(past) - 10]
    return [d | {"price_change_since_pct": round((price / d["price"] - 1) * 100, 2)} for d in shown]


def decide(
    cfg,
    source,
    action,
    reason,
    impact,
    usd=None,
    now=None,
    trades_path=ledger.DEFAULT_PATH,
    journal_path=journal.DEFAULT_PATH,
):
    now = now or datetime.now(timezone.utc)
    if not reason.strip():
        raise limits.Refused("every decision needs a reason")
    if action == "buy" and impact == "broken":
        raise limits.Refused("the impact reason is broken, so there is no reason to buy more")
    trades = ledger.read(trades_path)
    led, notes = ledger.build(trades, cfg), journal.read(cfg, trades, journal_path)
    q = quote(cfg, source, now)
    if action == "hold":
        if closed := limits.not_now(cfg, q):
            raise limits.Refused(closed)
    else:
        trade = ledger.Trade(now, cfg.symbol, action, limits.shares_for(cfg, led, q, action, usd), q.price, reason)
        ledger.append(trade, trades_path)
        led, usd = ledger.build(ledger.read(trades_path), cfg), trade.usd
    journal.add(notes, now=now, price=q.price, action=action, usd=usd, reason=reason, impact=impact, led=led, path=journal_path)
    return notes["decisions"][-1] | {"cash_usd": round(led.cash, 2), "shares": led.shares}


if __name__ == "__main__":
    sys.exit(main())
