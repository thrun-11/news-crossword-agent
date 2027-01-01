import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from crossword.llm import NVIDIA, VERCEL, Gateway, items_from

KEYS = {"VERCEL_API_KEY": "vercel-key", "NVIDIA_API_KEY": "nvidia-key"}


class Response:
    def __init__(self, code=200, finish="stop", text='{"items":[{"guess":"PLAINS"}]}'):
        self.status_code = code
        self.headers = {"Retry-After": "4"}
        self.finish = finish
        self.text = text

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def iter_lines(self, **kwargs):
        yield b": keepalive"
        for delta, finish in (
            ({"reasoning_content": "never cache this"}, None),
            ({"content": self.text[:8]}, None),
            ({"content": self.text[8:]}, self.finish),
        ):
            event = {"choices": [{"delta": delta, "finish_reason": finish}]}
            yield b"data: " + json.dumps(event).encode()
        yield b"data: [DONE]"


class GatewayTests(unittest.TestCase):
    def ask(self, responses, model="maker/one", thinking=False, **options):
        """Answer one question and return (reply, requests sent, saved file text)."""
        sent = []
        results = iter(responses)

        def post(url, **kwargs):
            sent.append(
                (url, kwargs["headers"], json.loads(json.dumps(kwargs["json"])))
            )
            self.assertFalse(kwargs["allow_redirects"])
            return next(results)

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict("os.environ", KEYS),
            patch("crossword.llm.requests.post", side_effect=post),
            patch("crossword.llm.time.sleep") as self.sleep,
            redirect_stdout(io.StringIO()),
        ):
            question = dict(model=model, thinking=thinking, limit=16, **options)
            got = Gateway(Path(tmp)).ask(
                "reader", "secret prompt", ("guess",), **question
            )
            again = Gateway(Path(tmp), offline=True).ask(
                "reader", "secret prompt", ("guess",), **question
            )
            self.assertEqual(got, again)
            saved = next(Path(tmp).glob("*.json")).read_text()
        return got, sent, saved

    def test_each_model_goes_to_its_own_provider_with_its_own_key(self):
        for model, url, key in (
            ("nvidia/some-model", NVIDIA, "nvidia-key"),
            ("qwen/some-model", NVIDIA, "nvidia-key"),
            ("deepseek/some-model", VERCEL, "vercel-key"),
        ):
            _, [(where, headers, body)], _ = self.ask([Response()], model=model)
            self.assertEqual(where, url)
            self.assertEqual(headers["Authorization"], "Bearer " + key)
            self.assertEqual(body["model"], model)

    def test_reasoning_is_switched_the_way_each_provider_expects(self):
        _, [(_, _, body)], _ = self.ask([Response()], thinking=True)
        self.assertEqual(body["reasoning"], {"effort": "low"})
        _, [(_, _, body)], _ = self.ask([Response()], model="nvidia/x")
        self.assertEqual(body["chat_template_kwargs"], {"enable_thinking": False})
        self.assertNotIn("reasoning", body)

    def test_nvidia_calls_are_spaced_out(self):
        """The free service stalls beyond about 40 calls a minute."""
        with patch.dict(Gateway.next_call, {NVIDIA: 0.0}):
            with patch("crossword.llm.time.monotonic", return_value=100.0):
                self.assertEqual(
                    [Gateway.wait_for(NVIDIA) for _ in "abc"], [0, 1.5, 3.0]
                )
                self.assertEqual([Gateway.wait_for(VERCEL) for _ in "ab"], [0, 0])

    def test_temperature_is_sent_only_when_asked(self):
        _, [(_, _, body)], _ = self.ask([Response()], temperature=0)
        self.assertEqual(body["temperature"], 0)
        _, [(_, _, body)], _ = self.ask([Response()])
        self.assertNotIn("temperature", body)

    def test_retries_then_saves_only_the_answer(self):
        got, sent, saved = self.ask(
            [Response(429), Response(finish="length"), Response()]
        )
        self.assertEqual([b["max_tokens"] for _, _, b in sent], [16, 16, 32])
        self.assertEqual(self.sleep.call_args_list[0].args, (4,))
        self.assertEqual(got, [{"guess": "PLAINS"}])
        for secret in ("vercel-key", "never cache this", "secret prompt"):
            self.assertNotIn(secret, saved)

    def test_survives_four_failures(self):
        self.assertEqual(len(self.ask([Response(429)] * 4 + [Response()])[1]), 5)

    def test_a_refused_key_stops_at_once(self):
        with self.assertRaisesRegex(RuntimeError, "HTTP 401"):
            self.ask([Response(401)])

    def test_a_rejected_reply_is_asked_again(self):
        def even(rows):
            if rows[0]["guess"] == "ODD":
                raise ValueError("odd")

        odd = Response(text='{"items":[{"guess":"ODD"}]}')
        got, sent, _ = self.ask([odd, Response()], validate=even)
        self.assertEqual((got[0]["guess"], len(sent)), ("PLAINS", 2))


class ItemTests(unittest.TestCase):
    def test_accepts_the_shapes_models_really_send(self):
        want = [{"id": "1", "fame": "4"}]
        for text in (
            '{"items":[{"id":"1","fame":"4"}]}',
            '{"items":[{"id":1,"fame":4,"note":"x"}]}',
            '[{"id":"1","fame":"4"}]',
            '```json\n{"items":[{"id":"1","fame":"4"}]}\n``` done',
        ):
            self.assertEqual(items_from(text, ("id", "fame")), want)

    def test_rejects_replies_without_the_fields(self):
        for text in ("", "sorry", '{"items":[]}', '{"items":[{"id":"1"}]}'):
            with self.assertRaises(ValueError):
                items_from(text, ("id", "fame"))


if __name__ == "__main__":
    unittest.main()
