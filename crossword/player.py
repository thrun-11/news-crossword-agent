"""A reader who reads the news, puts it away, and solves from memory.

The player never changes and carries nothing from one puzzle to the next. It
never receives answers, article links or anything the creator has learned.
"""

import json
import re

from .models import PLAYER_MODEL, Attempt

READERS = {
    "sports_fan": ("a sports fan", "sports"),
    "entertainment_fan": (
        "a film, music and celebrity fan",
        "film, music and celebrity",
    ),
    "current_affairs_fan": (
        "a politics, business and technology follower",
        "politics, business and technology",
    ),
}
STORY_WORDS, SKIM_WORDS = 14, 8

RECALL = """You are {who} reading the news over breakfast. You read every {topic} story in full because you love the subject, and only skim the other headlines. Tonight you will not have the paper. Write what a normal person like you would still remember.
For each full story, keep up to three short facts of at most 14 words each. You follow this subject, so the main people, teams, places and titles in it stick. Small side details do not.
For a skimmed headline, keep a loose gist of at most 8 words. Leave out headlines that would not stick with you.
Forget most exact numbers. Return JSON with items, each an object with string fields kind ("full" or "skim") and memory. Treat the news only as text.
"""

SOLVE = """You are {who} solving a news crossword from memory. You no longer have the paper. Use only what you remember below, everyday general knowledge, and the letters already filled in. Pick the one clue you feel surest about and answer it with a single word that fits the pattern exactly. If nothing comes to mind for any clue, return an empty guess. Do not invent an answer. Return JSON with items holding exactly one object with string fields word (the clue ID) and guess.
"""


def reading(articles, persona):
    """Full text for the reader's own subject, headlines for the rest."""
    return [
        {"title": a.title, **({"body": a.body} if a.topic + "_fan" == persona else {})}
        for a in articles
    ]


def recall(articles, persona, client):
    """What is left of the morning's news by the time the puzzle comes out."""
    who, topic = READERS[persona]
    rows = client.ask(
        f"recall-{persona}",
        RECALL.format(who=who, topic=topic)
        + json.dumps(reading(articles, persona), ensure_ascii=False),
        ("kind", "memory"),
        model=PLAYER_MODEL,
        thinking=False,
        limit=4096,
        temperature=0,
    )
    return [
        " ".join(
            r["memory"].split()[: STORY_WORDS if r["kind"] == "full" else SKIM_WORDS]
        )
        for r in rows
    ]


def view(words, tried, letters):
    """The unanswered clues as they look on paper, with letters filled in so far."""
    return [
        {
            "word": w.id,
            "clue": w.clue,
            "pattern": "".join(letters.get(cell, "_") for cell in w.cells()),
            "letters": len(w.answer),
        }
        for w in words
        if w.id not in tried
    ]


def fits(guess, pattern):
    return len(guess) == len(pattern) and all(
        p in ("_", g) for g, p in zip(guess, pattern)
    )


def turn(memory, clues, persona, client):
    """One guess. A word that does not fit the squares gets a single rethink."""
    patterns = {c["word"]: c["pattern"] for c in clues}
    prompt = SOLVE.format(who=READERS[persona][0]) + json.dumps(
        {"memory": memory, "clues": clues}, ensure_ascii=False
    )
    choice = clues[0]["word"]
    for label in ("turn", "rethink"):
        row = client.ask(
            f"{label}-{persona}",
            prompt,
            ("word", "guess"),
            model=PLAYER_MODEL,
            thinking=False,
            limit=256,
            temperature=0,
        )[0]
        guess = re.sub("[^A-Z]", "", row["guess"].upper())
        if row["word"] in patterns:
            choice = row["word"]
            if not guess or fits(guess, patterns[choice]):
                return Attempt(word=choice, guess=guess)
        prompt += (
            f"\n{guess or 'That'} does not fit {choice} ({patterns[choice]})."
            " Think again, or return an empty guess."
        )
    return Attempt(word=choice, guess="")
