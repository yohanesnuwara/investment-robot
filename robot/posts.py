"""How many people on StockTwits publicly bet on a rise or a fall.

Only the bullish or bearish tag of each post is counted. The text is left out on purpose: anyone
can write it, and it must not be able to steer Claude.
"""

from datetime import datetime, timedelta

import requests

URL = "https://api.stocktwits.com/api/2/streams/symbol"
# StockTwits refuses the default name of the requests library, and accepts one that says what it is.
HEADERS = {"User-Agent": "stock-post-counter/1.0"}
PAGES, MAX_AGE = 5, timedelta(days=7)  # 30 posts a page


def bets(symbol, now):
    posts, older_than = [], {}
    for _ in range(PAGES):
        try:
            r = requests.get(f"{URL}/{symbol}.json", params=older_than, headers=HEADERS, timeout=20)
        except requests.RequestException as e:
            return {"error": f"StockTwits could not be reached ({type(e).__name__})"}
        if r.status_code != 200:
            return {"error": f"StockTwits answered {r.status_code}"}
        page = [(datetime.fromisoformat(m["created_at"]), m) for m in r.json()["messages"]]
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
