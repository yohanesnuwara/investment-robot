"""Daily forecasts: written before the market opens, never changed, and scored by this code.

Each line in forecasts.csv says where one stock will close today compared with the last close.
Closing prices are kept in the journal, so the results are worked out again each time.
"""

import csv
import re
from dataclasses import astuple, dataclass, fields
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from statistics import mean, stdev

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PATH, LESSONS_PATH = ROOT / "forecasts.csv", ROOT / "LESSONS.md"
WHO = {
    "claude": "Claude, with the lessons",
    "no_lessons": "A helper without the lessons",
    "others": "What other people bet on",
    "simple": "A simple rule",
}
MOVE_LIMIT = 40  # percent. A larger move is more likely a stock split, so it is not scored.
ENOUGH, ENOUGH_DAYS = 30, 10  # forecasts and days before any verdict
MISS_COST = 10  # the usual cost for missing a range that should hold 8 times in 10


class ForecastError(ValueError):
    pass


@dataclass(frozen=True)
class Forecast:
    day: date
    symbol: str
    by: str
    up: int  # chance in percent that the stock closes higher
    low: Decimal  # the range, in percent, that should hold 8 times in 10
    high: Decimal
    lessons: str  # such as "L1 L3"
    reason: str

    def __post_init__(self):
        if self.by not in WHO:
            raise ForecastError(f"{self.by!r} is not one of {', '.join(WHO)}")
        if not 1 <= self.up <= 99:
            raise ForecastError("the chance of going up must be from 1 to 99")
        if not (self.low.is_finite() and self.high.is_finite() and -MOVE_LIMIT <= self.low < self.high <= MOVE_LIMIT):
            raise ForecastError(f"the range must go from a lower to a higher percentage, within {MOVE_LIMIT}")
        if not self.reason.strip():
            raise ForecastError("every forecast needs a reason")

    @property
    def key(self):
        return self.day, self.symbol, self.by


COLUMNS = [f.name for f in fields(Forecast)]


def read(path=DEFAULT_PATH):
    if not path.exists():
        return []
    with open(path, newline="") as f:
        rows = list(csv.reader(f))
    if not rows or rows[0] != COLUMNS:
        raise ForecastError(f"forecasts.csv must start with the line {','.join(COLUMNS)}")
    found = {}
    for number, row in enumerate(rows[1:], start=1):
        try:
            day, symbol, by, up, low, high, lessons, reason = row
            one = Forecast(date.fromisoformat(day), symbol, by, int(up), Decimal(low), Decimal(high), lessons, reason)
        except (ValueError, InvalidOperation) as e:
            raise ForecastError(f"forecasts.csv: forecast {number} cannot be read: {row} ({e})") from None
        if one.key in found:
            raise ForecastError(f"forecasts.csv: forecast {number} is there twice")
        found[one.key] = one
    return list(found.values())


