import io
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import requests

from crossword.creator import edit_clues, ground, propose, tokens
from crossword.models import CREATOR_MODEL, PLAYER_MODEL, Article
from crossword.news import collect
from crossword.policy import START, decide

FILLER = "Officials shared further details of the event with reporters. " * 5


def story(title, lead, topic="entertainment", n=0):
    return Article(
        title=title,
        url=f"https://news.test/{n}",
        published_at="2026-12-22T10:00:00+05:30",
        topic=topic,
        body=lead + " " + FILLER,
    )


class GrimClueTests(unittest.TestCase):
    def use(self, answer, clue, article):
        return ground({"answer": answer, "clue": clue}, article, tokens(article.title))

    def test_rejects_a_grim_clue(self):
        a = story("Police brief reporters in Mumbai", "Officer Kadam spoke.")
        self.assertIsNone(self.use("KADAM", "Officer who arrested an influencer", a))

    def test_rejects_a_clean_clue_from_a_grim_headline(self):
        a = story("Actor found dead in Kannur", "The report came from Kerala.")
        self.assertIsNone(self.use("KANNUR", "Kerala district in the news today", a))

    def test_rejects_a_clean_clue_whose_evidence_is_grim(self):
        a = story("Israel confirms an operation", "Commander Nadel was killed there.")
        self.assertIsNone(self.use("NADEL", "First name of a naval commander", a))

    def test_keeps_a_playful_film_headline(self):
        a = story("Is Suhana Khan out to kill Shah Rukh Khan? Trailer lands", "Fun.")
        self.assertIsNotNone(self.use("SUHANA", "Khan who stars in the new trailer", a))

    def test_editor_cannot_add_a_grim_clue(self):
        a = story("Singer Carter opens festival", "Crowds cheered.")
        word = SimpleNamespace(
            id="1A", answer="CARTER", clue="Singer who opened it", source=a.source()
        )
        solution = SimpleNamespace(words=[word], candidates=[SimpleNamespace(bucket=0)])

        class Client:
            def ask(self, *args, validate, **options):
                validate([{"id": "1A", "clue": "Singer mourned after a festival"}])

        with self.assertRaisesRegex(ValueError, "Unusable edited clue"):
            edit_clues(solution, [a], Client())


class SkippedStoryTests(unittest.TestCase):
    def ask_with(self, sources):
        """Run the first creator batch against a reply naming these sources."""
        stories = [story(f"Singer Carter{i} opens show", "Fun.", n=i) for i in range(4)]

        class Accepted(Exception):
            pass

        class Client:
            def ask(self, *args, validate, **options):
                validate([{"source": s, "answer": "", "clue": ""} for s in sources])
                raise Accepted

        with self.assertRaises((Accepted, ValueError)) as caught:
            propose(stories, Client())
        return isinstance(caught.exception, Accepted)

    def test_the_writer_may_skip_a_grim_story(self):
        self.assertTrue(self.ask_with(["1", "2", "4"]))

    def test_an_invented_source_is_rejected(self):
        self.assertFalse(self.ask_with(["1", "2", "3", "4", "9"]))

    def test_an_empty_reply_is_rejected(self):
        self.assertFalse(self.ask_with([]))


class StartingPolicyTests(unittest.TestCase):
    def test_start_favours_no_category(self):
        self.assertEqual(sum(START), 8)
        self.assertEqual(len(set(START)), 1)

    def test_start_has_something_to_learn(self):
        reachable = [START[0] + START[i] for i in (1, 2, 3)]
        self.assertNotEqual(decide(START, START, reachable)[0], START)


class ModelRoleTests(unittest.TestCase):
    def test_writer_and_reader_are_different_models(self):
        self.assertNotEqual(CREATOR_MODEL, PLAYER_MODEL)


class Feed:
    headers = {"X-WP-TotalPages": "1"}

    def __init__(self, rows):
        self.rows = rows

    def raise_for_status(self):
        pass

    def json(self):
        return self.rows


def feed(host):
    """Nine usable stories per host, three for each specialist topic."""
    rows = []
    for i in range(9):
        path = ("sports", "entertainment", "business")[i % 3]
        rows.append(
            dict(
                date_gmt="2026-12-22T05:00:00",
                link=f"https://{host}/{path}/story-{i}",
                content=dict(rendered=f"<p>Report {i} from {host}. {FILLER}</p>"),
                title=dict(rendered=f"Unique{i * 'x'} topic{i * 'y'} from {host}"),
                categories=[(11, 39, 33)[i % 3]],
            )
        )
    return rows


class NewsOutageTests(unittest.TestCase):
    DAY = date(2026, 12, 22)

    def run_collect(self, tmp, failures):
        """Fail the News On AIR feed this many times before it answers."""
        left = [failures]

        def get(url, **options):
            host = url.split("/")[2]
            if "newsonair" in host and left[0]:
                left[0] -= 1
                raise requests.ConnectTimeout("slow")
            return Feed(feed(host))

        with (
            patch("crossword.news.requests.get", side_effect=get),
            patch("crossword.news.clock.sleep"),
            redirect_stdout(io.StringIO()),
        ):
            return collect(self.DAY, Path(tmp))

    def test_a_brief_outage_is_retried(self):
        with tempfile.TemporaryDirectory() as tmp:
            got = self.run_collect(tmp, failures=2)
            self.assertTrue(any("newsonair" in a.url for a in got))

    def test_a_lasting_outage_stops_and_caches_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(RuntimeError, "newsonair"):
                self.run_collect(tmp, failures=99)
            self.assertFalse((Path(tmp) / "articles.json").exists())
