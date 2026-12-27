"""Reads config.toml and refuses settings that break the limits."""

import re
import tomllib
from dataclasses import dataclass, fields
from decimal import Decimal
from pathlib import Path

HARD_CAP_USD = Decimal(10)
MIN_TRADE_USD = Decimal(1)
DEFAULT_PATH = Path(__file__).resolve().parent.parent / "config.toml"
TICKER = re.compile(r"[A-Z]{1,5}(\.[A-Z])?")


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Config:
    enabled: bool
    symbol: str
    budget_usd: Decimal
    max_trades_per_day: int
    max_price_age_minutes: int
    usual_up_days: dict[str, int]  # the stocks to forecast

    def __post_init__(self):
        if type(self.enabled) is not bool:
            raise ConfigError("enabled must be true or false")
        if not isinstance(self.usual_up_days, dict) or self.symbol not in self.usual_up_days:
            raise ConfigError("usual_up_days must include the traded stock")
        for symbol, days in self.usual_up_days.items():
            if not isinstance(symbol, str) or not TICKER.fullmatch(symbol):
                raise ConfigError(f"symbol {symbol!r} is not a US stock ticker")
            if type(days) is not int or not 1 <= days <= 99:
                raise ConfigError(f"usual_up_days for {symbol} must be a whole number from 1 to 99")
        if type(self.budget_usd) not in (int, Decimal) or not Decimal(self.budget_usd).is_finite():
            raise ConfigError("budget_usd must be a number")
        object.__setattr__(self, "budget_usd", Decimal(self.budget_usd))
        if not MIN_TRADE_USD <= self.budget_usd <= HARD_CAP_USD:
            raise ConfigError(f"budget_usd must be between {MIN_TRADE_USD} and {HARD_CAP_USD}")
        for name in ("max_trades_per_day", "max_price_age_minutes"):
            value = getattr(self, name)
            if type(value) is not int or value < 1:
                raise ConfigError(f"{name} must be a whole number, 1 or more")


def load(path=DEFAULT_PATH):
    with open(path, "rb") as f:
        data = tomllib.load(f, parse_float=Decimal)
    expected = {f.name for f in fields(Config)}
    if data.keys() != expected:
        missing, unknown = expected - data.keys(), data.keys() - expected
        raise ConfigError(f"config.toml: missing {sorted(missing)}, unknown {sorted(unknown)}")
    return Config(**data)
