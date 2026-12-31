"""Finds many different ways to fit eight connected words into a 9x9 grid."""

from collections import defaultdict
from dataclasses import dataclass
from random import Random

from .models import TOPICS, Candidate, Word

SIZE = 9
WORDS = 8
ENOUGH = 6  # Legal spots to weigh up before placing a word.
STEPS = ((0, 1), (1, 0))


@dataclass(frozen=True)
class Placement:
    row: int
    col: int
    d: int
    candidate: Candidate

    def cells(self):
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
    crossings: tuple[int, ...]


def crosses(board, p):
    """Letters shared with the board, or -1 if the word cannot legally go here."""
    dr, dc = STEPS[p.d]
    y, x = p.row, p.col
    size = len(p.candidate.answer)
    if min(y, x) < 0 or y + dr * (size - 1) >= SIZE or x + dc * (size - 1) >= SIZE:
        return -1
    if (y - dr, x - dc) in board or (y + dr * size, x + dc * size) in board:
        return -1
    shared = 0
    for letter in p.candidate.answer:
        if (y, x) in board:
            found, directions = board[y, x]
            if found != letter or directions & (1 << p.d):
                return -1
            shared += 1
        elif (y + dc, x + dr) in board or (y - dc, x - dr) in board:
            return -1
        y, x = y + dr, x + dc
    return shared


def place(board, p):
    new = board.copy()
    for cell, letter in zip(p.cells(), p.candidate.answer):
        new[cell] = (letter, new.get(cell, ("", 0))[1] | (1 << p.d))
    return new


def number(placed):
    """Number the clues by scanning the finished grid, so stray words can't hide."""
    board = {}
    for p in placed:
        board = place(board, p)
    starts = {(p.row, p.col, p.d): p.candidate for p in placed}
    words, chosen, shared = [], [], []
    n = 0
    for r, c in sorted(board):
        first = True
        for d, (dr, dc) in enumerate(STEPS):
            if (r - dr, c - dc) in board or (r + dr, c + dc) not in board:
                continue
            letters, crossed = "", 0
            y, x = r, c
            while (y, x) in board:
                letters += board[y, x][0]
                crossed += board[y, x][1] == 3
                y, x = y + dr, x + dc
            cand = starts.get((r, c, d))
            if not cand or cand.answer != letters:
                raise ValueError("Unintended word in the grid")
            n += first
            first = False
            words.append(
                Word(
                    id=f"{n}{'AD'[d]}",
                    direction=("across", "down")[d],
                    row=r + 1,
                    col=c + 1,
                    answer=letters,
                    clue=next(iter(cand.clues.values())),
                    topic=cand.topic,
                    source=cand.source,
                )
            )
            chosen.append(cand)
            shared.append(crossed)
    if len(words) != WORDS:
        raise ValueError("Need eight complete words")
    grid = tuple(
        "".join(board.get((r, c), "#")[0] for c in range(SIZE)) for r in range(SIZE)
    )
    return Solution(grid, tuple(words), tuple(chosen), tuple(shared))


def layouts(pool, seed, want=200, topics=3):
    """Yield distinct layouts, each using eight stories and enough subjects."""
    rnd = Random(seed)
    by_letter = defaultdict(list)
    for cand in pool:
        for i, letter in enumerate(cand.answer):
            by_letter[letter].append((cand, i))
    seen = set()

    def extend(board, placed, budget):
        """Randomised depth-first search with a small budget per starting word."""
        if len(placed) == WORDS:
            covered = {p.candidate.topic for p in placed} & set(TOPICS)
            return placed if len(covered) >= topics else None
        answers = {p.candidate.answer for p in placed}
        urls = {p.candidate.source.url for p in placed}
        spots = []
        for (y, x), (letter, directions) in board.items():
            if directions == 3:
                continue
            d = 1 if directions == 1 else 0
            dr, dc = STEPS[d]
            for cand, k in by_letter[letter]:
                if cand.answer in answers or cand.source.url in urls:
                    continue
                spots.append((y - k * dr, x - k * dc, d, cand))
        rnd.shuffle(spots)
        options = []
        for spot in spots:
            p = Placement(*spot)
            if (shared := crosses(board, p)) > 0:
                options.append((shared, p))
                if len(options) == ENOUGH:
                    break
        for _, p in sorted(options, key=lambda o: -o[0]):
            if budget[0] <= 0:
                return None
            budget[0] -= 1
            if done := extend(place(board, p), placed + [p], budget):
                return done
        return None

    if not pool:
        return
    for _ in range(want * 6):
        if len(seen) >= want:
            return
        cand = rnd.choice(pool)
        size = len(cand.answer)
        first = Placement(rnd.randint(1, 7), rnd.randint(0, SIZE - size), 0, cand)
        if done := extend(place({}, first), [first], [40]):
            key = frozenset((p.row, p.col, p.d, p.candidate.answer) for p in done)
            if key not in seen:
                seen.add(key)
                yield done
