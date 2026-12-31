import random
import unittest

from crossword.learner import (
    LIMITS,
    Clue,
    ReaderModel,
    on_target,
    score_chances,
)


def clue(
    topic="sports", headline=False, level="medium", fame=3, crossings=2, size=6, odds=5
):
    return Clue(topic, headline, level, fame, crossings, size, odds)


def simulate(truth, count, seed=1):
    """Observations from an invented reader whose habits we know."""
    rnd = random.Random(seed)
    rows = []
    for _ in range(count):
        c = clue(
            rnd.choice(["sports", "entertainment", "current_affairs"]),
            rnd.random() < 0.5,
            rnd.choice(["easy", "medium", "hard"]),
            rnd.randint(1, 5),
            rnd.randint(1, 4),
            rnd.randint(3, 9),
        )
        who = rnd.choice(list(LIMITS))
        rows.append((who, c, rnd.random() < truth(who, c)))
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
            for c in (clue(level="easy", fame=5), clue(level="hard", fame=1)):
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

    def test_learns_how_far_to_trust_the_reviewer(self):
        """The reviewer says 1 in 10 would solve these. In play, half do."""
        rows = [
            (who, clue(odds=odds), i % 10 < solved)
            for i in range(20)
            for who in LIMITS
            for odds, solved in ((1, 5), (9, 10))
        ]
        m = ReaderModel(rows)
        self.assertAlmostEqual(m.chance("sports_fan", clue(odds=1)), 0.5, delta=0.1)
        self.assertGreater(m.chance("sports_fan", clue(odds=9)), 0.85)

    def test_recent_rounds_count_for_more(self):
        """The writing improves, so an early disaster should stop weighing on it."""
        early = [("sports_fan", clue(), False, 4)] * 20
        late = [("sports_fan", clue(), True, 0)] * 20
        chance = ReaderModel(early + late).chance("sports_fan", clue())
        flat = [(who, c, ok, 0) for who, c, ok, _ in early + late]
        self.assertGreater(chance, ReaderModel(flat).chance("sports_fan", clue()) + 0.1)

    def test_stays_cautious_with_little_evidence(self):
        few = ReaderModel([("sports_fan", clue(), True)] * 2)
        many = ReaderModel([("sports_fan", clue(), True)] * 40)
        self.assertLess(
            few.chance("sports_fan", clue()), many.chance("sports_fan", clue())
        )
        self.assertLess(few.chance("sports_fan", clue()), 0.8)

    def test_same_evidence_gives_the_same_model(self):
        rows = simulate(lambda who, c: 0.6, 40)
        self.assertEqual(ReaderModel(rows).weights, ReaderModel(rows).weights)

    def test_explains_itself_in_plain_words(self):
        rows = simulate(lambda who, c: 0.9 if c.fame >= 4 else 0.2, 120)
        beliefs = ReaderModel(rows).beliefs()
        self.assertEqual(beliefs[0]["what"], "well-known answer")
        self.assertGreater(beliefs[0]["effect"], 0)
        self.assertEqual(ReaderModel([]).beliefs(), [])


if __name__ == "__main__":
    unittest.main()
