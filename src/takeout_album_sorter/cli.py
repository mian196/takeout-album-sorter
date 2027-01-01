"""Command line interface for takeout-album-sorter."""

from __future__ import annotations

import argparse
import sys

from .organizer import MODES, organize, revert
from .parser import parse_report_file, save_albums


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="takeout-album-sorter",
        description="Parse a Google Takeout album report and organize album media.",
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

    p_rev = sub.add_parser(
        "revert", help="Undo organize: move files back and remove links"
    )
    p_rev.add_argument("albums", help="Albums folder that holds the album.json files")
    p_rev.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would happen without changing any file",
    )
    return parser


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
        result = organize(args.source, args.albums, args.mode, args.dry_run)
        prefix = "Would place" if args.dry_run else "Placed"
        print(f"{prefix} {result.done} files ({result.mode}).")
        print(f"Already in album folder: {result.already_present}")
        if result.missing:
            print(f"Not found in library: {len(result.missing)}")
            for album, name in result.missing[:20]:
                print(f"  {album}/{name}")
            if len(result.missing) > 20:
                print(f"  ... and {len(result.missing) - 20} more")
        if result.errors:
            print(f"Errors: {len(result.errors)}")
            for name, message in result.errors:
                print(f"  {name}: {message}")
        return 1 if result.errors else 0

    if args.command == "revert":
        result = revert(args.albums, args.dry_run)
        prefix = "Would" if args.dry_run else ""
        print(f"{prefix} move back {result.restored} files.".strip())
        print(f"{prefix} remove {result.removed} links.".strip())
        if result.missing:
            print(f"Already gone: {len(result.missing)}")
            for path in result.missing[:20]:
                print(f"  {path}")
            if len(result.missing) > 20:
                print(f"  ... and {len(result.missing) - 20} more")
        if result.errors:
            print(f"Errors: {len(result.errors)}")
            for name, message in result.errors:
                print(f"  {name}: {message}")
        return 1 if result.errors else 0

    return 2


if __name__ == "__main__":
    sys.exit(main())