def append(new, path=DEFAULT_PATH):
    if new.key in {f.key for f in read(path)}:
        raise ForecastError(f"{new.by} already made a forecast for {new.symbol} on {new.day}, and it cannot be changed")
    is_new = not path.exists()
    with open(path, "a", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        if is_new:
            out.writerow(COLUMNS)
        out.writerow(astuple(new))


def results(forecasts, closes):
    """Each forecast with what happened. "move" is None while the closing price is not known."""
    out = []
    for f in forecasts:
        known = closes.get(f.symbol, {})
        day = f.day.isoformat()
        before = max((d for d in known if d < day), default=None)
        move = (known[day] / known[before] - 1) * 100 if before and day in known else None
        r = {name: getattr(f, name) for name in ("symbol", "by", "up", "lessons", "reason")}
        r |= {"day": day, "low": float(f.low), "high": float(f.high), "move": None}
        if move is not None and abs(move) > MOVE_LIMIT:
            r["problem"] = f"it moved {move:.0f}%: check for a stock split"
        elif move is not None:
            miss = max(r["low"] - move, move - r["high"], 0)
            r |= {
                "move": round(move, 2),
                "inside": miss == 0,
                # Both are errors, so lower is better.
                "chance_error": (f.up / 100 - (move > 0)) ** 2,
                "range_error": r["high"] - r["low"] + MISS_COST * miss,
            }
            if f.up != 50:
                r["direction_right"] = (f.up > 50) == (move > 0)
        out.append(r)
    return out


def score(rs):
    """One line for each forecaster."""
    table = {}
    for by in WHO:
        mine = [r for r in rs if r["by"] == by and r["move"] is not None]
        if mine:
            calls = [r["direction_right"] for r in mine if "direction_right" in r]
            table[by] = {
                "forecasts": len(mine),
                "direction_right": f"{sum(calls)} of {len(calls)}",
                "inside_range": f"{sum(r['inside'] for r in mine)} of {len(mine)}",
                "chance_error": round(mean(r["chance_error"] for r in mine), 3),
                "range_error": round(mean(r["range_error"] for r in mine), 2),
            }
    return table


def compare(rs, other, only=lambda r: True):
    """Claude against another forecaster on the same stocks and days.

    Stocks move together, so each day counts once. A difference counts as real only when it is
    more than twice its standard error.
    """
    scored = {(r["day"], r["symbol"], r["by"]): r for r in rs if r["move"] is not None}
    pairs = [
        (r, scored[r["day"], r["symbol"], other])
        for r in scored.values()
        if r["by"] == "claude" and only(r) and (r["day"], r["symbol"], other) in scored
    ]
    days = sorted({mine["day"] for mine, _ in pairs})
    verdict = {"forecasts": len(pairs), "days": len(days)}
    for name in ("chance_error", "range_error"):
        gains = [mean(theirs[name] - mine[name] for mine, theirs in pairs if mine["day"] == day) for day in days]
        if len(pairs) < ENOUGH or len(days) < ENOUGH_DAYS:
            verdict[name] = "too early to tell"
        elif abs(mean(gains)) <= 2 * stdev(gains) / len(gains) ** 0.5:
            verdict[name] = "no clear difference"
        else:
            verdict[name] = "better" if mean(gains) > 0 else "worse"
    return verdict


LESSON = re.compile(r"^## (L\d+)\. .+?(?=^## |\Z)", re.M | re.S)
EVIDENCE = re.compile(r"^- \*\*Evidence:\*\*.*$", re.M)
SCORE = re.compile(r"(?<=<!-- score -->\n).*?(?=<!-- end of score -->)", re.S)


def lesson_ids(text):
    return [m[1] for m in LESSON.finditer(text)]


def update_lessons(text, rs):
    """Fills in the score table and the evidence line of each lesson. The rest is Claude's own text."""
    ids = lesson_ids(text)
    if len(set(ids)) != len(ids):
        raise ForecastError("LESSONS.md uses a lesson number twice")

    def evidence(match):
        name = match[1]
        used = [r for r in rs if r["by"] == "claude" and name in r["lessons"].split()]
        verdict = compare(used + [r for r in rs if r["by"] == "no_lessons"], "no_lessons")
        done = score(used).get("claude")
        line = f"used in {len(used)} forecast{'s' * (len(used) != 1)}."
        if done:
            line += f" Direction right {done['direction_right']}, inside the range {done['inside_range']}."
        line += f" Against the helper without lessons: {in_words(verdict)}."
        section, count = EVIDENCE.subn(lambda _: f"- **Evidence:** {line}", match[0])
        if count != 1:
            raise ForecastError(f"LESSONS.md: lesson {name} needs one line that starts with '- **Evidence:**'")
        return section

    if not SCORE.search(text):
        raise ForecastError("LESSONS.md has lost the marks around its score table")
    return LESSON.sub(evidence, SCORE.sub(lambda _: score_table(rs), text))


def in_words(verdict):
    chance, reach = verdict["chance_error"], verdict["range_error"]
    if chance == reach:
        return chance
    return f"{chance} on the chance of going up, {reach} on the range"


def score_table(rs):
    table = score(rs)
    if not table:
        return "No forecast has been scored yet.\n"
    lines = ["| Who | Forecasts | Direction right | Inside the range | Chance error | Range error |", "|---|---|---|---|---|---|"]
    for by, s in table.items():
        lines.append(f"| {WHO[by]} | {' | '.join(str(v) for v in s.values())} |")
    lines.append("")
    for other in ("no_lessons", "others", "simple"):
        verdict = compare(rs, other)
        if verdict["forecasts"]:
            lines.append(f"- Claude against \"{WHO[other].lower()}\", same {verdict['forecasts']} forecasts: {in_words(verdict)}.")
    return "\n".join(lines) + "\n"
