import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from crossword.llm import ENDPOINT, Gateway
from crossword.player import hints, reading
from crossword.policy import decide
from crossword.storage import read


class ReaderTests(unittest.TestCase):
    def test_shortlists_only_draw_from_allowed_text(self):
        a = SimpleNamespace(
            topic="sports",
            title="Kolkata hosts badminton festival",
            body="Player Mavren wins badminton festival.",
        )
        b = SimpleNamespace(
            topic="entertainment",
            title="Film opens festival",
            body="Singer Carter leads festival ceremony.",
        )
        sports = reading([a, b], "sports_fan")
        rows = hints([{"clue": "Name in festival ceremony", "length": 6}], sports)
        self.assertIn("MAVREN", rows[0]["possible_fills"])
        self.assertNotIn("CARTER", rows[0]["possible_fills"])
        other = reading([a, b], "entertainment_fan")
        rows = hints([{"clue": "Name in festival ceremony", "length": 6}], other)
        self.assertIn("CARTER", rows[0]["possible_fills"])
        self.assertNotIn("MAVREN", rows[0]["possible_fills"])
        self.assertFalse(
            hints([{"clue": "No overlap", "length": 5}], sports)[0]["possible_fills"]
        )

    def test_feedback_has_two_distinct_outcomes(self):
        mix = (4, 1, 1, 2)
        self.assertEqual(decide(mix, mix, (4, 4, 4))[0], (5, 1, 1, 1))
        self.assertEqual(decide(mix, mix, (5, 5, 6))[0], mix)


class Response:
    def __init__(self, code=200, finish="stop"):
        self.status_code = code
        self.headers = {"Retry-After": "4"}
        self.finish = finish

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def iter_lines(self, **kwargs):
        yield b": keepalive"
        event = {
            "choices": [
                {
                    "delta": {"reasoning_content": "never cache this"},
                    "finish_reason": None,
                }
            ]
        }
        yield b"data: " + json.dumps(event).encode()
        msg = json.dumps({"items": [{"guess": "PLAINS", "word": "1D"}]})
        for payload, finish in [(msg[:8], None), (msg[8:], self.finish)]:
            event = {
                "choices": [{"delta": {"content": payload}, "finish_reason": finish}]
            }
            yield b"data: " + json.dumps(event).encode()
        yield b"data: [DONE]"


class ClientTests(unittest.TestCase):
    def test_retry_and_replay(self):
        calls = []
        results = iter([Response(429), Response(finish="length"), Response()])

        def post(url, **kwargs):
            self.assertEqual(url, ENDPOINT)
            self.assertFalse(kwargs["allow_redirects"])
            self.assertEqual(
                kwargs["headers"]["Authorization"], "Bearer dummy-test-key"
            )
            calls.append(kwargs["json"]["max_tokens"])
            return next(results)

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("crossword.llm.requests.post", side_effect=post),
            patch("crossword.llm.time.sleep") as sleep,
            redirect_stdout(io.StringIO()),
        ):
            key = Path(tmp) / "key"
            key.write_text("GEMINI_API_KEY=other\nVERCEL_API_KEY=dummy-test-key\n")
            cache = Path(tmp) / "cache"
            options = dict(
                label="reader",
                prompt="test prompt",
                fields=("guess", "word"),
                model="maker/model",
                thinking=False,
                limit=10,
            )
            got = Gateway(cache, key).ask(**options)
            self.assertEqual(calls, [10, 10, 20])
            self.assertEqual(sleep.call_args_list[0].args, (4,))
            self.assertEqual(got, Gateway(cache, offline=True).ask(**options))
            saved = next(cache.glob("*.json"))
            self.assertEqual(read(saved)["tries"], 3)
            for sensitive in ("dummy-test-key", "never cache this", "test prompt"):
                self.assertNotIn(sensitive, saved.read_text())

    def test_auth_error_does_not_fall_back(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict("os.environ", {"VERCEL_API_KEY": "test-key"}),
            patch("crossword.llm.requests.post", return_value=Response(401)) as post,
        ):
            with self.assertRaisesRegex(RuntimeError, "HTTP 401"):
                Gateway(Path(tmp)).ask(
                    "reader",
                    "prompt",
                    ["guess"],
                    model="maker/model",
                    thinking=False,
                    limit=16,
                )
            self.assertEqual(post.call_count, 1)

    def ask_live(self, responses, **options):
        """Return the request bodies sent while answering one question."""
        sent = []
        results = iter(responses)

        def post(url, **kwargs):
            sent.append(dict(kwargs["json"]))
            return next(results)

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict("os.environ", {"VERCEL_API_KEY": "test-key"}),
            patch("crossword.llm.requests.post", side_effect=post),
            patch("crossword.llm.time.sleep"),
            redirect_stdout(io.StringIO()),
        ):
            Gateway(Path(tmp)).ask(
                "reader", "prompt", ("guess", "word"), limit=16, **options
            )
        return sent

    def test_request_carries_the_chosen_model_and_reasoning(self):
        for thinking, effort in ((True, "low"), (False, "none")):
            body = self.ask_live([Response()], model="maker/one", thinking=thinking)[0]
            self.assertEqual(body["model"], "maker/one")
            self.assertEqual(body["reasoning"], {"effort": effort})

    def test_unattended_run_survives_four_failures(self):
        sent = self.ask_live(
            [Response(429)] * 4 + [Response()], model="maker/one", thinking=False
        )
        self.assertEqual(len(sent), 5)
