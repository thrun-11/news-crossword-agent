"""Only this module compares guesses with private answers while the game runs."""

from check_puzzle import check

from .models import LIMITS, Play
from .player import board_view, forecast, pick, reading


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
    board = board_view(words)
    guesses = forecast(board, reading(articles, persona), persona, client)
    key = {w.id: w.answer for w in words}
    cells = {c.id: c.cells for c in board}
    letters = {}
    history = []
    for _ in board:
        attempt = pick(board, guesses, {a.word for a in history}, letters)
        history.append(attempt)
        if attempt.guess == key[attempt.word]:
            letters.update(zip(cells[attempt.word], attempt.guess))
        state, _ = replay(words, persona, history, complete=False)
        if state.gave_up:
            break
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
