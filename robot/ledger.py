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
    cash: Decimal
    shares: Decimal
    average_price: Decimal | None  # average price paid for the shares held now
    trades_by_day: dict[date, int]

    def value(self, price):
        return self.cash + self.shares * price


def build(trades, cfg):
    """Adds up the trades, and stops at any line this code could not have written."""
    cash, shares, cost = cfg.budget_usd, Decimal(0), Decimal(0)
    previous = None
    by_day = {}
    for number, t in enumerate(trades, start=1):
        if t.symbol != cfg.symbol:
            raise LedgerError(f"trades.csv is for {t.symbol} but config.toml says {cfg.symbol}")
        if previous and t.time < previous:
            raise LedgerError(f"trades.csv: trade {number} is older than the one before it")
        if t.side == "buy" and t.usd <= cash:
            cash, shares, cost = cash - t.usd, shares + t.qty, cost + t.usd
        elif t.side == "sell" and t.qty <= shares:
            cost -= cost * t.qty / shares
            cash, shares = cash + t.usd, shares - t.qty
        else:
            raise LedgerError(
                f"trades.csv: trade {number} ({t.side} {t.qty} at {t.price}) "
                f"does not fit an account with ${cash:.2f} and {shares} shares"
            )
        previous = t.time
        day = t.time.astimezone(NEW_YORK).date()
        by_day[day] = by_day.get(day, 0) + 1
    return Ledger(cash, shares, cost / shares if shares else None, by_day)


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
