"""What Claude may not do. Whether a trade is a good idea is Claude's decision, not this file's."""

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from decimal import ROUND_DOWN, Decimal

from .config import MIN_TRADE_USD
from .ledger import NEW_YORK, Ledger


class Refused(RuntimeError):
    pass


@dataclass(frozen=True)
class Quote:
    now: datetime
    price: Decimal
    price_at: datetime
    hours: tuple[time, time] | None  # today's opening and closing time in New York, None if closed
    day: dict  # open, high and low so far


def not_now(cfg, q: Quote):
    """The reason no decision can be acted on at this moment, or None."""
    if not cfg.enabled:
        return "switched off in config.toml"
    if not q.hours or not q.hours[0] <= q.now.astimezone(NEW_YORK).time() < q.hours[1]:
        return "the market is closed"
    if q.now - q.price_at > timedelta(minutes=cfg.max_price_age_minutes):
        return f"the last price is too old ({q.price_at.isoformat()})"
    return None


def trades_left(cfg, led: Ledger, q: Quote):
    return max(0, cfg.max_trades_per_day - led.trades_by_day.get(q.now.astimezone(NEW_YORK).date(), 0))


def shares_for(cfg, led: Ledger, q: Quote, action, usd):
    """Turns "buy $5" or "sell $5" into shares. For a sale, usd=None means everything."""
    if reason := not_now(cfg, q):
        raise Refused(reason)
    if not trades_left(cfg, led, q):
        raise Refused("the daily trade limit is reached")
    if action == "sell" and usd is None:
        if not led.shares:
            raise Refused("there is nothing to sell")
        return led.shares
    if not usd.is_finite() or usd < MIN_TRADE_USD:
        raise Refused(f"the smallest trade is ${MIN_TRADE_USD}")
    if action == "buy" and usd > led.cash:
        raise Refused(f"only ${led.cash:.2f} is left to spend")
    if action == "sell" and usd > led.shares * q.price:
        raise Refused(f"the shares are worth ${led.shares * q.price:.2f}: use --all to sell everything")
    return (usd / q.price).quantize(Decimal("1e-9"), ROUND_DOWN)
