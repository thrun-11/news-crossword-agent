"""One adapter for every model call. No redirects, model fallbacks or keys in logs."""

import json
import os
import re
import time
from pathlib import Path
from threading import Lock

import requests

from .storage import digest, read, write

VERCEL = "https://ai-gateway.vercel.sh/v1/chat/completions"
NVIDIA = "https://integrate.api.nvidia.com/v1/chat/completions"
SERVED_BY_NVIDIA = ("nvidia/", "qwen/")
TRIES = 5
TEMPORARY = (408, 429, 500, 502, 503, 504)
SPACING = {NVIDIA: 1.5}  # Seconds between calls. The free service stalls if rushed.


def api_key(name, file=None):
    if file:
        for line in Path(file).read_text(encoding="utf-8-sig").splitlines():
            found, sep, value = line.partition("=")
            if sep and found.strip().upper() == name:
                return value.strip().strip("'\"")
        raise ValueError(f"No {name} entry in the provided file")
    if key := os.getenv(name):
        return key.strip()
    raise ValueError(f"Set {name} or use --key-file for live requests")


def schema(fields):
    item = dict(
        type="object",
        properties={f: {"type": "string"} for f in fields},
        required=list(fields),
        additionalProperties=False,
    )
    return dict(
        type="object",
        properties={"items": {"type": "array", "items": item}},
        required=["items"],
        additionalProperties=False,
    )


def items_from(text, fields):
    """Read the rows out of a reply. Models wrap, number and decorate them freely."""
    starts = [i for i in (text.find("{"), text.find("[")) if i >= 0]
    if not starts:
        raise ValueError("No JSON in the reply")
    found, _ = json.JSONDecoder().raw_decode(text[min(starts) :])
    rows = found.get("items") if isinstance(found, dict) else found
    rows = [
        {f: str(r[f]) for f in fields}
        for r in rows or []
        if isinstance(r, dict) and set(fields) <= set(r)
    ]
    if not rows:
        raise ValueError("No usable rows in the reply")
    return rows


class Gateway:
    next_call = {}
    queue = Lock()

    @classmethod
    def wait_for(cls, url):
        """How long this call should wait for its turn."""
        if url not in SPACING:
            return 0
        with cls.queue:
            now = time.monotonic()
            start = max(now, cls.next_call.get(url, 0.0))
            cls.next_call[url] = start + SPACING[url]
            return start - now

    def __init__(self, cache, key_file=None, offline=False):
        self.cache = cache
        self.key_file = key_file
        self.offline = offline

    def ask(
        self,
        label,
        prompt,
        fields,
        *,
        model,
        thinking,
        limit,
        temperature=None,
        validate=None,
    ):
        """Ask once and keep the accepted answer, so any run can be replayed."""
        nvidia = model.startswith(SERVED_BY_NVIDIA)
        body = dict(
            model=model,
            stream=True,
            max_tokens=limit,
            messages=[{"role": "user", "content": prompt}],
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "crossword",
                    "strict": True,
                    "schema": schema(fields),
                },
            },
        )
        if nvidia:
            body["chat_template_kwargs"] = {"enable_thinking": thinking}
        else:
            body["reasoning"] = {"effort": "low" if thinking else "none"}
        if temperature is not None:
            body["temperature"] = temperature
        path = self.cache / (digest([label, body]) + ".json")
        if path.exists():
            return read(path)["items"]
        if self.offline:
            raise RuntimeError(f"Missing saved response for {label} in offline mode")
        key = api_key("NVIDIA_API_KEY" if nvidia else "VERCEL_API_KEY", self.key_file)
        if not re.fullmatch(r"[A-Za-z0-9._-]+", key):
            raise ValueError("The API key format is invalid")
        url = NVIDIA if nvidia else VERCEL
        for attempt in range(TRIES):
            if pause := self.wait_for(url):
                time.sleep(pause)
            started = time.monotonic()
            delay = 2 ** (attempt + 1)
            try:
                with requests.post(
                    url,
                    json=body,
                    headers={"Authorization": "Bearer " + key},
                    timeout=(10, 60),
                    stream=True,
                    allow_redirects=False,
                ) as resp:
                    if resp.status_code in TEMPORARY:
                        if resp.headers.get("Retry-After", "").isdigit():
                            delay = max(delay, int(resp.headers["Retry-After"]))
                        raise ValueError(f"HTTP {resp.status_code}")
                    if resp.status_code != 200:
                        raise RuntimeError(f"{label} refused (HTTP {resp.status_code})")
                    items = self.collect(resp, body, fields, started)
                if validate:
                    validate(items)
                write(
                    path,
                    {
                        "request": label,
                        "model": model,
                        "seconds": round(time.monotonic() - started, 2),
                        "tries": attempt + 1,
                        "items": items,
                    },
                )
                return items
            except (requests.RequestException, ValueError, TypeError, KeyError) as err:
                reason = str(err) if type(err) is ValueError else type(err).__name__
                print(
                    f"  {label}: try {attempt + 1} failed ({reason[:80]})", flush=True
                )
                if attempt < TRIES - 1:
                    time.sleep(delay)
        raise RuntimeError(
            f"Could not complete {label}. Run the same command again to resume."
        )

    @staticmethod
    def collect(resp, body, fields, started):
        parts = []
        finish = None
        for line in resp.iter_lines(chunk_size=512):
            if time.monotonic() - started > 150:
                raise ValueError("Slow reply")
            if not line.startswith(b"data:"):
                continue
            data = line[5:].strip()
            if data == b"[DONE]":
                break
            for choice in json.loads(data).get("choices", []):
                parts.append(choice.get("delta", {}).get("content") or "")
                finish = choice.get("finish_reason") or finish
        if finish == "length":
            body["max_tokens"] = min(16384, body["max_tokens"] * 2)
            raise ValueError("Reply was cut off")
        return items_from("".join(parts), fields)
