# investment-robot: impact plan

An experiment: Claude, an AI agent, practises impact investing with $10 of fake money in one US stock at real prices. Once a day it first asks whether the company still does good, then whether the price makes sense. It decides to buy, sell or hold, and writes down why. There is no broker and no real money. It is a learning project, not financial advice.

This is the `impact-trading` branch. The `main` branch runs a separate account with about one check an hour and no impact check.

The question it tries to answer: **can Claude own a company for its impact, and still do at least as well as just holding?**

## How it works

| Part | Who does it |
|---|---|
| Collect the price, news, company filings, earnings, analyst ratings, insider trades and wider market | The code (`look`) |
| Argue for owning, argue against, and check the impact | Three helper agents, following [`HELPERS.md`](HELPERS.md) |
| Look back at earlier decisions, weigh it all and decide | Claude, following [`ROUTINE.md`](ROUTINE.md) |
| Say why the company is owned, and what would end that | [`IMPACT.md`](IMPACT.md) |
| Keep the limits, do the arithmetic, record the trade | The code (`buy`, `sell`, `hold`) |

## Limits

Claude cannot break these, because the code refuses:

- **Fake money only.** No broker is connected.
- **$10 at the start**, and never more than the cash in the account. It cannot borrow.
- **One stock and one trade a day**, both set in [`config.toml`](config.toml).
- **No buying when the impact reason is broken.**
- **Off switch.** `enabled = false` in `config.toml` stops everything.
- **No decision** while the market is closed (weekends, holidays and early closes included), when the last price is over 15 minutes old, or when the records do not add up.

## Where things are kept

- `trades.csv` is the account: one line for every fake trade. It appears after the first one.
- `chart/data.json` is the journal: every decision with its reason, holds included, with its impact check. It is published with a private chart page and not here, because it holds a price for every check and those belong to Finnhub.
- `chart/impact.json` holds the company's yearly impact figures and the open concerns, with sources. The chart page shows them.

Prices, news and company data come from [Finnhub](https://finnhub.io). Only `robot/finnhub.py` knows about it, so another source can replace it.

## Limitations

- Fake money has no impact. It cannot vote or talk to the company, which real impact investors do.
- The impact figures are the company's own estimates.
- There is one decision a day, so Claude can miss sudden moves.
- Fake trades happen at exactly the last price, with no fees. Real trades cost a little more.
- Dividends are not counted.
- A stock split is not handled. It needs a correction by hand.
- One stock over a few months says little about skill. Luck can easily decide the result.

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
python -m robot buy --usd 5 --impact holds --reason "why"
```

```bash
python -m robot sell --all --impact broken --reason "why"
```

```bash
python -m robot hold --impact holds --reason "why"
```

## Tests

The tests use a stand-in for Finnhub, so they need no key:

```bash
python -m pytest -q
```
