import argparse
from datetime import date
from pathlib import Path

from .runner import run


def main():
    parser = argparse.ArgumentParser(
        description="News crosswords that learn from how their readers play."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in (
        ("train", "Learn from five rounds of play"),
        ("final", "Make three puzzles from unseen days with the creator frozen"),
        ("compare", "Play four versions of the creator on the same unseen days"),
        ("try", "Make and play one puzzle for any date"),
        ("show", "Build a web page to play the puzzles and see what was learned"),
    ):
        cmd = commands.add_parser(name, help=text)
        cmd.add_argument("--out", type=Path, default=Path("runs"))
        cmd.add_argument(
            "--key-file",
            type=Path,
            help="File with VERCEL_API_KEY=... and NVIDIA_API_KEY=... lines"
            " (or set them in the environment)",
        )
        cmd.add_argument(
            "--news-dir", type=Path, help="Folder of YYYY-MM-DD.jsonl articles"
        )
        cmd.add_argument(
            "--offline", action="store_true", help="Use saved news and replies only"
        )
        if name == "try":
            cmd.add_argument("--date", type=date.fromisoformat, required=True)
            cmd.add_argument(
                "--trained", action="store_true", help="Use what training taught it"
            )
        elif name != "show":
            cmd.add_argument("--plan", type=Path, default=Path("run.example.toml"))
    args = parser.parse_args()
    try:
        run(args)
    except (ValueError, RuntimeError, OSError) as err:
        parser.exit(1, f"Stopped: {err}\n")


if __name__ == "__main__":
    main()
