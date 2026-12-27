"""The robot's fake-money account: every trade is one line in trades.csv and nothing else is stored."""

import csv
from dataclasses import astuple, dataclass, fields
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from zoneinfo import ZoneInfo

NEW_YORK = ZoneInfo("America/New_York")
DEFAULT_PATH = Path(__file__).resolve().parent.parent / "trades.csv"


class LedgerError(ValueError):
    pass


@dataclass(frozen=True)
class Trade:
    time: datetime
    symbol: str
    side: str  # "buy" or "sell"
    qty: Decimal
    price: Decimal
    reason: str

    @property
    def usd(self):
        return self.qty * self.price


COLUMNS = [f.name for f in fields(Trade)]


@dataclass(frozen=True)
class Ledger:
    qty: Decimal
    entry_price: Decimal | None  # price paid for the shares held now
    net_cash: Decimal  # money from sales minus money spent on buys
    first_buy: Trade | None
    last_sale_at: datetime | None
    trades_by_day: dict[date, int]


def build(trades, symbol):
    """Adds up the trades, and stops at any line the robot could not have written."""
    qty = net_cash = Decimal(0)
    entry_price = first_buy = last_sale_at = previous = None
    by_day = {}
    for number, t in enumerate(trades, start=1):
        if t.symbol != symbol:
            raise LedgerError(
                f"trades.csv is for {t.symbol} but config.toml says {symbol}: "
                "to test another stock, rename trades.csv so a new one is started"
            )
        if previous and t.time < previous:
            raise LedgerError(f"trades.csv: trade {number} is older than the one before it")
        if t.side == "buy" and qty == 0:
            qty, entry_price, net_cash = t.qty, t.price, net_cash - t.usd
            first_buy = first_buy or t
        elif t.side == "sell" and t.qty == qty > 0:
            qty, entry_price, net_cash = Decimal(0), None, net_cash + t.usd
            last_sale_at = t.time
        else:
            raise LedgerError(f"trades.csv: trade {number} ({t.side} {t.qty}) does not fit the {qty} shares held")
        previous = t.time
        day = t.time.astimezone(NEW_YORK).date()
        by_day[day] = by_day.get(day, 0) + 1
    return Ledger(qty, entry_price, net_cash, first_buy, last_sale_at, by_day)


def read(path=DEFAULT_PATH):
    if not path.exists():
        return []
    with open(path, newline="") as f:
        rows = list(csv.reader(f))
    if not rows or rows[0] != COLUMNS:
        raise LedgerError(f"trades.csv must start with the line {','.join(COLUMNS)}")
    trades = []
    for number, row in enumerate(rows[1:], start=1):
        try:
            time, symbol, side, qty, price, reason = row
            trade = Trade(datetime.fromisoformat(time), symbol, side, Decimal(qty), Decimal(price), reason)
            ok = trade.time.tzinfo and all(n.is_finite() and n > 0 for n in (trade.qty, trade.price))
        except (ValueError, InvalidOperation):
            ok = False
        if not ok:
            raise LedgerError(f"trades.csv: trade {number} cannot be read: {row}")
        trades.append(trade)
    return trades


def append(trade, path=DEFAULT_PATH):
    is_new = not path.exists()
    with open(path, "a", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        if is_new:
            out.writerow(COLUMNS)
        time, *rest = astuple(trade)
        out.writerow([time.astimezone(timezone.utc).isoformat(timespec="seconds"), *rest])
