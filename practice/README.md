# Practice on 2026

Before trading live, the robot plays 2026 back, one morning at a time. At each morning it sees only what was known then: earlier prices, and news from before 08:45 New York time. It makes a forecast and a decision, which the code locks, and then sees what happened.

These rules were written before the first run.

## The two parts

| Part | Period | Share | Purpose |
|---|---|---|---|
| Practice | January to October 2026, 66 mornings | about 80% | Make decisions, see the results, write lessons |
| Test | November and December 2026, 38 mornings | about 20% | Check whether the lessons help |

## Who decides

The Claude that runs the robot has already read what happened to First Solar in 2026, so it cannot take part. Fresh helpers do it instead. They get no hint of what is coming and may use only the playback command.

Claude's built-in knowledge ends in October 2026. A helper may therefore remember parts of the practice period, so good results there prove nothing. **Only the test counts.**

1. One helper goes through the practice and writes at most six lessons.
2. Four new helpers go through the test: two with those lessons and two without.

## How it is judged

- **Forecasts:** the same scores as in the live robot, against the simple rule and against the helpers without lessons.
- **Decisions:** the stock fell in 2026, so anyone who kept cash beats "just holding". That is not skill. The score therefore also shows the **gain from timing**: what choosing the moments added, compared with keeping the same average share in the stock all the time. A gain smaller than twice its luck figure could easily be luck.

## What happens with the lessons

- If the helpers with lessons do clearly worse in the test, none of the lessons is used.
- Otherwise they go into `LESSONS.md`, marked as coming from practice, and the live score keeps judging them. 38 mornings are too few to prove a small improvement.
- The test is used once. The lessons are not changed after it to make it look better.

## Data

Prices: [yahoo-finance-data](https://huggingface.co/datasets/defeatbeta/yahoo-finance-data) by defeatbeta (ODC-By licence). News: Finnhub. Both are in `market.json`, which is not in this repository because the news belongs to Finnhub. Trades happen at the day's opening price, without fees.
