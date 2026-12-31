import json
import unittest
from threading import Lock
from datetime import date

from check_puzzle import check
from crossword.coach import MAX_NOTES, reflect, study
from crossword.creator import (
    compose,
    draft,
    finish,
    gather,
    ground,
    review,
    trial,
)
from crossword.grid import layouts, number
from crossword.learner import Clue, ReaderModel
from crossword.models import LIMITS, TOPICS, Article, Attempt, Candidate, Play

DAY = date(2026, 12, 10)
ANSWERS = """ROCKETS LORING COMET MAVREN TOWER BRENOR EAGLE VESPAR BUDGET MEDAL SINGER
TRAILER TENANT STREAM AIRPORT TRACK COACH WICKET FERRY MERGER STADIUM TENNIS KOLKATA
COAST MUSEUM SPORT CINEMA ALBUM SQUASH RIVERS""".split()


def article(i, title="Story makes news", body="", topic=None):
    return Article(
        title=title,
        url=f"https://news.test/{i}",
        published_at=f"{DAY}T09:00:00+05:30",
        topic=topic or TOPICS[i % 3],
        body=body + " Reporters were given further details later that day." * 5,
    )


def candidate(i, answer, fame=3, headline=False, fun=3):
    return Candidate(
        answer=answer,
        clues={
            v: f"A {v} hint for invented story number {i}"
            for v in ("easy", "medium", "hard")
        },
        fame=fame,
        headline=headline,
        topic=TOPICS[i % 3],
        source=article(i).source(),
        evidence="Invented evidence",
        fun=fun,
        trials={"easy": (True, True), "medium": (False, True), "hard": (False, False)},
    )


POOL = [
    candidate(i, a, fame=1 + i % 5, headline=i % 2 == 0) for i, a in enumerate(ANSWERS)
]


class Client:
    def __init__(self, rows):
        self.rows = rows
        self.prompts = []

    def ask(self, label, prompt, fields, *, validate=None, **options):
        self.prompts.append(prompt)
        rows = self.rows(prompt) if callable(self.rows) else self.rows
        if validate:
            validate(rows)
        return rows


class LayoutTests(unittest.TestCase):
    def test_every_layout_is_a_legal_and_different_crossword(self):
        found = list(layouts(POOL, seed=3, want=12))
        self.assertEqual(len(found), 12)
        seen = set()
        for placed in found:
            s = number(placed)
            seen.add(s.grid)
            self.assertEqual(len({w.answer for w in s.words}), 8)
            self.assertEqual(len({w.source.url for w in s.words}), 8)
            self.assertEqual({w.topic for w in s.words}, set(TOPICS))
            puzzle = {
                "puzzle_id": "x",
                "news_date": str(DAY),
                "grid": list(s.grid),
                "words": [w.model_dump(mode="json") for w in s.words],
                "plays": [
                    {"persona": p, "attempts": [], "gave_up": False, "words_solved": 0}
                    for p in LIMITS
                ],
            }
            self.assertEqual(check(puzzle), [])
        self.assertEqual(len(seen), 12)

    def test_the_same_seed_gives_the_same_layouts(self):
        grids = [[number(p).grid for p in layouts(POOL, seed=5, want=4)] for _ in "ab"]
        self.assertEqual(*grids)


