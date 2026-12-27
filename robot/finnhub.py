"""Prices and news from Finnhub. To use another source, write a class with the same two methods."""

import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import requests

URL = "https://finnhub.io/api/v1"


class PriceError(RuntimeError):
    pass


def from_unix(seconds):
    return datetime.fromtimestamp(int(seconds), timezone.utc)


class Finnhub:
    def __init__(self):
        self.http = requests.Session()
        if token := os.environ.get("FINNHUB_TOKEN"):
            self.http.headers["X-Finnhub-Token"] = token
        # Without it, a proxy that adds the key itself is assumed (Claude Code network secrets).

    def _get(self, path, **params):
        try:
            r = self.http.get(URL + path, params=params, timeout=20)
        except requests.RequestException as e:
            raise PriceError(f"Finnhub {path} failed: {e}") from e
        if not r.ok:
            raise PriceError(f"Finnhub {path} answered {r.status_code}: {r.text[:300]}")
        return r.json(parse_float=Decimal)

    def last_price(self, symbol):
        """The last price and when it was traded."""
        q = self._get("/quote", symbol=symbol)
        # Finnhub answers an unknown stock with zeros instead of an error.
        if not q.get("c") or not q.get("t"):
            raise PriceError(f"Finnhub has no price for {symbol}")
        return Decimal(q["c"]), from_unix(q["t"])

    def news(self, symbol, now, days=3, limit=10):
        rows = self._get(
            "/company-news", symbol=symbol, **{"from": (now - timedelta(days=days)).date(), "to": now.date()}
        )
        rows.sort(key=lambda r: r["datetime"], reverse=True)
        return [
            {"time": from_unix(r["datetime"]), **{k: r.get(k) for k in ("headline", "summary", "source", "url")}}
            for r in rows[:limit]
        ]
