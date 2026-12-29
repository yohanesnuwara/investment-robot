"""Prices, market hours and news from Finnhub. Another source needs a class with the same methods."""

import os
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from functools import cached_property

import requests

from .ledger import NEW_YORK

URL = "https://finnhub.io/api/v1"
NORMAL_HOURS = "09:30-16:00"  # New York time
COMPARE_WITH = {"SPY": "large US companies", "QQQ": "large technology companies", "TAN": "solar companies"}
FIGURES = {
    "beta": "beta",
    "3MonthADReturnStd": "volatility_3_months",
    "52WeekLow": "low_52_weeks",
    "52WeekHigh": "high_52_weeks",
    "5DayPriceReturnDaily": "return_5_days_pct",
    "monthToDatePriceReturnDaily": "return_month_to_date_pct",
    "13WeekPriceReturnDaily": "return_13_weeks_pct",
    "52WeekPriceReturnDaily": "return_52_weeks_pct",
    "peTTM": "price_to_earnings",
    "forwardPE": "price_to_expected_earnings",
    "evEbitdaTTM": "ev_to_ebitda",
    "revenueGrowthTTMYoy": "revenue_growth_pct",
    "netProfitMarginTTM": "net_margin_pct",
    "totalDebt/totalEquityQuarterly": "debt_to_equity",
}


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
        """The last price, when it was traded, and the day's open, high and low so far."""
        q = self._get("/quote", symbol=symbol)
        # Finnhub answers an unknown stock with zeros instead of an error.
        if not q.get("c") or not q.get("t"):
            raise PriceError(f"Finnhub has no price for {symbol}")
        day = {name: q[key] for name, key in (("open", "o"), ("high", "h"), ("low", "l")) if q.get(key)}
        return Decimal(q["c"]), from_unix(q["t"]), day

    def market_hours(self, day):
        """When the US market opens and closes on this New York date, or None if it stays closed."""
        hours = self._special_hours.get(day.isoformat(), NORMAL_HOURS)
        if day.weekday() >= 5 or not hours:
            return None
        opens, closes = hours.split("-")
        return time.fromisoformat(opens), time.fromisoformat(closes)

    @cached_property
    def _special_hours(self):
        return {d["atDate"]: d["tradingHour"] for d in self._get("/stock/market-holiday", exchange="US")["data"]}

    def trading_day_before(self, day):
        day -= timedelta(days=1)
        while not self.market_hours(day):
            day -= timedelta(days=1)
        return day

    def closes(self, symbol, now):
        """The final closing prices in the last quote, by date: at most the last two."""
        q = self._get("/quote", symbol=symbol)
        if not q.get("c") or not q.get("pc") or not q.get("t"):
            raise PriceError(f"Finnhub has no price for {symbol}")
        day, now = from_unix(q["t"]).astimezone(NEW_YORK).date(), now.astimezone(NEW_YORK)
        found = {self.trading_day_before(day): Decimal(q["pc"])}
        hours = self.market_hours(day)
        if hours and (now.date() > day or now.time() >= hours[1]):
            found[day] = Decimal(q["c"])
        return found

    def usual_reach(self, symbol):
        """How far the stock usually moves in a day, in percent: 8 days in 10 stay within it."""
        yearly = self._get("/stock/metric", symbol=symbol, metric="all")["metric"].get("3MonthADReturnStd")
        if not yearly:
            raise PriceError(f"Finnhub has no volatility for {symbol}")
        return round(Decimal(yearly) / Decimal(252).sqrt() * Decimal("1.28"), 1)

    def sold_or_bought_by_managers(self, symbol, today):
        """Finnhub's monthly balance of insider trades, from -100 (all sales) to 100 (all purchases)."""
        rows = self._get(
            "/stock/insider-sentiment", symbol=symbol, **{"from": today - timedelta(days=200), "to": today}
        )["data"]
        return {f"{r['year']}-{r['month']:02}": r["mspr"] for r in rows[-6:]}

    def background(self, symbol, now):
        """Everything else worth weighing. A part that fails is reported in its place, so one
        outage does not hide the rest."""
        today = now.date()

        def ago(days):
            return {"from": today - timedelta(days=days)}

        parts = {
            "last_trading_day": lambda: self._last_trading_day(symbol),
            "other_markets_that_day_pct": lambda: {
                f"{s} ({what})": self._get("/quote", symbol=s)["dp"] for s, what in COMPARE_WITH.items()
            },
            "figures": lambda: self._figures(symbol),
            "analysts": lambda: [
                {k: r[k] for k in ("period", "strongBuy", "buy", "hold", "sell", "strongSell")}
                for r in self._get("/stock/recommendation", symbol=symbol)[:3]
            ],
            "next_earnings": lambda: [
                {k: r[k] for k in ("date", "hour", "epsEstimate")}
                for r in self._get(
                    "/calendar/earnings", symbol=symbol, **{"from": today, "to": today + timedelta(days=100)}
                )["earningsCalendar"]
            ],
            "past_earnings": lambda: [
                {k: r[k] for k in ("period", "actual", "estimate", "surprisePercent")}
                for r in self._get("/stock/earnings", symbol=symbol)[:4]
            ],
            "insider_trades": lambda: [
                {k: r[k] for k in ("transactionDate", "name", "change", "transactionPrice", "transactionCode")}
                for r in self._get("/stock/insider-transactions", symbol=symbol, **ago(90))["data"][:8]
            ],
            "insider_balance_by_month": lambda: self.sold_or_bought_by_managers(symbol, today),
            "filings": lambda: [
                {"form": r["form"], "date": r["filedDate"][:10], "url": r["reportUrl"]}
                for r in self._get("/stock/filings", symbol=symbol, **ago(30))[:8]
            ],
            "news": lambda: self._news(symbol, today),
        }
        found = {}
        for name, get in parts.items():
            try:
                found[name] = get()
            except (PriceError, KeyError, TypeError) as e:
                found[name] = f"not available: {e!r}"
        return found

    def _last_trading_day(self, symbol):
        """Today once the market has opened, and the trading day before until then."""
        q = self._get("/quote", symbol=symbol)
        return {
            "date": from_unix(q["t"]).astimezone(NEW_YORK).date(),
            "change_pct": q["dp"],
            "open": q["o"],
            "high": q["h"],
            "low": q["l"],
            "last_price": q["c"],
            "close_before": q["pc"],
        }

    def _figures(self, symbol):
        m = self._get("/stock/metric", symbol=symbol, metric="all")["metric"]
        return {name: m.get(key) for key, name in FIGURES.items()}

    def _news(self, symbol, today, days=7, limit=15):
        rows = self._get("/company-news", symbol=symbol, **{"from": today - timedelta(days=days), "to": today})
        rows.sort(key=lambda r: r["datetime"], reverse=True)
        return [
            {"time": from_unix(r["datetime"]), **{k: r.get(k) for k in ("headline", "summary", "source", "url")}}
            for r in rows[:limit]
        ]
