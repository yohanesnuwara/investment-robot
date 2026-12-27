# investment-robot

A small robot that trades one US stock with $10 of fake money at real prices. It has no broker and cannot touch real money. It is a learning project, not financial advice.

Fixed rules make every buy decision and every price-based sale. Claude runs the robot about once an hour and reads the news. It can use the news to skip a buy or to sell early, and it cannot make the robot buy.

## Rules

All numbers are in [`config.toml`](config.toml).

| Situation | What the robot does |
|---|---|
| Holds nothing | Buys with the whole budget ($10) |
| Price 8% or more below the buy price | Sells everything |
| Price 15% or more above the buy price | Sells everything |
| Price 30% or more away from the buy price | Waits for a person, because it may be a stock split |
| Sold in the last 5 days | Waits |
| Anything else | Holds |

## Safety limits

- **$10 cap.** The code refuses a larger budget. Losses shrink the next buy and gains do not grow it, so all losses together cannot exceed the budget.
- **One stock, two trades a day.**
- **Off switch.** `enabled = false` in `config.toml` stops all trades, sells included.
- **It stops when unsure.** The robot makes no trade if the market is closed (weekends, holidays and early closes included), the last price is over 15 minutes old, or `trades.csv` does not add up.

## Where things are kept

Every fake trade is one line in `trades.csv`, which appears after the first trade. That file is the whole account, so commit it after each trade. To test another stock, rename it and a new one is started.

Prices and news come from [Finnhub](https://finnhub.io). Only `robot/finnhub.py` knows about it, so another source can replace it.

## Limitations

- Checks are about an hour apart, so a sudden drop can pass 8% before the robot sells.
- Fake trades happen at exactly the last price, with no fees. Real trades cost a little more.
- Dividends are not counted.

## Setup

1. Get a free API key at [finnhub.io](https://finnhub.io).
2. Set `symbol` in `config.toml`.
3. Install Python 3.11 or newer, then:

```bash
pip install -r requirements.txt
```

4. Give the robot the key as the environment variable `FINNHUB_TOKEN`. **Never put it in this repository. It is public.** In a Claude Code cloud session, save it as a network secret for `finnhub.io` with the header `X-Finnhub-Token` instead, and the robot needs no variable.

## Commands

Show the position, the decision and the news, without trading:

```bash
python -m robot check
```

Make the trade the rules call for, if there is one:

```bash
python -m robot trade
```

Sell early:

```bash
python -m robot sell --reason "why"
```

Every report shows `robot_usd` next to `buy_and_hold_usd`, which is what the same $10 would be worth if the first purchase had never been sold.

[`ROUTINE.md`](ROUTINE.md) is what Claude follows at each hourly check.

## Tests

The tests use a stand-in for Finnhub, so they need no key:

```bash
python -m pytest -q
```