class DraftTests(unittest.TestCase):
    ROW = {
        "source": "0",
        "answer": "Mavren",
        "fame": "4",
        "easy": "Runner who won the city race",
        "medium": "Winner of the race in this invented city",
        "hard": "First over the line, last to leave",
    }

    def ground(self, story, **change):
        return ground({**self.ROW, **change}, story, {"STORY", "MAKES", "NEWS"})

    def test_keeps_a_grounded_answer_with_its_three_wordings(self):
        c = self.ground(article(0, body="Mavren won."))
        self.assertEqual((c.answer, c.fame, c.headline), ("MAVREN", 4, False))
        self.assertEqual(set(c.clues), {"easy", "medium", "hard"})
        self.assertTrue(self.ground(article(0, "Mavren wins race")).headline)

    def test_drops_only_the_wording_that_breaks_a_rule(self):
        story = article(0, body="Mavren won.")
        for bad in ("Mavren wins", "Short", "Runner who was killed in the race today"):
            self.assertEqual(
                set(self.ground(story, easy=bad).clues), {"medium", "hard"}
            )

    def test_rejects_answers_the_news_does_not_contain(self):
        self.assertIsNone(self.ground(article(0, body="Someone else won.")))
        self.assertIsNone(self.ground(article(0, body="Mavren won."), fame="9"))
        self.assertIsNone(self.ground(article(0, body="Mavren was found dead.")))
        other = article(0, "Report lands", body="It made news.")
        self.assertIsNone(self.ground(other, answer="NEWS"))

    def test_every_wording_must_tie_back_to_the_news(self):
        """An easy clue still has to be about today, not a trivia question."""
        client = Client([self.ROW])
        draft([article(0, body="Mavren won.")], [], client)
        self.assertIn(
            "Every clue must be tied to the event in the story", client.prompts[0]
        )
        reviewer = Client([{"id": "0", **ReviewTests.OK, "drop": "easy"}])
        self.assertNotIn("easy", review(POOL[:1], reviewer)[0].clues)
        self.assertIn("could have run on any other day", reviewer.prompts[0])

    def test_lessons_reach_the_writer(self):
        client = Client([self.ROW])
        draft(
            [article(0, body="Mavren won.")], ["Name the city, not the venue."], client
        )
        self.assertIn("Name the city, not the venue.", client.prompts[0])
        client = Client([self.ROW])
        draft([article(0, body="Mavren won.")], [], client)
        self.assertNotIn("notes from earlier puzzles", client.prompts[0])


class ReviewTests(unittest.TestCase):
    OK = {"verdict": "ok", "fun": "4", "drop": ""}

    def review(self, **change):
        rows = [{"id": str(i), **self.OK} for i in range(3)]
        rows[1].update(change)
        return review(POOL[:3], Client(rows))

    def test_records_fun(self):
        for c in self.review():
            self.assertEqual((c.fun, c.spare), (4, False))

    def test_unsafe_entries_go_and_dull_ones_are_kept_in_reserve(self):
        kept = [c.answer for c in self.review(verdict="unsafe")]
        self.assertEqual(kept, [ANSWERS[0], ANSWERS[2]])
        self.assertEqual(
            [c.spare for c in self.review(verdict="dull")], [False, True, False]
        )

    def test_drops_single_wordings(self):
        self.assertEqual(set(self.review(drop="easy, hard")[1].clues), {"medium"})
        self.assertEqual(len(self.review(drop="easy, medium, hard")), 2)

    def test_a_mostly_missing_review_is_refused(self):
        with self.assertRaises(ValueError):
            review(POOL[:10], Client([{"id": "0", **self.OK}]))


class TrialTests(unittest.TestCase):
    def test_a_test_solver_tries_every_wording_with_and_without_headlines(self):
        """It knows easy wordings cold, and medium ones only from the headlines."""

        def solve(prompt):
            news = "HEADLINE" in prompt
            entries = json.loads(prompt[prompt.rindex("[{") :])
            return [
                {
                    "id": e["id"],
                    "answer": ANSWERS[int(e["clue"].split()[-1])]
                    if "easy" in e["clue"] or (news and "medium" in e["clue"])
                    else "",
                }
                for e in entries
            ]

        client = Client(solve)
        got = trial(POOL[:3], [article(0, "HEADLINE of the day")], client)
        for c in got:
            self.assertEqual(
                c.trials,
                {"easy": (True, True), "medium": (False, True), "hard": (False, False)},
            )
        for prompt in client.prompts:
            for answer in ANSWERS[:3]:
                self.assertNotIn(answer, prompt)
        self.assertEqual(sum("HEADLINE" in p for p in client.prompts), 2)
        self.assertEqual(len(client.prompts), 4)

    def test_one_lucky_guess_counts_for_half(self):
        tries = iter(["ROCKETS", "", "", ""])
        lock = Lock()

        def solve(prompt):
            with lock:
                answer = next(tries)
            entries = json.loads(prompt[prompt.rindex("[{") :])
            return [{"id": e["id"], "answer": answer} for e in entries]

        [got] = trial(POOL[:1], [article(0)], Client(solve))
        self.assertEqual(sum(sum(t) for t in got.trials.values()), 3 * 0.5)


