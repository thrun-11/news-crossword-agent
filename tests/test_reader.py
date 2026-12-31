import json
import unittest
from datetime import date

from crossword.models import Article, Word
from crossword.player import SKIM_WORDS, STORY_WORDS, recall, turn, view
from crossword.referee import play, replay

DAY = date(2026, 12, 10)


def article(i, topic, title, body):
    return Article(
        title=title,
        url=f"https://news.test/{i}",
        published_at=f"{DAY}T09:00:00+05:30",
        topic=topic,
        body=body + " Further details were shared with reporters today." * 5,
    )


NEWS = [
    article(0, "sports", "Kolkata hosts final", "SECRETSPORT marker."),
    article(1, "entertainment", "Film festival opens", "SECRETFILM marker."),
]


def word(id, row, col, direction, answer, clue):
    return Word(
        id=id,
        direction=direction,
        row=row,
        col=col,
        answer=answer,
        clue=clue,
        topic="sports",
        source=NEWS[0].source(),
    )


# ALBUM across, crossed at its first letter by ACTOR down.
WORDS = (
    word("1A", 1, 1, "across", "ALBUM", "Record collection"),
    word("1D", 1, 1, "down", "ACTOR", "Film star"),
)


class Reader:
    """Replies from a script and keeps every prompt it was sent."""

    def __init__(self, turns=(), memory=()):
        self.turns = list(turns)
        self.memory = list(memory)
        self.prompts = []

    def ask(self, label, prompt, fields, *, validate=None, **options):
        self.prompts.append((label, prompt))
        if label.startswith("recall"):
            return self.memory
        w, g = self.turns.pop(0)
        return [{"word": w, "guess": g}]


class RecallTests(unittest.TestCase):
    def test_reads_only_its_own_stories_in_full(self):
        r = Reader()
        recall(NEWS, "sports_fan", r)
        self.assertIn("SECRETSPORT", r.prompts[0][1])
        self.assertNotIn("SECRETFILM", r.prompts[0][1])
        self.assertNotIn("https://", r.prompts[0][1])

    def test_memory_is_short_whatever_the_model_says(self):
        long = "word " * 60
        r = Reader(
            memory=[
                {"kind": "full", "memory": long},
                {"kind": "skim", "memory": long},
            ]
        )
        full, skim = recall(NEWS, "sports_fan", r)
        self.assertEqual(len(full.split()), STORY_WORDS)
        self.assertEqual(len(skim.split()), SKIM_WORDS)


class TurnTests(unittest.TestCase):
    def test_solver_sees_memory_and_letters_but_no_news_or_answers(self):
        r = Reader([("1D", "ACTOR")])
        got = turn(
            ["a film star won"], view(WORDS, {"1A"}, {(1, 1): "A"}), "sports_fan", r
        )
        self.assertEqual((got.word, got.guess), ("1D", "ACTOR"))
        prompt = r.prompts[0][1]
        self.assertIn("a film star won", prompt)
        self.assertIn("A____", prompt)
        for hidden in ("SECRETSPORT", "ACTOR", "ALBUM", "Record collection"):
            self.assertNotIn(hidden, prompt)

    def test_a_guess_that_does_not_fit_gets_one_more_thought(self):
        r = Reader([("1D", "HERO"), ("1D", "actor")])
        got = turn([], view(WORDS, set(), {}), "sports_fan", r)
        self.assertEqual(got.guess, "ACTOR")
        self.assertIn("HERO", r.prompts[1][1])

    def test_a_second_misfit_is_left_blank(self):
        r = Reader([("1D", "HERO"), ("1D", "STAR")])
        self.assertEqual(turn([], view(WORDS, set(), {}), "sports_fan", r).guess, "")

    def test_a_guess_must_respect_crossing_letters(self):
        r = Reader([("1D", "ROBOT"), ("1D", "")])
        got = turn([], view(WORDS, {"1A"}, {(1, 1): "A"}), "sports_fan", r)
        self.assertEqual(got.guess, "")

    def test_an_unknown_clue_falls_back_to_a_blank(self):
        r = Reader([("9A", "ACTOR")] * 2)
        got = turn([], view(WORDS, {"1A"}, {}), "sports_fan", r)
        self.assertEqual((got.word, got.guess), ("1D", ""))


class PlayTests(unittest.TestCase):
    def test_letters_appear_after_a_correct_guess(self):
        r = Reader([("1A", "ALBUM"), ("1D", "ACTOR")])
        game = play(WORDS, NEWS, "sports_fan", r)
        self.assertEqual((game.words_solved, game.gave_up), (2, False))
        turns = [p for label, p in r.prompts if label.startswith("turn")]
        self.assertNotIn("A____", turns[0])
        self.assertIn("A____", turns[1])

    def test_a_wrong_guess_reveals_nothing(self):
        r = Reader([("1A", "MUSIC"), ("1D", "ACTOR")])
        self.assertEqual(play(WORDS, NEWS, "sports_fan", r).words_solved, 1)
        turns = [p for label, p in r.prompts if label.startswith("turn")]
        self.assertIn("_____", turns[1])
        self.assertNotIn("M____", turns[1])

    def test_history_replays_to_the_same_score(self):
        r = Reader([("1A", "MUSIC"), ("1D", "ACTOR")])
        game = play(WORDS, NEWS, "sports_fan", r)
        self.assertEqual(replay(WORDS, "sports_fan", game.attempts)[0], game)

    def test_each_game_starts_with_a_fresh_reader(self):
        r = Reader([("1A", "ALBUM"), ("1D", "")] * 2)
        play(WORDS, NEWS, "sports_fan", r)
        seen = len(r.prompts)
        play(WORDS, NEWS, "sports_fan", r)
        first = [p for p in r.prompts[:seen]]
        self.assertEqual(json.dumps(first), json.dumps(r.prompts[seen:]))


if __name__ == "__main__":
    unittest.main()
