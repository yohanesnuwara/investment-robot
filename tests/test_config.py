from decimal import Decimal

import pytest
from conftest import make_cfg

from robot import config


def test_shipped_file_only_lacks_a_stock():
    with pytest.raises(config.ConfigError, match="no stock chosen"):
        config.load()


def test_shipped_file_loads_once_a_stock_is_set(tmp_path):
    text = config.DEFAULT_PATH.read_text().replace('symbol = ""', 'symbol = "TEST"')
    path = tmp_path / "config.toml"
    path.write_text(text)
    cfg = config.load(path)
    assert (cfg.symbol, cfg.budget_usd, cfg.enabled) == ("TEST", Decimal(10), True)


@pytest.mark.parametrize(
    "bad",
    [
        {"budget_usd": Decimal("10.01")},
        {"budget_usd": Decimal("0.5")},
        {"budget_usd": Decimal("nan")},
        {"budget_usd": True},
        {"symbol": "../account"},
        {"symbol": "test"},
        {"stop_loss_pct": 0},
        {"stop_loss_pct": 100},
        {"take_profit_pct": -1},
        {"max_orders_per_day": 0},
        {"rebuy_after_days": -1},
        {"enabled": "false"},
    ],
)
def test_unsafe_settings_are_refused(bad):
    with pytest.raises(config.ConfigError):
        make_cfg(**bad)


def test_misspelled_setting_is_refused(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(config.DEFAULT_PATH.read_text() + "\nstop_los_pct = 5\n")
    with pytest.raises(config.ConfigError, match="stop_los_pct"):
        config.load(path)
