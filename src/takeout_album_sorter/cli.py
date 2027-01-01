"""Command line interface for takeout-album-sorter."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import TextIO

from . import __version__
from .organizer import MODES, organize, revert
from .parser import parse_report_file, save_albums

DEFAULT_LIST_LIMIT = 20


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="takeout-album-sorter",
        description="Parse a Google Takeout album report and organize album media.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_parse = sub.add_parser(
        "parse", help="Parse archive_browser.html into <albums>/<album>/album.json"
    )
    p_parse.add_argument("report", help="Path to archive_browser.html")
    p_parse.add_argument("output", help="Output folder for album JSON files")

    p_org = sub.add_parser(
        "organize", help="Place album media from a cleaned library into album folders"
    )
    p_org.add_argument(
        "source", help="Cleaned Takeout library folder (e.g. Google Photos)"
    )
    p_org.add_argument("albums", help="Albums folder that holds the album.json files")
    p_org.add_argument(
        "--mode",
        choices=MODES,
        default="move",
        help="How to place media: move (default), hardlink or symlink",
    )
    p_org.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would happen without changing any file",
    )
    p_org.add_argument(
        "--silent",
        action="store_true",
        help="Do not show progress lines",
    )
    p_org.add_argument(
        "--all",
        action="store_true",
        help="List every missing file and every error",
    )
    p_org.add_argument(
        "--summary",
        metavar="PATH",
        help="Write the result summary to a JSON file",
    )

    p_tui = sub.add_parser("tui", help="Open the interactive terminal user interface")
    p_tui.set_defaults(command="tui")

    p_rev = sub.add_parser(
        "revert", help="Undo organize: move files back and remove links"
    )
    p_rev.add_argument("albums", help="Albums folder that holds the album.json files")
    p_rev.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would happen without changing any file",
    )
    p_rev.add_argument(
        "--silent",
        action="store_true",
        help="Do not show progress lines",
    )
    p_rev.add_argument(
        "--all",
        action="store_true",
        help="List every entry instead of the first 20",
    )
    p_rev.add_argument(
        "--summary",
        metavar="PATH",
        help="Write the result summary to a JSON file",
    )
    return parser


def _make_progress(
    silent: bool, stream: TextIO | None = None
) -> Callable[[int, int, str], None] | None:
    """Return a progress reporter, or None when output is silent."""
    if silent:
        return None
    if stream is None:
        stream = sys.stderr
    interactive = hasattr(stream, "isatty") and stream.isatty()

    def report(done: int, total: int, label: str) -> None:
        if interactive:
            line = f"[{done}/{total}] {label}"
            stream.write("\r" + line[:78].ljust(78))
            if done == total:
                stream.write("\n")
            stream.flush()
        elif done == total or done % 100 == 0:
            stream.write(f"[{done}/{total}] {label}\n")
            stream.flush()

    return report


def _print_items(
    title: str,
    items: list[str],
    show_all: bool,
    limit: int = DEFAULT_LIST_LIMIT,
) -> None:
    print(f"{title}: {len(items)}")
    shown = items if show_all else items[:limit]
    for item in shown:
        print(f"  {item}")
    if len(items) > len(shown):
        print(f"  ... and {len(items) - len(shown)} more (use --all to show all)")


def _write_summary(path: str, data: dict[str, object]) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Summary written to {target}")


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command == "parse":
        albums = parse_report_file(args.report)
        written = save_albums(albums, args.output)
        media = sum(len(a.files) for a in albums)
        print(f"Parsed {len(albums)} albums, {media} media files.")
        for path in written:
            print(f"  wrote {path}")
        return 0

    if args.command == "organize":
        progress = _make_progress(args.silent)
        result = organize(
            args.source, args.albums, args.mode, args.dry_run, progress=progress
        )
        prefix = "Would place" if args.dry_run else "Placed"
        print(f"{prefix} {result.done} files ({result.mode}).")
        print(f"Already in album folder: {result.already_present}")
        if result.missing:
            _print_items(
                "Not found in library",
                [f"{album}/{name}" for album, name in result.missing],
                args.all,
            )
        if result.errors:
            _print_items(
                "Errors",
                [f"{name}: {message}" for name, message in result.errors],
                args.all,
            )
        if args.summary:
            _write_summary(
                args.summary,
                {
                    "command": "organize",
                    "mode": result.mode,
                    "dry_run": args.dry_run,
                    "done": result.done,
                    "already_present": result.already_present,
                    "missing": [
                        {"album": album, "file": name} for album, name in result.missing
                    ],
                    "errors": [
                        {"file": name, "message": message}
                        for name, message in result.errors
                    ],
                },
            )
        return 1 if result.errors else 0

    if args.command == "tui":
        from .tui import run_tui

        return run_tui()

    if args.command == "revert":
        progress = _make_progress(args.silent)
        result = revert(args.albums, args.dry_run, progress=progress)
        prefix = "Would" if args.dry_run else ""
        print(f"{prefix} move back {result.restored} files.".strip())
        print(f"{prefix} remove {result.removed} links.".strip())
        if result.missing:
            _print_items("Already gone", result.missing, args.all)
        if result.errors:
            _print_items(
                "Errors",
                [f"{name}: {message}" for name, message in result.errors],
                args.all,
            )
        if args.summary:
            _write_summary(
                args.summary,
                {
                    "command": "revert",
                    "dry_run": args.dry_run,
                    "restored": result.restored,
                    "removed": result.removed,
                    "missing": result.missing,
                    "errors": [
                        {"file": name, "message": message}
                        for name, message in result.errors
                    ],
                },
            )
        return 1 if result.errors else 0

    return 2


if __name__ == "__main__":
    sys.exit(main())
