import random
import unittest

from crossword.learner import (
    Clue,
    ReaderModel,
    changes,
    on_target,
    score_chances,
)
from crossword.models import LIMITS


def clue(topic="sports", headline=False, fame=3, cold=False, skimmed=False):
    return Clue(topic, headline, fame, cold, skimmed, "medium")


def simulate(truth, count, seed=1):
    """Attempts by invented readers whose habits we know."""
    rnd = random.Random(seed)
    rows = []
    for _ in range(count):
        c = clue(
            rnd.choice(["sports", "entertainment", "current_affairs"]),
            rnd.random() < 0.5,
            rnd.randint(1, 5),
            rnd.random() < 0.5,
            rnd.random() < 0.7,
        )
        who = rnd.choice(list(LIMITS))
        rows.append((who, c, rnd.random() < truth(who, c), 0))
    return rows


class ScoreChanceTests(unittest.TestCase):
    def test_chances_cover_every_outcome(self):
        chances = score_chances([0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2], 6)
        self.assertEqual(len(chances), 9)
        self.assertAlmostEqual(sum(chances), 1)

    def test_certain_clues_give_a_certain_score(self):
        self.assertAlmostEqual(score_chances([1] * 5 + [0] * 3, 3)[5], 1)

    def test_giving_up_stops_the_game_early(self):
        """Eight coin flips: an impatient reader ends up solving fewer."""
        mean = lambda limit: sum(  # noqa: E731
            n * p for n, p in enumerate(score_chances([0.5] * 8, limit))
        )
        self.assertLess(mean(3), mean(6))
        self.assertLess(mean(6), 4)

    def test_on_target_counts_five_and_six(self):
        self.assertAlmostEqual(on_target([1] * 6 + [0] * 2, 3), 1)
        self.assertAlmostEqual(on_target([1] * 7 + [0], 3), 0)
        self.assertAlmostEqual(on_target([1] * 4 + [0] * 4, 6), 0)


class ReaderModelTests(unittest.TestCase):
    def test_knows_nothing_before_the_first_round(self):
        m = ReaderModel([])
        for who in LIMITS:
            for c in (clue(fame=5, cold=True, skimmed=True), clue(fame=1)):
                self.assertAlmostEqual(m.chance(who, c), 0.5)

    def test_discovers_what_makes_a_clue_solvable(self):
        rows = simulate(lambda who, c: 0.9 if c.fame >= 4 else 0.2, 120)
        m = ReaderModel(rows)
        self.assertGreater(m.chance("sports_fan", clue(fame=5)), 0.65)
        self.assertLess(m.chance("sports_fan", clue(fame=1)), 0.35)

    def test_learns_that_fans_know_their_own_subject(self):
        rows = simulate(lambda who, c: 0.9 if who == c.topic + "_fan" else 0.3, 150)
        m = ReaderModel(rows)
        own = m.chance("sports_fan", clue("sports"))
        other = m.chance("entertainment_fan", clue("sports"))
        self.assertGreater(own, other + 0.3)

    def test_learns_how_far_to_trust_the_test_solver(self):
        """Readers get most clues it solves, and a quarter of those it fails."""
        rows = [
            (who, clue(cold=cold, skimmed=cold), i % 20 < solved, 0)
            for i in range(20)
            for who in LIMITS
            for cold, solved in ((True, 18), (False, 5))
        ]
        m = ReaderModel(rows)
        banker = m.chance("sports_fan", clue(cold=True, skimmed=True))
        stumper = m.chance("sports_fan", clue())
        self.assertAlmostEqual(banker, 0.9, delta=0.07)
        self.assertAlmostEqual(stumper, 0.25, delta=0.07)

    def test_recent_rounds_count_for_more(self):
        """The writing improves, so an early disaster should stop weighing on it."""
        early = [("sports_fan", clue(), False, 4)] * 20
        late = [("sports_fan", clue(), True, 0)] * 20
        chance = ReaderModel(early + late).chance("sports_fan", clue())
        flat = [(who, c, ok, 0) for who, c, ok, _ in early + late]
        self.assertGreater(chance, ReaderModel(flat).chance("sports_fan", clue()) + 0.1)

    def test_stays_cautious_with_little_evidence(self):
        few = ReaderModel([("sports_fan", clue(), True, 0)] * 2)
        many = ReaderModel([("sports_fan", clue(), True, 0)] * 40)
        self.assertLess(
            few.chance("sports_fan", clue()), many.chance("sports_fan", clue())
        )
        self.assertLess(few.chance("sports_fan", clue()), 0.8)

    def test_same_evidence_gives_the_same_model(self):
        rows = simulate(lambda who, c: 0.6, 40)
        self.assertEqual(ReaderModel(rows).weights, ReaderModel(rows).weights)

    def test_says_what_changed_after_a_round(self):
        """The improvement log needs the difference, not just the final state."""
        rows = simulate(lambda who, c: 0.9 if c.fame >= 4 else 0.2, 120)
        [first, *_] = changes(ReaderModel([]), ReaderModel(rows))
        self.assertEqual(first["what"], "well-known answer")
        self.assertEqual(first["before"], 0)
        self.assertGreater(first["after"], 0.5)
        same = ReaderModel(rows)
        self.assertEqual(changes(same, same), [])

    def test_explains_itself_in_plain_words(self):
        rows = simulate(lambda who, c: 0.9 if c.fame >= 4 else 0.2, 120)
        beliefs = ReaderModel(rows).beliefs()
        self.assertEqual(beliefs[0]["what"], "well-known answer")
        self.assertGreater(beliefs[0]["effect"], 0)
        self.assertEqual(ReaderModel([]).beliefs(), [])


if __name__ == "__main__":
    unittest.main()
