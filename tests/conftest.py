import json
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import pytest

from robot import finnhub
from robot.__main__ import run
from robot.config import Config


def make_cfg(**changes):
    base = dict(
        enabled=True,
        symbol="TEST",
        budget_usd=10,
        stop_loss_pct=8,
        take_profit_pct=15,
        rebuy_after_days=5,
        max_trades_per_day=2,
        max_price_age_minutes=15,
    )
    return Config(**(base | changes))


@pytest.fixture
def cfg():
    return make_cfg()


class World:
    """A stand-in for Finnhub, a clock and an empty account. It answers over real HTTP."""

    def __init__(self, path):
        self.path = path
        self.now = datetime(2026, 3, 2, 15, 0, tzinfo=timezone.utc)  # Monday, 10:00 in New York
        self.price = 100
        self.price_age = timedelta(0)
        self.status = 200
        self.requests = []

    def act(self, cfg, command="trade", reason=None):
        return run(command, cfg, finnhub.Finnhub(), reason=reason, path=self.path, now=self.now)

    def trades(self):
        return self.path.read_text().splitlines()[1:] if self.path.exists() else []

    def answer(self, path, query):
        self.requests.append((path, query))
        if self.status != 200:
            return self.status, {"error": "stand-in error"}
        if path == "/quote":
            known = query["symbol"] == ["TEST"]
            t = int((self.now - self.price_age).timestamp())
            return 200, {"c": self.price if known else 0, "t": t if known else 0}
        if path == "/stock/market-holiday":
            return 200, {
                "data": [
                    {"eventName": "Christmas", "atDate": "2026-12-25", "tradingHour": ""},
                    {"eventName": "Christmas", "atDate": "2026-12-24", "tradingHour": "09:30-13:00"},
                ]
            }
        if path == "/company-news":
            stamp = int(self.now.timestamp())
            return 200, [
                {"headline": f"Headline {n}", "datetime": stamp - 60 * n, "source": "Wire", "url": "", "summary": ""}
                for n in reversed(range(12))
            ]
        return 404, {"error": "no such page"}


@pytest.fixture
def world(monkeypatch, tmp_path):
    state = World(tmp_path / "trades.csv")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlparse(self.path)
            status, data = state.answer(url.path, parse_qs(url.query))
            payload = json.dumps(data).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    monkeypatch.setattr(finnhub, "URL", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    yield state
    server.shutdown()
    server.server_close()
