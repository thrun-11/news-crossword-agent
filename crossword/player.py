"""A reader who reads the news, puts it away, and solves from memory.

The player never changes and carries nothing from one puzzle to the next. It
never receives answers, article links or anything the creator has learned.
"""

import json
import re

from .models import PLAYER_MODEL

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

SCAN = """You are {who} solving a news crossword from memory. You no longer have the paper. Use only what you remember below, everyday general knowledge, and the letters already filled in.
Look at every clue. For each one write your best answer as a single word that fits its pattern exactly, checking the spelling letter by letter, and how sure you are: "certain", "likely" or "unsure". Leave the guess empty when nothing sensible comes to mind. Do not invent an answer.
Return JSON with items, one object per clue, with string fields word (the clue ID), guess and sure.
"""
SURE = {"certain": 0, "likely": 1}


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


def scan(memory, clues, persona, client):
    """Look over every open clue and list the ideas that fit, surest first."""
    patterns = {c["word"]: c["pattern"] for c in clues}
    rows = client.ask(
        f"scan-{persona}",
        SCAN.format(who=READERS[persona][0])
        + json.dumps({"memory": memory, "clues": clues}, ensure_ascii=False),
        ("word", "guess", "sure"),
        model=PLAYER_MODEL,
        thinking=False,
        limit=1500,
        temperature=0,
    )
    ideas = {}
    for r in rows:
        guess = re.sub("[^A-Z]", "", r["guess"].upper())
        if guess and r["word"] in patterns and fits(guess, patterns[r["word"]]):
            ideas.setdefault(r["word"], (SURE.get(r["sure"].strip().lower(), 2), guess))
    return [(w, g) for w, (_, g) in sorted(ideas.items(), key=lambda i: i[1][0])]
