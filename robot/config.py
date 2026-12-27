"""Reads config.toml and refuses settings that break the safety limits."""

import re
import tomllib
from dataclasses import dataclass, fields
from decimal import Decimal
from pathlib import Path

HARD_CAP_USD = Decimal(10)
MIN_ORDER_USD = Decimal(1)  # Alpaca's smallest dollar order
DEFAULT_PATH = Path(__file__).resolve().parent.parent / "config.toml"


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Config:
    enabled: bool
    symbol: str
    budget_usd: Decimal
    stop_loss_pct: Decimal
    take_profit_pct: Decimal
    rebuy_after_days: int
    max_orders_per_day: int
    max_price_age_minutes: int

    def __post_init__(self):
        if type(self.enabled) is not bool:
            raise ConfigError("enabled must be true or false")
        if self.symbol == "":
            raise ConfigError('no stock chosen yet: set symbol in config.toml, for example symbol = "AAPL"')
        if not isinstance(self.symbol, str) or not re.fullmatch(r"[A-Z]{1,5}(\.[A-Z])?", self.symbol):
            raise ConfigError(f"symbol {self.symbol!r} is not a US stock ticker")
        for name in ("budget_usd", "stop_loss_pct", "take_profit_pct"):
            value = getattr(self, name)
            if type(value) not in (int, Decimal) or not Decimal(value).is_finite():
                raise ConfigError(f"{name} must be a number")
            object.__setattr__(self, name, Decimal(value))
        for name, low in (("rebuy_after_days", 0), ("max_orders_per_day", 1), ("max_price_age_minutes", 1)):
            value = getattr(self, name)
            if type(value) is not int or value < low:
                raise ConfigError(f"{name} must be a whole number, {low} or more")
        if not MIN_ORDER_USD <= self.budget_usd <= HARD_CAP_USD:
            raise ConfigError(f"budget_usd must be between {MIN_ORDER_USD} and {HARD_CAP_USD}")
        if not 0 < self.stop_loss_pct < 100:
            raise ConfigError("stop_loss_pct must be between 0 and 100")
        if self.take_profit_pct <= 0:
            raise ConfigError("take_profit_pct must be above 0")


def load(path=DEFAULT_PATH):
    with open(path, "rb") as f:
        data = tomllib.load(f, parse_float=Decimal)
    expected = {f.name for f in fields(Config)}
    if data.keys() != expected:
        missing, unknown = expected - data.keys(), data.keys() - expected
        raise ConfigError(f"config.toml: missing {sorted(missing)}, unknown {sorted(unknown)}")
    return Config(**data)
