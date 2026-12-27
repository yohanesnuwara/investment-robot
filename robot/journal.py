"""Every decision with its reason, kept in chart/data.json, which the chart page shows.

The file is not in this public repository because it holds a price for every check, and those
belong to Finnhub. The copy published with the private chart page is the lasting one.
"""

import json
from decimal import Decimal
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "chart" / "data.json"


class JournalError(RuntimeError):
    pass


def start(cfg, company, path=DEFAULT_PATH):
    if path.exists():
        raise JournalError(f"{path} already exists, so the history is not started again")
    data = {"company": company, "symbol": cfg.symbol, "budget": float(cfg.budget_usd), "decisions": [], "closes": {}}
    _write(data, path)
    return data


def read(cfg, trades, path=DEFAULT_PATH):
    if not path.exists():
        raise JournalError(f"{path} is missing: restore the copy published with the chart page")
    data = json.loads(path.read_text())
    if data["symbol"] != cfg.symbol:
        raise JournalError(f"{path} is for {data['symbol']}, not {cfg.symbol}")
    noted = sum(d["action"] != "hold" for d in data["decisions"])
    if noted != len(trades):
        raise JournalError(
            f"{path} has {noted} trades but trades.csv has {len(trades)}: one of them is an old copy, "
            "so restore the newest of both before deciding anything"
        )
    return data


def add(data, *, now, price, day, action, usd, reason, led, path=DEFAULT_PATH):
    """Notes a decision, and the account next to putting the whole budget in at the first check."""
    first = Decimal(str(data["decisions"][0]["price"])) if data["decisions"] else price
    data["decisions"].append(
        {
            "time": now.isoformat(timespec="seconds"),
            "price": float(price),
            "day": {name: float(value) for name, value in day.items()},
            "action": action,
            "usd": usd and round(float(usd), 2),
            "reason": reason,
            "claude": round(float(led.value(price)), 4),
            "just_holding": round(float(Decimal(str(data["budget"])) * price / first), 4),
        }
    )
    data["account"] = {
        "cash": float(led.cash),
        "shares": float(led.shares),
        "average_price": led.average_price and float(led.average_price),
    }
    _write(data, path)


def add_closes(data, symbol, closes, path=DEFAULT_PATH):
    """Keeps the closing prices that forecasts are scored with."""
    data["closes"].setdefault(symbol, {}).update({day.isoformat(): float(price) for day, price in closes.items()})
    _write(data, path)


def add_page(data, *, forecasts, plan, lessons, practice, path=DEFAULT_PATH):
    """Adds what the chart page shows besides the decisions."""
    data |= {"forecasts": forecasts, "plan": plan, "lessons": lessons, "practice": practice}
    _write(data, path)


def look_back(data, price, recent=10):
    """Every trade and the latest decisions, each with what the price has done since."""
    past = data["decisions"]
    shown = [d for i, d in enumerate(past) if d["action"] != "hold" or i >= len(past) - recent]
    return [d | {"price_change_since_pct": round((float(price) / d["price"] - 1) * 100, 2)} for d in shown]


def _write(data, path):
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
