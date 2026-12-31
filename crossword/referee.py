"""Only this module compares guesses with private answers while the game runs."""

from check_puzzle import check

from .models import LIMITS, Attempt, Play
from .player import recall, scan, view


def replay(words, persona, attempts, *, complete=True):
    key = {w.id: w.answer for w in words}
    tried = set()
    solved = miss = 0
    for a in attempts:
        if a.word in tried or a.word not in key or miss >= LIMITS[persona]:
            raise ValueError("Repeated, unknown or out-of-turn attempt")
        tried.add(a.word)
        if a.guess == key[a.word]:
            solved += 1
            miss = 0
        else:
            miss += 1
    stopped = miss >= LIMITS[persona]
    if complete and len(tried) != len(key) and not stopped:
        raise ValueError("Unfinished game")
    return Play(
        persona=persona, attempts=tuple(attempts), gave_up=stopped, words_solved=solved
    ), miss


def play(words, articles, persona, client):
    """One game. The reader fills in the word they are surest of, then looks again.

    Looking again only helps once a right answer adds letters, so after a wrong
    one the reader moves on to their next idea.
    """
    memory = recall(articles, persona, client)
    key = {w.id: w for w in words}
    letters = {}
    history = []
    seen = {}
    ideas = []
    gave_up = False
    while len(history) < len(words) and not gave_up:
        clues = view(words, {a.word for a in history}, letters)
        patterns = {c["word"]: c["pattern"] for c in clues}
        if patterns != {w: seen.get(w) for w in patterns}:
            ideas = scan(memory, clues, persona, client)
            seen = patterns
        word, guess = ideas.pop(0) if ideas else (clues[0]["word"], "")
        history.append(Attempt(word=word, guess=guess))
        if guess == key[word].answer:
            letters.update(zip(key[word].cells(), guess))
        gave_up = replay(words, persona, history, complete=False)[0].gave_up
    return replay(words, persona, history)[0]


def verify(puzzle, expected_id=None):
    if expected_id is not None and puzzle.puzzle_id != expected_id:
        raise ValueError("Wrong puzzle ID")
    errors = check(puzzle.model_dump(mode="json"))
    if errors:
        raise ValueError("Checker rejected puzzle: " + " | ".join(errors))
    for game in puzzle.plays:
        actual, _ = replay(puzzle.words, game.persona, game.attempts)
        if actual != game:
            raise ValueError("Incorrect recorded score")
