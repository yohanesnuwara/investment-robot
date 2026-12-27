"""Decides what to do. Pure functions: no network, no clock, no language model."""

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from decimal import ROUND_DOWN, Decimal

from .config import MIN_TRADE_USD
from .ledger import NEW_YORK, Ledger

OPENS, CLOSES = time(9, 30), time(16, 0)  # New York time
SPLIT_ALARM_PCT = 30


@dataclass(frozen=True)
class Quote:
    now: datetime
    price: Decimal
    price_at: datetime


@dataclass(frozen=True)
class Decision:
    action: str  # "buy", "sell" or "hold"
    reason: str
    qty: Decimal | None = None


def hold(reason):
    return Decision("hold", reason)


def blocked(cfg, led: Ledger, q: Quote):
    """The reason no trade of any kind may be made now, or None."""
    if not cfg.enabled:
        return "the robot is switched off in config.toml"
    local = q.now.astimezone(NEW_YORK)
    if local.weekday() >= 5 or not OPENS <= local.time() < CLOSES:
        return "the market is closed"
    # This also covers market holidays and early closes, when no new prices arrive.
    if q.now - q.price_at > timedelta(minutes=cfg.max_price_age_minutes):
        return f"the last price is too old ({q.price_at.isoformat()})"
    if led.trades_by_day.get(local.date(), 0) >= cfg.max_trades_per_day:
        return "the daily trade limit is reached"
    return None


def money_left(cfg, led: Ledger):
    """What a new buy may spend. Past losses shrink it and gains do not grow it,
    so all losses together can never exceed the budget."""
    return min(cfg.budget_usd, cfg.budget_usd + led.net_cash)


def change_pct(led: Ledger, price):
    return (price / led.entry_price - 1) * 100


def decide(cfg, led: Ledger, q: Quote):
    if reason := blocked(cfg, led, q):
        return hold(reason)

    if led.qty > 0:
        change = change_pct(led, q.price)
        if abs(change) >= SPLIT_ALARM_PCT:
            return hold(
                f"{change:+.2f}% since buying is large enough to be a stock split; "
                "a person needs to look, and can use the sell command if the move is real"
            )
        if change <= -cfg.stop_loss_pct:
            return Decision("sell", f"stop loss: {change:+.2f}% since buying", led.qty)
        if change >= cfg.take_profit_pct:
            return Decision("sell", f"take profit: {change:+.2f}% since buying", led.qty)
        return hold(f"{change:+.2f}% since buying, inside the limits")

    if led.last_sale_at:
        ready_at = led.last_sale_at + timedelta(days=cfg.rebuy_after_days)
        if q.now < ready_at:
            return hold(f"waiting until {ready_at.isoformat()} before buying again")
    usd = money_left(cfg, led)
    if usd < MIN_TRADE_USD:
        return hold(f"only ${usd:.2f} of the budget is left, below the ${MIN_TRADE_USD} minimum")
    return Decision("buy", "no shares held", (usd / q.price).quantize(Decimal("1e-9"), ROUND_DOWN))


def sell_early(cfg, led: Ledger, q: Quote, why):
    """A sale the price rules did not ask for, for example after bad news."""
    if reason := blocked(cfg, led, q):
        return hold(reason)
    if led.qty <= 0:
        return hold("there is nothing to sell")
    return Decision("sell", f"early sale: {why}", led.qty)


def compare(cfg, led: Ledger, price):
    """What the budget is worth now, next to buying once and never selling."""
    robot = cfg.budget_usd + led.net_cash + led.qty * price
    held = cfg.budget_usd
    if led.first_buy:
        held += led.first_buy.qty * price - led.first_buy.usd
    return robot, held
