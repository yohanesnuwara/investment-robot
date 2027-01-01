# Lessons

What Claude has learned from its own forecasts and decisions, and from helpers who [practised on 2026](practice/README.md). The code fills in the score and the evidence lines. The rest is written by Claude.

## Score

Every morning four forecasters say where each stock will close that day. In the last two columns, lower is better.

<!-- score -->
| Who | Forecasts | Direction right | Inside the range | Chance error | Range error |
|---|---|---|---|---|---|
| Claude, with the lessons | 12 | 4 of 10 | 12 of 12 | 0.252 | 6.52 |
| A helper without the lessons | 12 | 5 of 12 | 12 of 12 | 0.254 | 5.96 |
| What other people bet on | 12 | 5 of 12 | 12 of 12 | 0.284 | 6.19 |
| A simple rule | 12 | 2 of 8 | 12 of 12 | 0.263 | 9.02 |

- Claude against "a helper without the lessons", same 12 forecasts: too early to tell.
- Claude against "what other people bet on", same 12 forecasts: too early to tell.
- Claude against "a simple rule", same 12 forecasts: too early to tell.
<!-- end of score -->

## L1. Do not follow yesterday's move

- **Kind:** market pattern
- **Since:** 27 December 2026
- **Lesson:** a rise or fall yesterday is no reason by itself to expect more of the same today, or the opposite.
- **Where it comes from:** over ten years, following yesterday's direction was right on 48 to 49% of days for First Solar, NVIDIA and Microsoft. A [study of five AI models](https://arxiv.org/abs/2612.04972) found that they do this without noticing.
- **Evidence:** used in 1 forecast. Direction right 0 of 1, inside the range 1 of 1. Against the helper without lessons: too early to tell.

## L2. Make the range wide enough

- **Kind:** own mistake, expected
- **Since:** 27 December 2026
- **Lesson:** start from the simple rule's range. Make it narrower only for a strong reason, and wider when earnings or another known event falls on that day.
- **Where it comes from:** in the same study, ranges that should have held 80% of the time held only 67% for the next day.
- **Evidence:** used in 12 forecasts. Direction right 4 of 10, inside the range 12 of 12. Against the helper without lessons: too early to tell.

## L3. Be sure only when the price has already moved

- **Kind:** own mistake, expected
- **Since:** 27 December 2026
- **Lesson:** let the early price decide how sure to be, with the table in [`BACKGROUND.md`](BACKGROUND.md), and stay a little closer to 50 than it says because the market is not open yet. Big, clear news about the company from this morning also counts. Without either, stay between 48 and 52. A nice story or a strong opinion is not enough.
- **Where it comes from:** in the [practice on 2026](practice/README.md), a helper was right on 7 of 8 mornings when the news showed an early move, and on 24 of 47 without it. A [study of five AI models](https://arxiv.org/abs/2612.04972) found them right 52% of the time, close to a coin flip.
- **Evidence:** used in 12 forecasts. Direction right 4 of 10, inside the range 12 of 12. Against the helper without lessons: too early to tell.

## L4. Check when a news story really happened

- **Kind:** own mistake
- **Since:** 27 December 2026
- **Lesson:** find the date of the event itself before using it. Old events come back in new articles.
- **Where it comes from:** while preparing this project, a helper dated an event from about 2022 to 2026, and Claude also gave a lawsuit the wrong date.
- **Evidence:** used in 0 forecasts. Against the helper without lessons: too early to tell.

## L5. After earnings, look at the outlook for the year first

- **Kind:** market pattern, from practice
- **Since:** 27 December 2026
- **Lesson:** what the company says about the full year matters more than whether the last quarter beat the estimates. Do not expect the move to be over after one day.
- **Where it comes from:** the first day followed the outlook after 4 of 4 reports, and the move went on in 3 of 3. That is very few.
- **Evidence:** used in 0 forecasts. Against the helper without lessons: too early to tell.

## L6. Do not buy because analysts are positive

- **Kind:** own mistake, from practice
- **Since:** 27 December 2026
- **Lesson:** a higher rating or price target can help for a day. It is no reason to buy, and neither is good news that everybody has already read.
- **Where it comes from:** two weeks after 7 higher ratings, the price was lower in 5 cases. Two purchases on good news both lost money. The stock was falling for much of that time, which explains part of it.
- **Evidence:** used in 1 forecast. Direction right 0 of 0, inside the range 1 of 1. Against the helper without lessons: too early to tell.

## L7. After a big fall, do not hurry to sell or to buy

- **Kind:** own mistake, from practice
- **Since:** 27 December 2026
- **Lesson:** after a fall of 5% or more, wait at least a day. A weak outlook from the company is the exception, see L5.
- **Where it comes from:** after 10 such falls the next day was up 7 times, but two weeks later the price was higher only 3 times. All 3 purchases right after such a fall lost money.
- **Evidence:** used in 0 forecasts. Against the helper without lessons: too early to tell.

## L8. Buy rarely, and keep about a fifth in cash

- **Kind:** own mistake, from practice
- **Since:** 27 December 2026
- **Lesson:** do not spend the last cash on a small idea. Without a clear reason today, do nothing.
- **Where it comes from:** 6 of 7 purchases in the practice were lower some weeks later, and there was no cash left for the last 23 mornings. In the test this was the lesson that made the difference. It depends on a falling stock: when the price rises, cash costs money.
- **Evidence:** used in 0 forecasts. Against the helper without lessons: too early to tell.

## Dropped lessons

A dropped lesson keeps its number here, with the reason.

- **P2, narrower ranges on quiet days** (from practice, never used live): it goes against L2, and the ranges made with it were too narrow in the test. They held on 55 of 76 mornings, and on 62 of 76 without it.
