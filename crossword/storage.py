"""Private checkpoints. Replace only after successfully serializing an entire file."""

import hashlib
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


def digest(obj):
    data = json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()
    return hashlib.sha256(data).hexdigest()


def write(path: Path, obj):
    content = (
        obj
        if isinstance(obj, str)
        else json.dumps(obj, indent=2, ensure_ascii=False) + "\n"
    )
    path.parent.mkdir(exist_ok=True, parents=True)
    with NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as f:
        f.write(content)
    os.replace(f.name, path)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))
