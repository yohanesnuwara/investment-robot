# investment-robot

An experiment: Claude, an AI agent, manages $10 of fake money in one US stock at real prices, and tries to learn from its own mistakes. There are no fixed buy or sell rules, no broker and no real money. It is a learning project, not financial advice.

It tries to answer two questions:

1. **Does Claude do better than putting the $10 in once and just holding?**
2. **Do its lessons make its forecasts better?**

## How it works

**Before the US market opens,** Claude forecasts where three stocks will close that day, First Solar, NVIDIA and Microsoft, and writes a what-if plan for First Solar, the one it trades. **While the market is open,** about once an hour, it looks at the price and the news, decides to buy, sell or hold, and writes down why. **The next morning** the code scores the forecasts, and Claude writes down what it learned.

| Part | Who does it |
|---|---|
| Collect prices, early prices, news, filings, earnings, analyst ratings, insider trades and the wider market | The code (`facts`, `look`) |
| Forecast, plan, decide and write lessons | Claude, following [`ROUTINE.md`](ROUTINE.md) |
| Know what is normal for the stock | [`BACKGROUND.md`](BACKGROUND.md), from 20 years of prices and a year of news |
| Keep the limits, record trades, score forecasts and lessons | The code |

## How it learns

- **[`forecasts.csv`](forecasts.csv) is the proof.** Each forecast gives a chance of going up and a range that should hold 8 times in 10. It is saved before the market opens and the code refuses to change it.
- **[`LESSONS.md`](LESSONS.md) is the memory.** Each lesson says what to do differently, and the code counts how it did.
- **[`PLAN.md`](PLAN.md) is the plan for the day,** with what Claude expects to do in each case. Its older versions are in the file's history.

Before the first live day, fresh helpers practised on 2026 without seeing the future. [`practice/`](practice/README.md) has the rules and the results.

Claude is measured against three others on the same forecasts:

| Forecaster | What the comparison shows |
|---|---|
| A helper that never sees the lessons ([`HELPER.md`](HELPER.md)) | Whether the lessons help |
| What other people bet on: analysts, company managers, funds and public posts | Whether a second opinion is worth hearing |
| A simple rule: past share of up days, and the usual size of moves | Whether any of this beats simple arithmetic |

Two numbers show the errors, and lower is better for both. The **chance error** is the squared distance between the chance given and what happened: always saying 50% gives 0.25. The **range error** is the width of the range in percentage points, plus ten times the distance by which the price missed it, so a very wide range does not win. The code gives a verdict only after 30 forecasts on at least 10 days, and only when the difference is more than twice its standard error. With several comparisons, one can still look good or bad by luck.

## Limits

Claude cannot break these, because the code refuses:

- **Fake money only.** No broker is connected.
- **$10 at the start**, and never more than the cash in the account. It cannot borrow.
- **One stock and two trades a day**, both set in [`config.toml`](config.toml).
- **Off switch.** `enabled = false` in `config.toml` stops everything.
- **No forecast** for a day once its market has opened, and no change to an earlier one.
- **No decision** while the market is closed (weekends, holidays and early closes included), when the last price is over 15 minutes old, or when the records do not add up.

## Where things are kept

- `trades.csv` is the account: one line for every fake trade. It appears after the first one.
- `chart/data.json` is the journal: every decision with its reason, holds included, and the closing prices used for scoring. It is published with a private chart page and not here, because it holds a price for every check and those belong to Finnhub.
- `chart/history.json` holds past prices from the open dataset [yahoo-finance-data](https://huggingface.co/datasets/defeatbeta/yahoo-finance-data) and the events that moved them. It is kept with the chart page too.
- `chart/lightweight-charts.js` draws the candles. It is [TradingView Lightweight Charts](https://github.com/tradingview/lightweight-charts) 5.3.0, copied unchanged under the Apache 2.0 licence in `chart/lightweight-charts.LICENSE`.

Public bets and early prices come from [StockTwits](https://stocktwits.com). The robot uses the bullish or bearish tag of each post and the price that StockTwits puts on it, and never reads the text. Prices, news and company data come from [Finnhub](https://finnhub.io). Only `robot/finnhub.py` knows about it, so another source can replace it.

## Limitations

- An early price needs a new post on StockTwits. First Solar had one on 8 of 15 mornings in December 2026, NVIDIA and Microsoft get many more posts.
- Claude and its helper see early prices since 29 December 2026, and the simple rule does not. Beating the simple rule may therefore show only that early prices help.
- Checks are about an hour apart, so Claude can miss sudden moves.
- Fake trades happen at exactly the last price, with no fees. Real trades cost a little more.
- Dividends are not counted.
- A stock split is not handled. It needs a correction by hand.
- One stock over a few weeks says little about skill. Luck can easily decide the result.
- Other studies found that AI models are close to a coin flip at guessing the direction of a stock. Honest ranges and fewer avoidable mistakes are more realistic goals: with three forecasts a day, showing that Claude is right 55% of the time would take about ten months or longer.
- Claude also remembers things outside `LESSONS.md` while its session lasts, so the comparison with the helper is not perfect.

## Setup

1. Get a free API key at [finnhub.io](https://finnhub.io).
2. Install Python 3.11 or newer, then:

```bash
pip install -r requirements.txt
```

3. Give the robot the key as the environment variable `FINNHUB_TOKEN`. **Never put it in this repository. It is public.** In a Claude Code cloud session, save it as a network secret for `finnhub.io` with the header `X-Finnhub-Token` instead, and the robot needs no variable.
4. Start the journal:

```bash
python -m robot start "First Solar"
```

## Commands

```bash
python -m robot morning                      # score the finished forecasts and get ready for today
python -m robot facts                        # the data on every stock to forecast
python -m robot forecast FSLR --up 55 --low -2.1 --high 2.4 --lessons "L2" --reason "why"
python -m robot posts                        # count the public bets on StockTwits
python -m robot look                         # the account, the price, the news and earlier decisions
python -m robot buy --usd 5 --reason "why"
python -m robot sell --all --reason "why"    # or --usd 5
python -m robot hold --reason "why"
python -m robot.replay NAME                  # play 2026 back, one morning at a time
python -m robot page                         # copy forecasts, plan and lessons to the page's data
python -m pytest                             # the tests, with a stand-in for Finnhub
```
