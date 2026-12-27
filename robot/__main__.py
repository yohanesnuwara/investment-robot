"""Command line: python -m robot check | trade | sell --reason TEXT"""

import argparse
import json
import sys
from datetime import timezone

from . import config, ledger, rules
from .alpaca import ORDER_PREFIX, Alpaca, AlpacaError


def main(argv=None):
    parser = argparse.ArgumentParser(prog="robot", description="Paper-trades one stock on Alpaca.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="show the position, the decision and the news; places no order")
    sub.add_parser("trade", help="place the order the rules call for, if any")
    early = sub.add_parser("sell", help="sell everything now, before the price rules say so")
    early.add_argument("--reason", required=True)
    args = parser.parse_args(argv)

    try:
        report = run(args.command, config.load(), Alpaca(), getattr(args, "reason", None))
    except (config.ConfigError, AlpacaError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2, default=str))
    return 0


def run(command, cfg, broker, reason=None):
    now, is_open = broker.clock()
    now = now.astimezone(timezone.utc)
    price, price_at = broker.last_price(cfg.symbol)
    market = rules.Market(
        now=now,
        is_open=is_open,
        price=price,
        price_at=price_at,
        position_qty=broker.position_qty(cfg.symbol),
        can_buy_fraction=broker.can_buy_fraction(cfg.symbol),
    )
    led = ledger.build(broker.orders(cfg.symbol))
    if command == "sell":
        decision = rules.sell_early(cfg, led, market, reason)
    else:
        decision = rules.decide(cfg, led, market)

    robot_usd, held_usd = rules.compare(cfg, led, price)
    report = {
        "account": "paper",
        "time": now.isoformat(timespec="seconds"),
        "symbol": cfg.symbol,
        "price": price,
        "shares": led.qty,
        "entry_price": led.entry_price and round(led.entry_price, 4),
        "robot_usd": round(robot_usd, 2),
        "buy_and_hold_usd": round(held_usd, 2),
        "decision": decision.action,
        "reason": decision.reason,
        "order": None,
    }
    if command == "check":
        report["news"] = broker.news(cfg.symbol, now)
    elif decision.action != "hold":
        today = now.astimezone(ledger.NEW_YORK).date()
        number = led.orders_by_day.get(today, 0) + 1
        order_id = f"{ORDER_PREFIX}{cfg.symbol}-{today}-{number}"
        sent = broker.submit(cfg.symbol, decision.action, order_id, usd=decision.usd, qty=decision.qty)
        report["order"] = {"id": order_id, "status": sent["status"], "usd": decision.usd, "qty": decision.qty}
    return report


if __name__ == "__main__":
    sys.exit(main())
