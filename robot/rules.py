"""Decides what to do. Pure functions: no network, no clock, no language model."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_DOWN, Decimal

from .config import MIN_ORDER_USD
from .ledger import NEW_YORK, Ledger


@dataclass(frozen=True)
class Market:
    now: datetime
    is_open: bool
    price: Decimal
    price_at: datetime
    position_qty: Decimal  # what Alpaca says the account holds
    can_buy_fraction: bool


@dataclass(frozen=True)
class Decision:
    action: str  # "buy", "sell" or "hold"
    reason: str
    usd: Decimal | None = None
    qty: Decimal | None = None


def hold(reason):
    return Decision("hold", reason)


def blocked(cfg, led: Ledger, mkt: Market):
    """The reason no order of any kind may be placed now, or None."""
    if not cfg.enabled:
        return "the robot is switched off in config.toml"
    if not mkt.is_open:
        return "the market is closed"
    if mkt.position_qty != led.qty:
        return (
            f"the account holds {mkt.position_qty} shares but the robot's own orders add up to {led.qty}; "
            "a manual trade or a stock split needs a person to look"
        )
    if led.has_open_order:
        return "an earlier order is still open"
    if led.orders_by_day.get(mkt.now.astimezone(NEW_YORK).date(), 0) >= cfg.max_orders_per_day:
        return "the daily order limit is reached"
    return None


def money_left(cfg, led: Ledger):
    """What a new buy may spend. Past losses shrink it and gains do not grow it,
    so all losses together can never exceed the budget."""
    return min(cfg.budget_usd, cfg.budget_usd + led.net_cash).quantize(Decimal("0.01"), ROUND_DOWN)


def decide(cfg, led: Ledger, mkt: Market):
    if reason := blocked(cfg, led, mkt):
        return hold(reason)
    if mkt.now - mkt.price_at > timedelta(minutes=cfg.max_price_age_minutes):
        return hold(f"the last price is too old ({mkt.price_at.isoformat()})")

    if led.qty > 0:
        change = (mkt.price / led.entry_price - 1) * 100
        if change <= -cfg.stop_loss_pct:
            return Decision("sell", f"stop loss: {change:+.2f}% since buying", qty=led.qty)
        if change >= cfg.take_profit_pct:
            return Decision("sell", f"take profit: {change:+.2f}% since buying", qty=led.qty)
        return hold(f"{change:+.2f}% since buying, inside the limits")

    if led.last_sale_at:
        ready_at = led.last_sale_at + timedelta(days=cfg.rebuy_after_days)
        if mkt.now < ready_at:
            return hold(f"waiting until {ready_at.isoformat()} before buying again")
    usd = money_left(cfg, led)
    if usd < MIN_ORDER_USD:
        return hold(f"only ${usd} of the budget is left, below Alpaca's $1 minimum")
    if not mkt.can_buy_fraction:
        return hold("Alpaca does not offer fractional shares of this stock")
    return Decision("buy", "no shares held", usd=usd)


def sell_early(cfg, led: Ledger, mkt: Market, why):
    """A sale the price rules did not ask for, for example after bad news."""
    if reason := blocked(cfg, led, mkt):
        return hold(reason)
    if led.qty <= 0:
        return hold("there is nothing to sell")
    return Decision("sell", f"early sale: {why}", qty=led.qty)


def compare(cfg, led: Ledger, price):
    """What the budget is worth now, next to buying once and never selling."""
    robot = cfg.budget_usd + led.net_cash + led.qty * price
    held = cfg.budget_usd
    if led.first_buy:
        held += led.first_buy.filled_qty * price - led.first_buy.filled_usd
    return robot, held
