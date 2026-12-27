"""Talks to Alpaca. The trading address is the paper one and there is no setting to change it."""

import os
import re
from datetime import datetime, timedelta
from decimal import Decimal

import requests

from .ledger import Order

TRADING = "https://paper-api.alpaca.markets"
DATA = "https://data.alpaca.markets"
ORDER_PREFIX = "robot-"
ORDER_PAGE = 500  # the most Alpaca returns in one call


class AlpacaError(RuntimeError):
    pass


def parse_time(text):
    # Alpaca sends nanoseconds; Python keeps microseconds.
    return datetime.fromisoformat(re.sub(r"(\.\d{6})\d+", r"\1", text)) if text else None


class Alpaca:
    def __init__(self):
        self.http = requests.Session()
        key, secret = os.environ.get("ALPACA_KEY_ID"), os.environ.get("ALPACA_SECRET_KEY")
        if key and secret:
            self.http.headers.update({"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret})
        # Without them, a proxy that adds the login itself is assumed (Claude Code network secrets).

    def _call(self, method, url, missing_ok=False, **kwargs):
        try:
            r = self.http.request(method, url, timeout=20, **kwargs)
        except requests.RequestException as e:
            raise AlpacaError(f"{method} {url} failed: {e}") from e
        if missing_ok and r.status_code == 404:
            return None
        if not r.ok:
            raise AlpacaError(f"{method} {url} answered {r.status_code}: {r.text[:300]}")
        return r.json(parse_float=Decimal)

    def clock(self):
        c = self._call("GET", f"{TRADING}/v2/clock")
        return parse_time(c["timestamp"]), c["is_open"]

    def position_qty(self, symbol):
        p = self._call("GET", f"{TRADING}/v2/positions/{symbol}", missing_ok=True)
        return Decimal(p["qty"]) if p else Decimal(0)

    def can_buy_fraction(self, symbol):
        a = self._call("GET", f"{TRADING}/v2/assets/{symbol}")
        return a["tradable"] and a["fractionable"]

    def orders(self, symbol):
        """Every order the robot itself has placed for this stock."""
        rows = self._call(
            "GET",
            f"{TRADING}/v2/orders",
            params={"status": "all", "symbols": symbol, "limit": ORDER_PAGE, "direction": "asc"},
        )
        if len(rows) >= ORDER_PAGE:
            raise AlpacaError("too many past orders to read in one call, so the budget cannot be checked")
        return [
            Order(
                side=r["side"],
                status=r["status"],
                created_at=parse_time(r["created_at"]),
                filled_at=parse_time(r["filled_at"]),
                filled_qty=Decimal(r["filled_qty"] or 0),
                filled_price=Decimal(r["filled_avg_price"] or 0),
            )
            for r in rows
            if r["client_order_id"].startswith(ORDER_PREFIX)
        ]

    def last_price(self, symbol):
        t = self._call("GET", f"{DATA}/v2/stocks/{symbol}/trades/latest", params={"feed": "iex"})["trade"]
        return Decimal(t["p"]), parse_time(t["t"])

    def news(self, symbol, now, days=3, limit=10):
        start = (now - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        rows = self._call(
            "GET", f"{DATA}/v1beta1/news", params={"symbols": symbol, "start": start, "limit": limit}
        )["news"]
        return [{k: r.get(k) for k in ("created_at", "headline", "summary", "source", "url")} for r in rows]

    def submit(self, symbol, side, order_id, usd=None, qty=None):
        """Sends one market order. Alpaca rejects a repeated order_id, so a retry cannot trade twice."""
        body = {
            "symbol": symbol,
            "side": side,
            "type": "market",
            "time_in_force": "day",
            "client_order_id": order_id,
        }
        body |= {"notional": str(usd)} if usd is not None else {"qty": str(qty)}
        return self._call("POST", f"{TRADING}/v2/orders", json=body)
