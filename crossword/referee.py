"""Only this module compares guesses with private answers while the game runs."""

from check_puzzle import check

from .models import LIMITS, Play
from .player import recall, turn, view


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
    """One game, one guess at a time. Only correct guesses fill in letters."""
    memory = recall(articles, persona, client)
    key = {w.id: w for w in words}
    letters = {}
    history = []
    gave_up = False
    while len(history) < len(words) and not gave_up:
        clues = view(words, {a.word for a in history}, letters)
        attempt = turn(memory, clues, persona, client)
        history.append(attempt)
        word = key[attempt.word]
        if attempt.guess == word.answer:
            letters.update(zip(word.cells(), word.answer))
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
