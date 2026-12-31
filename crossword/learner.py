"""What the creator believes about its readers, learned only from their games.

A small Bayesian logistic regression. It starts knowing nothing, so every clue
looks like a coin flip. Each attempt a reader makes moves the weights a little.
"""

import math
from typing import NamedTuple

from .models import TOPICS

FEATURES = (
    "any clue",
    "story from the reader's own subject",
    "answer appears in a headline",
    "well-known answer",
    "test solver got it without the news",
    "test solver got it from the headlines",
)
PRIOR = 1.0  # Expected size of a weight. Small enough to need real evidence.
FADE = 0.7  # Each round, older games count 30% less, because the writing changes.


class Clue(NamedTuple):
    """Everything the creator knows about a clue before a reader sees it."""

    topic: str
    headline: bool
    fame: int
    cold: float  # Share of blind trials solved with no news at all.
    skimmed: float  # Share solved knowing only the headlines.
    level: str


def describe(who, c):
    return (
        1.0,
        float(c.topic in TOPICS and who == c.topic + "_fan"),
        float(c.headline),
        (c.fame - 3) / 2,
        float(c.cold),
        float(c.skimmed),
    )


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def sigmoid(z):
    return 1 / (1 + math.exp(-max(-30.0, min(30.0, z))))


def inverse(m):
    """Gauss-Jordan. The matrix is small, symmetric and positive definite."""
    n = len(m)
    rows = [list(r) + [float(i == j) for j in range(n)] for i, r in enumerate(m)]
    for i in range(n):
        pivot = rows[i][i]
        rows[i] = [x / pivot for x in rows[i]]
        for j in range(n):
            if j != i and rows[j][i]:
                k = rows[j][i]
                rows[j] = [a - k * b for a, b in zip(rows[j], rows[i])]
    return [r[n:] for r in rows]


class ReaderModel:
    def __init__(self, observations):
        """Each observation is (reader, clue, solved, rounds ago).

        Clues a reader never reached are left out. They say nothing about difficulty.
        """
        n = len(FEATURES)
        data = [
            (describe(who, c), float(ok), FADE ** (age[0] if age else 0))
            for who, c, ok, *age in observations
        ]
        self.count = len(data)
        w = [0.0] * n
        for _ in range(30):
            slope = [-x / PRIOR**2 for x in w]
            curve = [[(i == j) / PRIOR**2 for j in range(n)] for i in range(n)]
            for x, y, share in data:
                p = sigmoid(dot(w, x))
                for i in range(n):
                    if x[i]:
                        slope[i] += share * (y - p) * x[i]
                        for j in range(n):
                            curve[i][j] += share * p * (1 - p) * x[i] * x[j]
            spread = inverse(curve)
            step = [dot(row, slope) for row in spread]
            w = [a + b for a, b in zip(w, step)]
            if max(map(abs, step)) < 1e-7:
                break
        self.weights = w
        self.spread = spread

    def chance(self, who, c):
        """Chance that this reader solves this clue, pulled to 50% when unsure."""
        x = describe(who, c)
        doubt = dot(x, [dot(row, x) for row in self.spread])
        return sigmoid(dot(self.weights, x) / math.sqrt(1 + math.pi * doubt / 8))

    def beliefs(self, least=0.15):
        """The habits it has learned, strongest first."""
        found = [
            {
                "what": name,
                "effect": round(w, 2),
                "doubt": round(math.sqrt(self.spread[i][i]), 2),
            }
            for i, (name, w) in enumerate(zip(FEATURES, self.weights))
            if i and abs(w) >= least
        ]
        return sorted(found, key=lambda b: -abs(b["effect"]))


def changes(before, after, least=0.15):
    """What one round of play taught the creator, biggest shift first."""
    moved = [
        {"what": name, "before": round(a, 2), "after": round(b, 2)}
        for name, a, b in zip(FEATURES[1:], before.weights[1:], after.weights[1:])
        if abs(b - a) >= least
    ]
    return sorted(moved, key=lambda m: -abs(m["after"] - m["before"]))


def score_chances(chances, limit):
    """Chance of each score from 0 to 8, allowing for giving up after a losing run.

    Readers answer their surest clue first, so play them in that order.
    """
    playing = {(0, 0): 1.0}
    final = [0.0] * (len(chances) + 1)
    for p in sorted(chances, reverse=True):
        after = {}
        for (solved, run), weight in playing.items():
            key = (solved + 1, 0)
            after[key] = after.get(key, 0) + weight * p
            if run + 1 >= limit:
                final[solved] += weight * (1 - p)
            else:
                key = (solved, run + 1)
                after[key] = after.get(key, 0) + weight * (1 - p)
        playing = after
    for (solved, _), weight in playing.items():
        final[solved] += weight
    return final


def on_target(chances, limit):
    return sum(score_chances(chances, limit)[5:7])
