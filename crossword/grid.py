"""Bounded crossword search. A cell stores its letter and occupied directions."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from random import Random

from .models import Candidate, Word

SIZE = 9
STEPS = ((0, 1), (1, 0))
Point = tuple[int, int]
Board = dict[Point, tuple[str, int]]


@dataclass(frozen=True)
class Placement:
    row: int
    col: int
    d: int
    candidate: Candidate

    def coordinates(self):
        dr, dc = STEPS[self.d]
        return [
            (self.row + n * dr, self.col + n * dc)
            for n in range(len(self.candidate.answer))
        ]


@dataclass(frozen=True)
class Solution:
    grid: tuple[str, ...]
    words: tuple[Word, ...]
    candidates: tuple[Candidate, ...]
    mix: tuple[int, ...]


def legal(board, placement):
    dr, dc = STEPS[placement.d]
    r, c = placement.row, placement.col
    ans = placement.candidate.answer
    if (
        r < 0
        or c < 0
        or r + dr * (len(ans) - 1) >= SIZE
        or c + dc * (len(ans) - 1) >= SIZE
        or (r - dr, c - dc) in board
        or (r + dr * len(ans), c + dc * len(ans)) in board
    ):
        return -1
    crosses = 0
    for (y, x), letter in zip(placement.coordinates(), ans):
        if (y, x) in board:
            char, mask = board[y, x]
            if char != letter or mask & (1 << placement.d):
                return -1
            crosses += 1
        elif (y + dc, x + dr) in board or (y - dc, x - dr) in board:
            return -1
    return crosses


def place(board, p):
    new = board.copy()
    for pos, letter in zip(p.coordinates(), p.candidate.answer):
        new[pos] = (letter, new.get(pos, ("", 0))[1] | (1 << p.d))
    return new


def number(board, placements):
    """Independently scan all runs, including any accidental two-letter words."""
    layout = {(p.row, p.col, p.d): p.candidate for p in placements}
    grid = tuple(
        "".join(board.get((r, c), ("#", 0))[0] for c in range(SIZE))
        for r in range(SIZE)
    )
    words = []
    chosen = []
    n = 0
    for r, c in sorted(board):
        starts = []
        for d, (dr, dc) in enumerate(STEPS):
            if (r - dr, c - dc) in board or (r + dr, c + dc) not in board:
                continue
            y, x = r, c
            letters = ""
            while (y, x) in board:
                letters += board[y, x][0]
                y, x = y + dr, x + dc
            cand = layout.get((r, c, d))
            if not cand or cand.answer != letters:
                raise ValueError("Unintended grid entry")
            starts.append((d, cand))
        if starts:
            n += 1
        for d, cand in starts:
            chosen.append(cand)
            words.append(
                Word(
                    id=f"{n}{'AD'[d]}",
                    direction=("across", "down")[d],
                    row=r + 1,
                    col=c + 1,
                    answer=cand.answer,
                    clue=cand.clue,
                    topic=cand.topic,
                    source=cand.source,
                )
            )
    if len(words) != 8:
        raise ValueError("Need eight complete runs")
    return Solution(
        grid,
        tuple(words),
        tuple(chosen),
        tuple(sum(x.bucket == i for x in chosen) for i in range(4)),
    )


def build(candidates, mix, seed=42, max_nodes=18000):
    if len(mix) != 4 or sum(mix) != 8 or min(mix) < 0:
        raise ValueError("Invalid clue counts")
    pool = list(candidates)
    Random(seed).shuffle(pool)
    if min(len({x.answer for x in pool}), len({x.source.url for x in pool})) < 8:
        raise ValueError("Need eight distinct answers and sources")
    index = defaultdict(list)
    for cand in pool:
        for i, letter in enumerate(cand.answer):
            index[letter].append((cand, i))
    roots = []
    for cand in sorted(pool, key=lambda x: abs(len(x.answer) - 6)):
        for row in (4, 2, 6, 0, 8, 3, 5, 1, 7):
            for col in sorted(
                range(10 - len(cand.answer)),
                key=lambda j: abs(2 * j + len(cand.answer) - 9),
            ):
                roots.append(Placement(row, col, 0, cand))
    Random(seed).shuffle(roots)
    roots.sort(key=lambda p: (abs(len(p.candidate.answer) - 6), abs(p.row - 4)))
    best = None
    best_key = None
    available = Counter(c.bucket for c in pool)

    def visit(board, placed, answers, urls, counts):
        nonlocal nodes, found, best_key, best
        nodes += 1
        if len(placed) == 8:
            distance = sum(abs(x - y) for x, y in zip(counts, mix))
            crossings = sum(mask == 3 for _, mask in board.values())
            variety = len({p.candidate.topic for p in placed})
            key = (distance, -variety, -crossings, -len(board))
            if best_key is None or key < best_key:
                best = number(board, placed)
                best_key = key
            found += 1
            return
        options = []
        tried = set()
        for (y, x), (letter, mask) in board.items():
            if mask == 3:
                continue
            d = 1 if mask == 1 else 0
            dr, dc = STEPS[d]
            for cand, k in index[letter]:
                if cand.answer in answers or cand.source.url in urls:
                    continue
                need = mix[cand.bucket] - counts[cand.bucket]
                if exact and need <= 0:
                    continue
                r, c = y - k * dr, x - k * dc
                token = (r, c, d, cand.answer, cand.source.url)
                if token in tried:
                    continue
                tried.add(token)
                p = Placement(r, c, d, cand)
                crosses = legal(board, p)
                if crosses > 0:
                    options.append(
                        (
                            (
                                need <= 0,
                                -crosses,
                                -need / available[cand.bucket],
                                abs(len(cand.answer) - 5),
                            ),
                            p,
                        )
                    )
        options.sort(key=lambda pair: pair[0])
        for _, p in options:
            if nodes >= until or found >= 12:
                return
            a = p.candidate
            nxt = counts.copy()
            nxt[a.bucket] += 1
            visit(
                place(board, p),
                placed + [p],
                answers | {a.answer},
                urls | {a.source.url},
                nxt,
            )

    for exact in (True, False):
        if exact and any(available[i] < count for i, count in enumerate(mix)):
            continue
        nodes = found = 0
        for root in roots:
            a = root.candidate
            if exact and not mix[a.bucket]:
                continue
            counts = [0] * 4
            counts[a.bucket] = 1
            until = min(nodes + 120, max_nodes)
            visit(place({}, root), [root], {a.answer}, {a.source.url}, counts)
            if nodes >= max_nodes or found >= 12:
                break
        if best:
            return best
    raise ValueError(
        "No connected eight-word layout in the search budget. Check same-day coverage."
    )
