import json
import threading
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import pytest

from robot import __main__ as robot
from robot import finnhub, journal, posts
from robot.config import Config

LESSONS = """# Lessons

<!-- score -->
<!-- end of score -->

## L1. First

- **Lesson:** one
- **Evidence:** none

## L2. Second

- **Lesson:** two
- **Evidence:** none

## Dropped lessons

None.
"""


def make_cfg(**changes):
    base = dict(enabled=True, symbol="TEST", budget_usd=10, max_trades_per_day=2, max_price_age_minutes=15)
    base["usual_up_days"] = {changes.get("symbol", "TEST"): 50}
    return Config(**(base | changes))


@pytest.fixture
def cfg():
    return make_cfg()


class World:
    """A stand-in for Finnhub, a clock and an empty account. It answers over real HTTP."""

    def __init__(self, folder):
        self.trades_path, self.journal_path = folder / "trades.csv", folder / "data.json"
        self.files = robot.Files(
            self.trades_path, self.journal_path, folder / "forecasts.csv", folder / "LESSONS.md", folder / "PLAN.md", folder / "practice.md"
        )
        self.files.lessons.write_text(LESSONS)
        self.quotes, self.posts = {}, []
        self.now = datetime(2026, 3, 2, 15, 0, tzinfo=timezone.utc)  # Monday, 10:00 in New York
        self.price = 100
        self.price_age = timedelta(0)
        self.broken = {}
        self.asked = []
        journal.start(make_cfg(), "Test Co", self.journal_path)

    def do(self, cfg, action, usd=None, reason="because"):
        usd = usd and Decimal(str(usd))
        return robot.decide(
            cfg, finnhub.Finnhub(), action, reason, usd, self.now, self.files
        )

    def look(self, cfg):
        return robot.look(cfg, finnhub.Finnhub(), self.now, self.files)

    def morning(self, cfg):
        return robot.morning(cfg, finnhub.Finnhub(), self.now, self.files)

    def predict(self, cfg, up=60, low=-2, high=2, by="claude", lessons="", symbol="TEST"):
        low, high = Decimal(str(low)), Decimal(str(high))
        return robot.predict(
            cfg, finnhub.Finnhub(), symbol, by, up, low, high, lessons, "because", self.now, self.files
        )

    def trades(self):
        return self.trades_path.read_text().splitlines()[1:] if self.trades_path.exists() else []

    def notes(self):
        return json.loads(self.journal_path.read_text())

    def answer(self, path, query):
        self.asked.append(path)
        if path in self.broken:
            return self.broken[path], {"error": "stand-in error"}
        if path.startswith("/posts/"):
            start = int(query.get("max", ["0"])[0])
            return 200, {"messages": self.posts[start : start + 2]}
        now = int(self.now.timestamp())
        if path == "/quote":
            if query["symbol"] == ["NOPE"]:
                return 200, {"c": 0, "t": 0}
            if query["symbol"][0] in self.quotes:
                return 200, self.quotes[query["symbol"][0]]
            t = int((self.now - self.price_age).timestamp())
            return 200, {"c": self.price, "t": t, "dp": 1.5, "o": 99, "h": 101, "l": 98, "pc": 98.5}
        if path == "/company-news":
            return 200, [
                {"headline": f"Headline {n}", "datetime": now - 60 * n, "source": "Wire", "url": "", "summary": ""}
                for n in reversed(range(20))
            ]
        return 200, {
            "/stock/market-holiday": {
                "data": [
                    {"eventName": "Christmas", "atDate": "2026-12-25", "tradingHour": ""},
                    {"eventName": "Christmas", "atDate": "2026-12-24", "tradingHour": "09:30-13:00"},
                ]
            },
            "/stock/metric": {"metric": {"beta": 0.9, "3MonthADReturnStd": 31.5}},
            "/stock/recommendation": [
                {"period": "2026-03-01", "strongBuy": 1, "buy": 2, "hold": 3, "sell": 0, "strongSell": 0}
            ],
            "/calendar/earnings": {"earningsCalendar": [{"date": "2026-04-01", "hour": "amc", "epsEstimate": 1}]},
            "/stock/earnings": [{"period": "2025-12-31", "actual": 1, "estimate": 1, "surprisePercent": 0}],
            "/stock/insider-transactions": {"data": []},
            "/stock/insider-sentiment": {"data": [{"year": 2026, "month": 2, "mspr": -14.5}]},
            "/stock/filings": [{"form": "8-K", "filedDate": "2026-02-20 00:00:00", "reportUrl": "https://sec.test/x"}],
        }[path]


@pytest.fixture
def world(monkeypatch, tmp_path):
    state = World(tmp_path)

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
    monkeypatch.setattr(posts, "URL", f"http://127.0.0.1:{server.server_port}/posts")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    yield state
    server.shutdown()
    server.server_close()
