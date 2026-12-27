import json
import threading
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import pytest

from robot import alpaca
from robot.config import Config


@pytest.fixture
def cfg():
    return make_cfg()


def make_cfg(**changes):
    base = dict(
        enabled=True,
        symbol="TEST",
        budget_usd=10,
        stop_loss_pct=8,
        take_profit_pct=15,
        rebuy_after_days=5,
        max_orders_per_day=2,
        max_price_age_minutes=15,
    )
    return Config(**(base | changes))


class FakeAlpaca:
    """A stand-in that fills market orders at once and answers over real HTTP."""

    def __init__(self):
        self.now = datetime(2026, 3, 2, 15, 0, tzinfo=timezone.utc)
        self.is_open = True
        self.price = Decimal(100)
        self.price_age = timedelta(0)
        self.fractionable = True
        self.fill = True
        self.position = Decimal(0)
        self.orders = []
        self.requests = []

    def stamp(self, t):
        return t.strftime("%Y-%m-%dT%H:%M:%S.123456789Z")

    def answer(self, method, path, query, body):
        self.requests.append((method, path, query, body))
        if path == "/v2/clock":
            return 200, {"timestamp": self.now.isoformat(), "is_open": self.is_open}
        if path == "/v2/assets/TEST":
            return 200, {"tradable": True, "fractionable": self.fractionable}
        if path == "/v2/positions/TEST":
            if self.position == 0:
                return 404, {"message": "position does not exist"}
            return 200, {"qty": str(self.position)}
        if path == "/v2/stocks/TEST/trades/latest":
            return 200, {"trade": {"p": float(self.price), "t": self.stamp(self.now - self.price_age)}}
        if path == "/v1beta1/news":
            return 200, {"news": [{"headline": "Test headline", "created_at": self.stamp(self.now)}]}
        if path == "/v2/orders" and method == "GET":
            return 200, self.orders
        if path == "/v2/orders" and method == "POST":
            if any(o["client_order_id"] == body["client_order_id"] for o in self.orders):
                return 422, {"message": "client_order_id must be unique"}
            return 200, self.place(body)
        return 404, {"message": "no such page"}

    def place(self, body):
        if "notional" in body:
            qty = (Decimal(body["notional"]) / self.price).quantize(Decimal("1e-9"), "ROUND_DOWN")
        else:
            qty = Decimal(body["qty"])
        order = {
            "client_order_id": body["client_order_id"],
            "side": body["side"],
            "status": "filled" if self.fill else "accepted",
            "created_at": self.stamp(self.now),
            "filled_at": self.stamp(self.now) if self.fill else None,
            "filled_qty": str(qty) if self.fill else "0",
            "filled_avg_price": str(self.price) if self.fill else None,
        }
        if self.fill:
            self.position += qty if body["side"] == "buy" else -qty
        self.orders.append(order)
        return order


@pytest.fixture
def fake(monkeypatch):
    state = FakeAlpaca()

    class Handler(BaseHTTPRequestHandler):
        def reply(self):
            url = urlparse(self.path)
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length)) if length else None
            status, data = state.answer(self.command, url.path, parse_qs(url.query), body)
            payload = json.dumps(data).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        do_GET = do_POST = reply

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}"
    monkeypatch.setattr(alpaca, "TRADING", url)
    monkeypatch.setattr(alpaca, "DATA", url)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    yield state
    server.shutdown()
    server.server_close()
