"""Parse the album-only Google Takeout ``archive_browser.html`` report.

The report lists one folder block per album. Each block contains the files
of that album, including supplementary ``.json`` metadata files. This module
keeps only the media files and writes one ``album.json`` per album into the
output directory::

    <output>/<album folder>/album.json
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path


@dataclass
class Album:
    """An album from the report: its name and its media file names."""

    name: str
    files: list[str] = field(default_factory=list)


class _ReportParser(HTMLParser):
    """Collect album folders and their media files from the report HTML."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.albums: list[Album] = []
        self._capture: str | None = None  # "album" | "file"
        self._buffer: list[str] = []
        self._in_leaf = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "div":
            return
        classes = (dict(attrs).get("class") or "").split()
        if "file-leaf" in classes:
            self._in_leaf = True
        elif "extracted-folder-name" in classes:
            self._begin_capture("album")
        elif "extracted-file-name" in classes and self._in_leaf:
            self._begin_capture("file")

    def handle_endtag(self, tag: str) -> None:
        if tag != "div":
            return
        if self._capture is not None:
            text = "".join(self._buffer).strip()
            kind = self._capture
            self._capture = None
            self._buffer = []
            if kind == "album":
                self.albums.append(Album(name=text))
            elif self.albums and text:
                self.albums[-1].files.append(text)
        elif self._in_leaf:
            # The file-leaf div closes after its inner file-name div.
            self._in_leaf = False

    def _begin_capture(self, kind: str) -> None:
        self._capture = kind
        self._buffer = []

    def handle_data(self, data: str) -> None:
        if self._capture is not None:
            self._buffer.append(data)


def is_supplementary(name: str) -> bool:
    """Return True if the name is a supplementary JSON metadata file."""
    return name.lower().endswith(".json")


def parse_report(html: str) -> list[Album]:
    """Parse report HTML and return albums with media file names only.

    JSON files are removed. Duplicate names inside one album are kept once.
    Empty albums are kept, because a folder can hold only JSON metadata.
    """
    parser = _ReportParser()
    parser.feed(html)
    parser.close()

    albums: list[Album] = []
    for album in parser.albums:
        seen: set[str] = set()
        media: list[str] = []
        for name in album.files:
            if is_supplementary(name) or name in seen:
                continue
            seen.add(name)
            media.append(name)
        albums.append(Album(name=album.name, files=media))
    return albums


def parse_report_file(report_path: os.PathLike[str] | str) -> list[Album]:
    """Read a report file and return the parsed albums."""
    path = Path(report_path)
    return parse_report(path.read_text(encoding="utf-8", errors="replace"))


_ILLEGAL = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def safe_folder_name(name: str) -> str:
    """Make an album name safe to use as one folder name on Windows and POSIX."""
    cleaned = _ILLEGAL.sub("_", name).strip().rstrip(".")
    if not cleaned:
        cleaned = "_"
    if cleaned.upper() in {"CON", "PRN", "AUX", "NUL"} or re.fullmatch(
        r"(COM|LPT)[0-9]", cleaned.upper()
    ):
        cleaned = "_" + cleaned
    return cleaned


def album_json(album: Album, relative_folder: str) -> dict[str, object]:
    """Build the JSON document for one album."""
    return {
        "album": album.name,
        "folder": relative_folder,
        "media_count": len(album.files),
        "files": album.files,
    }


def save_albums(
    albums: Iterable[Album], output_dir: os.PathLike[str] | str
) -> list[Path]:
    """Write one ``album.json`` per album under ``output_dir``.

    Each album gets its own folder. When two album names map to the same
    folder name, a numeric suffix keeps them apart. Returns the paths written.
    """
    root = Path(output_dir)
    root.mkdir(parents=True, exist_ok=True)
    used: set[str] = set()
    written: list[Path] = []

    for album in albums:
        folder = safe_folder_name(album.name)
        candidate = folder
        index = 2
        while candidate.lower() in used:
            candidate = f"{folder} ({index})"
            index += 1
        used.add(candidate.lower())

        album_dir = root / candidate
        album_dir.mkdir(parents=True, exist_ok=True)
        target = album_dir / "album.json"
        target.write_text(
            json.dumps(album_json(album, candidate), ensure_ascii=False, indent=2)
            + "\n",
            encoding="utf-8",
        )
        written.append(target)
    return written
