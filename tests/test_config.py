from decimal import Decimal

import pytest
from conftest import make_cfg

from robot import config


def test_shipped_file_loads():
    assert config.load().budget_usd <= 10


@pytest.mark.parametrize(
    "bad",
    [
        {"budget_usd": Decimal("10.01")},
        {"budget_usd": Decimal("0.5")},
        {"budget_usd": Decimal("nan")},
        {"budget_usd": True},
        {"symbol": ""},
        {"symbol": "../account"},
        {"symbol": "test"},
        {"max_trades_per_day": 0},
        {"max_price_age_minutes": 0},
        {"enabled": "false"},
        {"usual_up_days": {"OTHER": 50}},
        {"usual_up_days": {"TEST": 100}},
        {"usual_up_days": {"TEST": 50, "x y": 50}},
        {"usual_up_days": 50},
    ],
)
def test_unsafe_settings_are_refused(bad):
    with pytest.raises(config.ConfigError):
        make_cfg(**bad)


def test_misspelled_setting_is_refused(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text("budget = 5\n" + config.DEFAULT_PATH.read_text())
    with pytest.raises(config.ConfigError, match="budget"):
        config.load(path)