class GatherTests(unittest.TestCase):
    """One day's clues, topped up when the review leaves a subject too thin."""

    def gather(self, reject):
        self.drafts = []

        def reply(prompt):
            rows = json.loads(prompt[prompt.rindex("[{") :])
            if "body" in rows[0]:
                self.drafts.append(prompt)
                second = "Do not use these answers again" in prompt
                return [
                    {
                        "source": a["source"],
                        "answer": a["body"].split()[1 if second else 0],
                        "fame": "3",
                        **{
                            v: f"A {v} hint for this story"
                            for v in ("easy", "medium", "hard")
                        },
                    }
                    for a in rows
                ]
            return [
                {"id": e["id"], "fun": "3", "drop": "", "verdict": reject(e)}
                for e in rows
            ]

        days = [
            article(i, f"Item {i}", f"{ANSWERS[i]} {ANSWERS[i + 15]} spoke.")
            for i in range(15)
        ]
        return gather(days, (), Client(reply))

    def test_a_healthy_day_needs_one_round_of_drafting(self):
        self.assertEqual(len(self.gather(lambda e: "ok")), 15)
        self.assertEqual(len(self.drafts), 3)

    def test_a_subject_wiped_out_by_the_review_gets_new_clues(self):
        sports = set(ANSWERS[0:15:3])
        pool = self.gather(lambda e: "unsafe" if e["answer"] in sports else "ok")
        fresh = {c.answer for c in pool if c.topic == "sports"}
        self.assertEqual(fresh, set(ANSWERS[15:30:3]))
        self.assertGreater(len(self.drafts), 3)

    def test_ordinary_politics_is_not_unsafe(self):
        client = Client([{"id": "0", "verdict": "ok", "drop": "", "fun": "3"}])
        review(POOL[:1], client)
        self.assertIn("Ordinary politics", client.prompts[0])


def believer(rate):
    """A model trained on readers who solve clues at the given rate by fame."""
    rows = [
        (who, Clue(t, h, f, x, x, "easy"), (f * 7 + i) % 10 < rate(f) * 10, 0)
        for i in range(10)
        for who in LIMITS
        for f in range(1, 6)
        for t, h, x in (("sports", True, True), ("entertainment", False, False))
    ]
    return ReaderModel(rows)


class ComposeTests(unittest.TestCase):
    def test_a_trained_creator_expects_to_do_better(self):
        blank = compose(POOL, ReaderModel([]), seed=1, want=40)
        trained = compose(POOL, believer(lambda f: 0.95 if f >= 3 else 0.05), 1, 40)
        self.assertGreater(trained.on_target, blank.on_target + 0.1)
        for score in trained.forecast.values():
            self.assertTrue(4.5 < score < 6.5, score)

    def test_never_repeats_an_answer_from_an_earlier_puzzle(self):
        first = compose(POOL, ReaderModel([]), seed=1, want=10)
        used = {w.answer for w in first.words}
        again = compose(POOL, ReaderModel([]), seed=1, want=10, used=used)
        self.assertFalse(used & {w.answer for w in again.words})

    def test_a_thin_day_falls_back_to_reserves(self):
        """Six good clues cannot fill a grid, so the dull ones step in."""
        pool = [c.model_copy(update={"spare": i >= 6}) for i, c in enumerate(POOL)]
        self.assertEqual(len(compose(pool, ReaderModel([]), 1, 10).words), 8)

    def test_a_day_without_one_subject_still_gives_a_puzzle(self):
        pool = [c for c in POOL if c.topic != "sports"]
        self.assertEqual(len(compose(pool, ReaderModel([]), 1, 10).words), 8)

    def test_each_word_carries_the_wording_it_chose(self):
        puzzle = compose(POOL, ReaderModel([]), seed=2, want=10)
        for w, c in zip(puzzle.words, puzzle.clues):
            self.assertIn(f"A {c.level} hint", w.clue)
            self.assertEqual(
                (c.cold, c.skimmed),
                {"easy": (True, True), "medium": (False, True), "hard": (False, False)}[
                    c.level
                ],
            )


