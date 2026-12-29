"""What StockTwits shows: how many people publicly bet on a rise or a fall, and early prices.

Only the bullish or bearish tag of each post is used, and the price that StockTwits itself puts
on it. The text is left out on purpose: anyone can write it, and it must not be able to steer Claude.
"""

from datetime import datetime, timedelta
from decimal import Decimal

import requests

URL = "https://api.stocktwits.com/api/2/streams/symbol"
# StockTwits refuses the default name of the requests library, and accepts one that says what it is.
HEADERS = {"User-Agent": "stock-post-counter/1.0"}
PAGES, MAX_AGE = 5, timedelta(days=7)  # 30 posts a page


class PostsError(RuntimeError):
    pass


def _page(symbol, **older_than):
    """Up to 30 posts with their times, newest first."""
    try:
        r = requests.get(f"{URL}/{symbol}.json", params=older_than, headers=HEADERS, timeout=20)
    except requests.RequestException as e:
        raise PostsError(f"StockTwits could not be reached ({type(e).__name__})") from e
    if r.status_code != 200:
        raise PostsError(f"StockTwits answered {r.status_code}")
    return [(datetime.fromisoformat(m["created_at"]), m) for m in r.json()["messages"]]


def last_price(symbol):
    """The price on the newest post that has one, and when it was posted, or None. Unlike
    Finnhub's free prices it also moves before the market opens and after it closes."""
    for at, m in _page(symbol):
        for p in m.get("prices") or []:
            if p["symbol"] == symbol and p.get("price"):
                return Decimal(p["price"]), at
    return None


def bets(symbol, now):
    posts, older_than = [], {}
    for _ in range(PAGES):
        try:
            page = _page(symbol, **older_than)
        except PostsError as e:
            return {"error": str(e)}
        posts += [(at, m) for at, m in page if now - at <= MAX_AGE]
        if not page or now - page[-1][0] > MAX_AGE:
            break
        older_than = {"max": page[-1][1]["id"]}
    # One vote for each person: the newest tag counts.
    votes = {}
    for _, m in posts:
        tag = (m["entities"].get("sentiment") or {}).get("basic")
        if tag:
            votes.setdefault(m["user"]["id"], tag)
    return {
        "posts": len(posts),
        "oldest": posts[-1][0].isoformat() if posts else None,
        "people_betting_on_a_rise": sum(v == "Bullish" for v in votes.values()),
        "people_betting_on_a_fall": sum(v == "Bearish" for v in votes.values()),
    }
