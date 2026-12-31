"""The only learned state is a target count for each clue category."""

from itertools import permutations
from statistics import mean

# An even split. The creator has to discover which categories readers need.
START = (2, 2, 2, 2)
NAMES = ("headline", "sports", "entertainment", "current_affairs")


def gap(s):
    return max(5 - s, 0, s - 6)


def alternatives(q):
    yield q
    for old, new in permutations(range(4), 2):
        if q[old]:
            changed = list(q)
            changed[old] -= 1
            changed[new] += 1
            yield tuple(changed)


def decide(requested, actual, scores):
    q = tuple(requested)
    if tuple(actual) != q:
        return q, "Kept the target because the grid needed a different mix."

    def rank(v):
        gaps = []
        for i, score in enumerate(scores, 1):
            difference = v[0] + v[i] - q[0] - q[i]
            gaps.append(gap(min(8, max(0, score + difference))))
        return max(gaps), sum(gaps), v != q, max(v[1:]) - min(v[1:]), v

    choice = min(alternatives(q), key=rank)
    if choice == q:
        return q, (
            "All three readers reached the target."
            if all(not gap(s) for s in scores)
            else "No one-clue change reduced the forecast gaps."
        )
    old = next(i for i in range(4) if choice[i] < q[i])
    new = next(i for i in range(4) if choice[i] > q[i])
    measure = 0 if rank(choice)[0] < rank(q)[0] else 1
    metric = ("worst reader gap", "total gap")[measure]
    return choice, (
        f"Moved one {NAMES[old].replace('_', ' ')} clue to {NAMES[new].replace('_', ' ')} "
        f"to reduce the forecast {metric} from {rank(q)[measure]} to {rank(choice)[measure]}."
    )


def metrics(scores):
    return {
        "hits": sum(5 <= s <= 6 for s in scores),
        "games": len(scores),
        "mean_gap": round(mean(map(gap, scores)), 3),
        "worst_gap": max(map(gap, scores)),
    }
