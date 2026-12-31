import argparse
from datetime import date
from pathlib import Path

from .runner import run


def main():
    parser = argparse.ArgumentParser(
        description="Build news crosswords, play them and learn from the results."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in [
        ("dev", "Build one development puzzle"),
        ("train", "Run five training rounds"),
        ("final", "Use the frozen creator on three new dates"),
        ("baseline", "Compare the initial policy"),
    ]:
        cmd = commands.add_parser(name, help=help_text)
        cmd.add_argument("--out", type=Path, default=Path("runs"))
        cmd.add_argument(
            "--news-dir",
            type=Path,
            help="Use YYYY-MM-DD.jsonl archives instead of fetching news",
        )
        cmd.add_argument(
            "--key-file",
            type=Path,
            help="Local file containing VERCEL_API_KEY=... (or use the environment)",
        )
        cmd.add_argument(
            "--offline", action="store_true", help="Use saved inputs and responses only"
        )
        if name == "dev":
            cmd.add_argument(
                "--date",
                type=date.fromisoformat,
                action="append",
                required=True,
                help="Repeat for consecutive development rounds with feedback",
            )
        else:
            cmd.add_argument("--plan", type=Path, default=Path("run.toml"))
    args = parser.parse_args()
    try:
        run(args)
    except (ValueError, RuntimeError, OSError) as e:
        parser.exit(1, f"Stopped: {e}\n")


if __name__ == "__main__":
    main()
