"""Move album media out of a cleaned Takeout library into album folders.

The organizer reads the ``album.json`` files written by the parser. For each
album it finds the listed media files in the source library and links or moves
them into ``<albums_dir>/<album folder>/<file name>``.

Three modes are supported:

* ``symlink``  - make a symbolic link; the library keeps the file.
* ``hardlink`` - make a hard link; same space on disk, library keeps the file.
* ``move``     - move the file; the library no longer holds the album media.
"""

from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path


MODES = ("symlink", "hardlink", "move")


@dataclass
class AlbumManifest:
    """One album loaded from an ``album.json`` file."""

    album: str
    folder: str
    files: list[str]
    path: Path


@dataclass
class OrganizeResult:
    """What the organizer did, or would do in dry-run mode."""

    mode: str
    done: int = 0
    already_present: int = 0
    missing: list[tuple[str, str]] = field(default_factory=list)
    errors: list[tuple[str, str]] = field(default_factory=list)


def load_albums(albums_dir: os.PathLike[str] | str) -> list[AlbumManifest]:
    """Load every ``album.json`` under ``albums_dir``, sorted by album name."""
    root = Path(albums_dir)
    manifests: list[AlbumManifest] = []
    if not root.is_dir():
        raise FileNotFoundError(f"Albums folder not found: {root}")

    for album_json in sorted(root.glob("*/album.json")):
        data = json.loads(album_json.read_text(encoding="utf-8"))
        album = str(data.get("album") or album_json.parent.name)
        folder = str(data.get("folder") or album_json.parent.name)
        files = [str(name) for name in data.get("files", [])]
        manifests.append(
            AlbumManifest(album=album, folder=folder, files=files, path=album_json)
        )
    manifests.sort(key=lambda m: m.album.lower())
    return manifests


def index_source(source_dir: os.PathLike[str] | str) -> dict[str, list[Path]]:
    """Map file names to paths in the source library (case-insensitive)."""
    index: dict[str, list[Path]] = {}
    for dirpath, _dirnames, filenames in os.walk(source_dir):
        for name in filenames:
            index.setdefault(name.lower(), []).append(Path(dirpath) / name)
    for paths in index.values():
        paths.sort()
    return index


def _place(src: Path, dest: Path, mode: str) -> None:
    """Create dest from src using the requested mode."""
    if mode == "move":
        shutil.move(str(src), str(dest))
    elif mode == "hardlink":
        os.link(src, dest)
    elif mode == "symlink":
        os.symlink(os.path.abspath(src), dest)
    else:
        raise ValueError(f"Unknown mode: {mode}")


def organize(
    source_dir: os.PathLike[str] | str,
    albums_dir: os.PathLike[str] | str,
    mode: str = "move",
    dry_run: bool = False,
) -> OrganizeResult:
    """Place album media from ``source_dir`` into the album folders.

    Files already present in the album folder are left alone. Files that are
    not in the source library are reported as missing. In ``move`` mode the
    caller must not expect the source file to stay in the library.
    """
    if mode not in MODES:
        raise ValueError(f"Mode must be one of {', '.join(MODES)}, got: {mode}")

    source = Path(source_dir)
    albums_root = Path(albums_dir)
    if not source.is_dir():
        raise FileNotFoundError(f"Source folder not found: {source}")

    albums = load_albums(albums_root)
    index = index_source(source)
    albums_root_resolved = albums_root.resolve()
    result = OrganizeResult(mode=mode)

    for album in albums:
        dest_dir = albums_root / album.folder
        for name in album.files:
            if Path(name).name != name:
                result.errors.append((name, "file name contains a path separator"))
                continue
            dest = dest_dir / name
            if dest.exists() or dest.is_symlink():
                result.already_present += 1
                continue
            candidates = index.get(name.lower(), [])
            # Never take a file that is already inside the albums folder.
            candidates = [
                p for p in candidates if albums_root_resolved not in p.resolve().parents
            ]
            if not candidates:
                result.missing.append((album.album, name))
                continue
            src = candidates[0]
            if dry_run:
                result.done += 1
                continue
            try:
                if not dest_dir.exists():
                    dest_dir.mkdir(parents=True, exist_ok=True)
                _place(src, dest, mode)
                result.done += 1
                if mode == "move":
                    index[name.lower()].remove(src)
            except OSError as exc:
                hint = ""
                if mode == "symlink" and os.name == "nt":
                    hint = " (on Windows, enable Developer Mode or run as admin for symlinks)"
                result.errors.append((name, f"{exc}{hint}"))
    return result
