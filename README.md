# investment-robot

A small robot that trades one US stock with at most $10 on [Alpaca's](https://alpaca.markets) paper account: real prices, fake money. It is a learning project, not financial advice.

Fixed rules make every buy decision and every price-based sale. Claude runs the robot about once an hour and reads the news. It can use the news to skip a buy or to sell early, and it cannot make the robot buy.

## Rules

All numbers are in [`config.toml`](config.toml).

| Situation | What the robot does |
|---|---|
| Holds nothing | Buys with the whole budget ($10) |
| Price 8% or more below the average buy price | Sells everything |
| Price 15% or more above the average buy price | Sells everything |
| Sold in the last 5 days | Waits |
| Anything else | Holds |

## Safety limits

- **Fake money only.** The paper trading address is fixed in `robot/alpaca.py`, and no setting changes it.
- **$10 cap.** The code refuses a larger budget. Losses shrink the next buy and gains do not grow it, so all losses together cannot exceed the budget.
- **One stock, two orders a day.**
- **Off switch.** `enabled = false` in `config.toml` stops all orders, sells included.
- **It stops when unsure.** The robot places no order if the market is closed, the last price is over 15 minutes old, an earlier order is still open, or the account does not match the robot's own orders (a manual trade or a stock split).

## Limitations

- Checks are about an hour apart, so a sudden drop can pass 8% before the robot sells.
- Prices come from the IEX exchange, the free feed. A rarely traded stock may often have no recent IEX price, and then the robot does nothing.
- Paper orders do not behave exactly like real ones.

## Setup

1. Sign up at [app.alpaca.markets](https://app.alpaca.markets) and select the **Paper** account.
2. Generate an API key there. Copy the secret straight away, because Alpaca shows it only once.
3. Set `symbol` in `config.toml`.
4. Install Python 3.11 or newer, then:

```bash
pip install -r requirements.txt
```

5. Give the robot the paper keys as environment variables, `ALPACA_KEY_ID` and `ALPACA_SECRET_KEY`. **Never put them in this repository. It is public.** In a Claude Code cloud session, save them as network secrets instead, and the robot needs no variables.

## Commands

Show the position, the decision and the news, without placing an order:

```bash
python -m robot check
```

Place the order the rules call for, if there is one:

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

The tests run against a stand-in for Alpaca, so they need no account:

```bash
python -m pytest -q
```
