"""Rebuilds what the robot owns and has spent from its own orders at Alpaca.

Nothing is stored locally, so a restart or a fresh machine cannot lose or corrupt the record.
"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

NEW_YORK = ZoneInfo("America/New_York")
CLOSED = {"filled", "canceled", "expired", "rejected", "replaced"}


@dataclass(frozen=True)
class Order:
    side: str
    status: str
    created_at: datetime
    filled_at: datetime | None
    filled_qty: Decimal
    filled_price: Decimal

    @property
    def filled_usd(self):
        return self.filled_qty * self.filled_price


@dataclass(frozen=True)
class Ledger:
    qty: Decimal
    entry_price: Decimal | None  # average buy price of the shares held now
    net_cash: Decimal  # money from sales minus money spent on buys
    first_buy: Order | None
    last_sale_at: datetime | None
    has_open_order: bool
    orders_by_day: dict[date, int]


def build(orders):
    qty = cost = net_cash = Decimal(0)
    first_buy = last_sale_at = None
    by_day = {}
    for o in sorted(orders, key=lambda o: o.created_at):
        day = o.created_at.astimezone(NEW_YORK).date()
        by_day[day] = by_day.get(day, 0) + 1
        if o.filled_qty == 0:
            continue
        if o.side == "buy":
            qty += o.filled_qty
            cost += o.filled_usd
            net_cash -= o.filled_usd
            first_buy = first_buy or o
        else:
            cost -= cost * o.filled_qty / qty if qty else 0
            qty -= o.filled_qty
            net_cash += o.filled_usd
            last_sale_at = o.filled_at or o.created_at
    return Ledger(
        qty=qty,
        entry_price=cost / qty if qty > 0 else None,
        net_cash=net_cash,
        first_buy=first_buy,
        last_sale_at=last_sale_at,
        has_open_order=any(o.status not in CLOSED for o in orders),
        orders_by_day=by_day,
    )
