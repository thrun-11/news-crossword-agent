"""Vercel AI Gateway only. No redirects, model fallbacks, or credentials in logs."""

import json
import os
import re
import time
from pathlib import Path

import requests

from .storage import digest, read, write

ENDPOINT = "https://ai-gateway.vercel.sh/v1/chat/completions"
KEYS = ("VERCEL_API_KEY", "AI_GATEWAY_API_KEY")
TRIES = 5


def api_key(file=None):
    if file:
        for line in Path(file).read_text(encoding="utf-8-sig").splitlines():
            name, sep, val = line.partition("=")
            if sep and name.strip().upper() in KEYS:
                return val.strip().strip("'\"")
        raise ValueError("No VERCEL_API_KEY entry in the provided file")
    for name in KEYS:
        if key := os.getenv(name):
            return key.strip()
    raise ValueError("Set VERCEL_API_KEY or use --key-file for live requests")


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


def response_items(text, fields):
    obj = json.loads(text)
    if (
        not isinstance(obj, dict)
        or set(obj) != {"items"}
        or not isinstance(obj["items"], list)
    ):
        raise ValueError("Expected a JSON items array")
    for item in obj["items"]:
        if (
            not isinstance(item, dict)
            or set(item) != set(fields)
            or not all(isinstance(v, str) for v in item.values())
        ):
            raise ValueError("Wrong item shape")
    return obj["items"]


class Gateway:
    def __init__(self, cache, key_file=None, offline=False):
        self.cache = cache
        self.key_file = key_file
        self.offline = offline

    def ask(self, label, prompt, fields, *, model, thinking, limit, validate=None):
        """Persist only accepted outputs. Never retry a valid incorrect guess."""
        body = dict(
            model=model,
            stream=True,
            max_tokens=limit,
            stream_options={"include_usage": True},
            reasoning={"effort": "low" if thinking else "none"},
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
        path = self.cache / (digest([label, body]) + ".json")
        if path.exists():
            items = read(path)["items"]
            if validate:
                validate(items)
            return items
        if self.offline:
            raise RuntimeError(f"Missing saved response for {label} in offline mode")
        key = api_key(self.key_file)
        if not re.fullmatch(r"[A-Za-z0-9._-]+", key):
            raise ValueError("Gateway key format is invalid")
        headers = {"Authorization": "Bearer " + key, "Accept": "text/event-stream"}
        for attempt in range(TRIES):
            started = time.monotonic()
            delay = 2 ** (attempt + 1)
            try:
                with requests.post(
                    ENDPOINT,
                    json=body,
                    headers=headers,
                    timeout=(10, 110),
                    stream=True,
                    allow_redirects=False,
                ) as resp:
                    if resp.status_code in (408, 429, 500, 502, 503, 504):
                        if resp.headers.get("Retry-After", "").isdigit():
                            delay = max(delay, int(resp.headers["Retry-After"]))
                        raise ValueError(f"HTTP {resp.status_code}")
                    if resp.status_code != 200:
                        raise RuntimeError(
                            f"The gateway refused {label} (HTTP {resp.status_code})"
                        )
                    parts = []
                    finish = None
                    tokens = None
                    for line in resp.iter_lines(chunk_size=512):
                        if time.monotonic() - started > 180:
                            raise ValueError("Slow stream")
                        if not line.startswith(b"data:"):
                            continue
                        data = line[5:].strip()
                        if data == b"[DONE]":
                            break
                        event = json.loads(data)
                        if event.get("usage"):
                            tokens = event["usage"].get("total_tokens")
                        for ch in event.get("choices", []):
                            parts.append(ch.get("delta", {}).get("content") or "")
                            finish = ch.get("finish_reason") or finish
                    if finish == "length":
                        body["max_tokens"] = min(16384, body["max_tokens"] * 2)
                        raise ValueError("Truncated response")
                    items = response_items("".join(parts), fields)
                    if validate:
                        validate(items)
                seconds = round(time.monotonic() - started, 2)
                write(
                    path,
                    {
                        "request": label,
                        "model": model,
                        "seconds": seconds,
                        "tokens": tokens,
                        "tries": attempt + 1,
                        "items": items,
                    },
                )
                print(f"{label} completed in {seconds}s", flush=True)
                return items
            except (requests.RequestException, ValueError, TypeError, KeyError) as err:
                reason = type(err).__name__
                if isinstance(err, ValueError) and str(err).startswith(
                    ("HTTP ", "Truncated", "Slow stream")
                ):
                    reason = str(err)
                print(f"{label} attempt {attempt + 1} failed ({reason})", flush=True)
                if attempt < TRIES - 1:
                    time.sleep(delay)
        raise RuntimeError(
            f"Could not complete {label}. Re-run to resume from saved responses."
        )