class ProofreadTests(unittest.TestCase):
    """A last look at the chosen clues, with a replacement for any that fail."""

    def finish(self, faulty):
        self.seen = []

        def reply(prompt):
            entries = json.loads(prompt[prompt.rindex("[{") :])
            self.seen.append([e["answer"] for e in entries])
            return [
                {"id": e["id"], "problem": faulty(e), "why": "A reason"}
                for e in entries
            ]

        return finish(POOL, ReaderModel([]), 1, 10, (), Client(reply))

    def test_good_puzzles_pass_straight_through(self):
        first = compose(POOL, ReaderModel([]), 1, 10)
        self.assertEqual(self.finish(lambda e: "none").words, first.words)
        self.assertEqual(len(self.seen), 1)

    def test_a_faulty_clue_is_replaced(self):
        bad = compose(POOL, ReaderModel([]), 1, 10).words[0].clue
        done = self.finish(lambda e: "wrong target" if e["clue"] == bad else "none")
        self.assertNotIn(bad, [w.clue for w in done.words])
        self.assertGreater(len(self.seen), 1)

    def test_approved_clues_are_not_read_twice(self):
        bad = compose(POOL, ReaderModel([]), 1, 10).words[0].clue
        self.finish(lambda e: "false" if e["clue"] == bad else "none")
        self.assertLessEqual(len(self.seen[1]), 8)
        self.assertFalse(set(self.seen[0][1:]) & set(self.seen[1]))

    def test_an_impossible_proofreader_cannot_stop_the_presses(self):
        self.assertEqual(len(self.finish(lambda e: "unclear").words), 8)


class CoachTests(unittest.TestCase):
    def setUp(self):
        self.puzzle = compose(POOL, ReaderModel([]), seed=2, want=5)
        w = self.puzzle.words
        self.plays = [
            Play(
                persona="sports_fan",
                attempts=(
                    Attempt(word=w[0].id, guess=w[0].answer),
                    Attempt(word=w[1].id, guess="WRONG"),
                    Attempt(word=w[2].id, guess=""),
                ),
                gave_up=False,
                words_solved=1,
            )
        ]

    def test_study_says_what_happened_to_each_clue(self):
        rows = study(self.puzzle, self.plays)
        self.assertEqual(
            [r["sports_fan"] for r in rows[:4]],
            ["solved", "guessed WRONG", "left blank", "never reached"],
        )

    def notes(self, *texts):
        client = Client([{"note": t} for t in texts])
        return reflect(["Old note."], self.puzzle, self.plays, client), client

    def test_notes_replace_the_old_ones(self):
        got, client = self.notes("Give the surname when asking for a first name.")
        self.assertEqual(got, ["Give the surname when asking for a first name."])
        for part in ("Old note.", "guessed WRONG", "never reached"):
            self.assertIn(part, client.prompts[0])

    def test_notes_stay_short_and_general(self):
        answer = self.puzzle.words[0].answer.title()
        for bad in (
            ["word " * 40],
            ["A fair note."] * (MAX_NOTES + 1),
            [f"Avoid asking for {answer} again."],
            ["Balance the set so every reader solves five or six."],
            ["Interleave sports and film clues."],
        ):
            with self.assertRaises(ValueError):
                self.notes(*bad)


if __name__ == "__main__":
    unittest.main()
