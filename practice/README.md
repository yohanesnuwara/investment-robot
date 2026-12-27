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

## Results

Finished on 27 December 2026. All five helpers used only what they were allowed to use.

| Test, November and December | With lessons | Without lessons | Just holding |
|---|---|---|---|
| What $10 became | $9.01 and $8.97 | $8.34 and $8.17 | $8.37 |
| Average share in the stock | 64% and 58% | 91% and 92% | 100% |
| Gain from timing | +0.4% and -1.2% | -2.5% and -4.2% | 0 |
| Prices inside the range (goal: 80%) | 28 and 27 of 38 | 31 and 31 of 38 | |

- **The lessons lost less money, but not through better timing.** Their helpers simply kept more cash while the stock fell. Doing nothing at all would have kept the whole $10. All the timing figures are small enough to be luck.
- **The forecasts were not better.** There was no clear difference with or without lessons, in the chance of going up or in the range.
- **Most purchases came at a bad moment.** Five trading days later the price was higher after 3 of 21 purchases, practice included. On a random day in the same periods it was higher 43% of the time in the practice and 30% in the test. Several helpers bought on nearly the same days, so this is less proof than 21 cases suggest.
- **All four saw the clearest news.** On the morning after the US elections they gave 86 to 92% for a rise, and the stock rose 4.6%. The two without lessons did not need a lesson for that.

The practice from January to October ended at $7.23, against $6.56 for just holding. The helper said that it faintly remembered two events of that time.

### What was decided

The lessons were not clearly worse, so by the rules written before the test they go into [`LESSONS.md`](../LESSONS.md), and the live score keeps judging them. There is one change to that rule: **P2 is left out.** It asks for narrower ranges, its own author called it untested, it goes against lesson L2, and the ranges made with it were too narrow in the test.

### What this does not show

It is one stock, in a year when it fell, with four helpers who see the same news and think alike. It cannot show how the lessons do when the stock rises. Keeping cash would then cost money.
