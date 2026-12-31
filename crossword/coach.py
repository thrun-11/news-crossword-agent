"""After each round the creator studies the games and rewrites its own notes."""

import json
import re

from .creator import tokens
from .models import CREATOR_MODEL

MAX_NOTES = 6
NOTE_WORDS = 30
SET_ADVICE = re.compile(
    r"\b(balanc\w*|interleav\w*|consecutive\w*|each set|the set)\b", re.I
)

REFLECT = """You write a daily news crossword for three readers: a sports fan who quits after 3 misses in a row, an entertainment fan who quits after 4, and a current affairs fan who quits after 6. They read the news in the morning and solve from memory. You want each of them to solve 5 or 6 of the 8 words. Fewer means too hard, more means too easy.
Study what happened to each clue below. Wrong guesses and blanks show where a wording misled people or gave too little to go on. Then update your notes to yourself about HOW TO WORD A SINGLE CLUE.
Choosing and mixing the eight clues is someone else's job, so write nothing about balance, order, variety or how many clues of a kind to use.
Copy a note word for word if it still holds. Change one only when today's evidence contradicts it. Add a note only for a mistake you can see below. Use at most 6 notes of at most 25 words. Each must be a concrete instruction that applies to any day's news. Do not mention any of these answers.
Return JSON with items, each an object with one string field note.
"""


def study(puzzle, plays):
    """One row per clue: what each reader did with it."""
    rows = []
    for w, c in zip(puzzle.words, puzzle.clues):
        row = {"answer": w.answer, "wording": c.level, "clue": w.clue}
        for game in plays:
            guess = next((a.guess for a in game.attempts if a.word == w.id), None)
            row[game.persona] = (
                "never reached"
                if guess is None
                else "solved"
                if guess == w.answer
                else f"guessed {guess}"
                if guess
                else "left blank"
            )
        rows.append(row)
    return rows


def reflect(notes, puzzle, plays, client):
    answers = {w.answer for w in puzzle.words}

    def general(rows):
        texts = [r["note"] for r in rows]
        if len(texts) > MAX_NOTES or any(len(t.split()) > NOTE_WORDS for t in texts):
            raise ValueError("Notes are too long")
        if any(SET_ADVICE.search(t) for t in texts):
            raise ValueError("A note is about the whole puzzle, not one clue")
        if any(answers & tokens(t) for t in texts):
            raise ValueError("A note mentions one of today's answers")

    rows = client.ask(
        "reflect",
        REFLECT
        + json.dumps(
            {
                "notes so far": notes,
                "scores": {p.persona: p.words_solved for p in plays},
                "clues": study(puzzle, plays),
            },
            ensure_ascii=False,
        ),
        ("note",),
        model=CREATOR_MODEL,
        thinking=True,
        limit=8000,
        validate=general,
    )
    return [" ".join(r["note"].split()) for r in rows]
