"""Command line: python -m robot check | trade | sell --reason TEXT"""

import argparse
import json
import sys
from datetime import datetime, timezone

from . import config, ledger, rules
from .finnhub import Finnhub, PriceError


def main(argv=None):
    parser = argparse.ArgumentParser(prog="robot", description="Trades one stock with fake money at real prices.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="show the position, the decision and the news; makes no trade")
    sub.add_parser("trade", help="make the trade the rules call for, if any")
    early = sub.add_parser("sell", help="sell everything now, before the price rules say so")
    early.add_argument("--reason", required=True)
    args = parser.parse_args(argv)

    try:
        report = run(args.command, config.load(), Finnhub(), reason=getattr(args, "reason", None))
    except (config.ConfigError, ledger.LedgerError, PriceError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2, default=str, ensure_ascii=False))
    return 0


def run(command, cfg, source, reason=None, path=ledger.DEFAULT_PATH, now=None):
    now = now or datetime.now(timezone.utc)
    led = ledger.build(ledger.read(path), cfg.symbol)
    price, price_at = source.last_price(cfg.symbol)
    hours = source.market_hours(now.astimezone(ledger.NEW_YORK).date())
    quote = rules.Quote(now, price, price_at, hours)
    if command == "sell":
        decision = rules.sell_early(cfg, led, quote, reason)
    else:
        decision = rules.decide(cfg, led, quote)

    traded = command != "check" and decision.action != "hold"
    if traded:
        ledger.append(
            ledger.Trade(now, cfg.symbol, decision.action, decision.qty, price, decision.reason), path
        )
        led = ledger.build(ledger.read(path), cfg.symbol)

    robot_usd, held_usd = rules.compare(cfg, led, price)
    report = {
        "account": "fake money",
        "time": now.isoformat(timespec="seconds"),
        "symbol": cfg.symbol,
        "price": price,
        "price_time": price_at.isoformat(),
        "decision": decision.action,
        "reason": decision.reason,
        "traded": traded,
        "shares": led.qty,
        "entry_price": led.entry_price,
        "robot_usd": round(robot_usd, 2),
        "buy_and_hold_usd": round(held_usd, 2),
    }
    if command == "check":
        report["news"] = source.news(cfg.symbol, now)
    return report


if __name__ == "__main__":
    sys.exit(main())
