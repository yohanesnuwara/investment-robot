# investment-robot

An experiment: Claude, an AI agent, manages $10 of fake money in one US stock at real prices. About once an hour it looks at the market and the news, decides to buy, sell or hold, and writes down why. There are no fixed buy or sell rules, no broker and no real money. It is a learning project, not financial advice.

The question it tries to answer: **does Claude do better than putting the $10 in once and just holding?**

## How it works

| Part | Who does it |
|---|---|
| Collect the price, news, company filings, earnings, analyst ratings, insider trades and wider market | The code (`look`) |
| Weigh it all and decide | Claude, following [`ROUTINE.md`](ROUTINE.md) |
| Know what is normal for the stock | [`BACKGROUND.md`](BACKGROUND.md), from 22 years of prices and a year of news |
| Keep the limits, do the arithmetic, record the trade | The code (`buy`, `sell`, `hold`) |

## Limits

Claude cannot break these, because the code refuses:

- **Fake money only.** No broker is connected.
- **$10 at the start**, and never more than the cash in the account. It cannot borrow.
- **One stock and two trades a day**, both set in [`config.toml`](config.toml).
- **Off switch.** `enabled = false` in `config.toml` stops everything.
- **No decision** while the market is closed (weekends, holidays and early closes included), when the last price is over 15 minutes old, or when the records do not add up.

## Where things are kept

- `trades.csv` is the account: one line for every fake trade. It appears after the first one.
- `chart/data.json` is the journal: every decision with its reason, holds included. It is published with a private chart page and not here, because it holds a price for every check and those belong to Finnhub.
- `chart/history.json` holds past prices from the open dataset [yahoo-finance-data](https://huggingface.co/datasets/defeatbeta/yahoo-finance-data) and the events that moved them. It is kept with the chart page too.
- `chart/lightweight-charts.js` draws the candles. It is [TradingView Lightweight Charts](https://github.com/tradingview/lightweight-charts) 5.3.0, copied unchanged under the Apache 2.0 licence in `chart/lightweight-charts.LICENSE`.

Prices, news and company data come from [Finnhub](https://finnhub.io). Only `robot/finnhub.py` knows about it, so another source can replace it.

## Limitations

- Checks are about an hour apart, so Claude can miss sudden moves.
- Fake trades happen at exactly the last price, with no fees. Real trades cost a little more.
- Dividends are not counted.
- A stock split is not handled. It needs a correction by hand.
- One stock over a few weeks says little about skill. Luck can easily decide the result.

## Setup

1. Get a free API key at [finnhub.io](https://finnhub.io).
2. Install Python 3.11 or newer, then:

```bash
pip install -r requirements.txt
```

3. Give the robot the key as the environment variable `FINNHUB_TOKEN`. **Never put it in this repository. It is public.** In a Claude Code cloud session, save it as a network secret for `finnhub.io` with the header `X-Finnhub-Token` instead, and the robot needs no variable.
4. Start the journal:

```bash
python -m robot start "Ormat Technologies"
```

## Commands

See everything and change nothing:

```bash
python -m robot look
```

Decide:

```bash
python -m robot buy --usd 5 --reason "why"
```

```bash
python -m robot sell --all --reason "why"
```

```bash
python -m robot hold --reason "why"
```

## Tests

The tests use a stand-in for Finnhub, so they need no key:

```bash
python -m pytest -q
```
