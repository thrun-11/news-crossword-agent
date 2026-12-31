import unittest
from datetime import date

from crossword.models import Article, Word
from crossword.player import SKIM_WORDS, STORY_WORDS, recall, scan, view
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
    """Replies from a script and keeps every prompt it was sent.

    Each scan is a list of (clue, guess, how sure).
    """

    def __init__(self, *scans, memory=()):
        self.scans = list(scans)
        self.memory = list(memory)
        self.prompts = []

    def ask(self, label, prompt, fields, *, validate=None, **options):
        self.prompts.append((label, prompt))
        if label.startswith("recall"):
            return self.memory
        return [dict(zip(("word", "guess", "sure"), row)) for row in self.scans.pop(0)]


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


class ScanTests(unittest.TestCase):
    def test_solver_sees_memory_and_letters_but_no_news_or_answers(self):
        r = Reader([("1D", "ACTOR", "certain")])
        clues = view(WORDS, {"1A"}, {(1, 1): "A"})
        self.assertEqual(scan(["a film star won"], clues, "sports_fan", r)[0][0], "1D")
        prompt = r.prompts[0][1]
        self.assertIn("a film star won", prompt)
        self.assertIn("A____", prompt)
        for hidden in ("SECRETSPORT", "ACTOR", "ALBUM", "Record collection"):
            self.assertNotIn(hidden, prompt)

    def ideas(self, *rows, letters=None):
        return scan([], view(WORDS, set(), letters or {}), "sports_fan", Reader(rows))

    def test_surest_ideas_come_first(self):
        got = self.ideas(("1A", "album", "unsure"), ("1D", "Actor", "certain"))
        self.assertEqual(got, [("1D", "ACTOR"), ("1A", "ALBUM")])

    def test_ideas_that_do_not_fit_the_squares_are_dropped(self):
        self.assertEqual(
            self.ideas(("1D", "HERO", "certain"), ("1A", "", "unsure")), []
        )
        crossed = self.ideas(("1D", "ROBOT", "certain"), letters={(1, 1): "A"})
        self.assertEqual(crossed, [])

    def test_unknown_clues_and_odd_confidence_are_survivable(self):
        got = self.ideas(("9A", "ACTOR", "certain"), ("1D", "ACTOR", "}, {"))
        self.assertEqual(got, [("1D", "ACTOR")])


class PlayTests(unittest.TestCase):
    def scans(self, r):
        return [p for label, p in r.prompts if label.startswith("scan")]

    def test_letters_appear_after_a_correct_guess(self):
        r = Reader([("1A", "ALBUM", "certain")], [("1D", "ACTOR", "likely")])
        game = play(WORDS, NEWS, "sports_fan", r)
        self.assertEqual((game.words_solved, game.gave_up), (2, False))
        self.assertNotIn("A____", self.scans(r)[0])
        self.assertIn("A____", self.scans(r)[1])

    def test_a_wrong_guess_reveals_nothing_so_the_next_idea_is_used(self):
        r = Reader([("1A", "MUSIC", "certain"), ("1D", "ACTOR", "likely")])
        game = play(WORDS, NEWS, "sports_fan", r)
        self.assertEqual([a.guess for a in game.attempts], ["MUSIC", "ACTOR"])
        self.assertEqual(len(self.scans(r)), 1)

    def test_clues_with_no_idea_are_left_blank_at_the_end(self):
        r = Reader([("1D", "ACTOR", "likely")], [("1A", "", "unsure")])
        game = play(WORDS, NEWS, "sports_fan", r)
        self.assertEqual([a.guess for a in game.attempts], ["ACTOR", ""])

    def test_history_replays_to_the_same_score(self):
        r = Reader([("1A", "MUSIC", "certain"), ("1D", "ACTOR", "likely")])
        game = play(WORDS, NEWS, "sports_fan", r)
        self.assertEqual(replay(WORDS, "sports_fan", game.attempts)[0], game)

    def test_each_game_starts_with_a_fresh_reader(self):
        script = [("1A", "ALBUM", "certain")], [("1D", "", "unsure")]
        r = Reader(*script, *script)
        play(WORDS, NEWS, "sports_fan", r)
        seen = len(r.prompts)
        play(WORDS, NEWS, "sports_fan", r)
        self.assertEqual(r.prompts[:seen], r.prompts[seen:])


if __name__ == "__main__":
    unittest.main()
