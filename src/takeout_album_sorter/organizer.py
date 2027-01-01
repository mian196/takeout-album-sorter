"""Move album media out of a cleaned Takeout library into album folders.

The organizer reads the ``album.json`` files written by the parser. For each
album it finds the listed media files in the source library and links or moves
them into ``<albums_dir>/<album folder>/<file name>``.

Three modes are supported:

* ``symlink``  - make a symbolic link; the library keeps the file.
* ``hardlink`` - make a hard link; same space on disk, library keeps the file.
* ``move``     - move the file; the library no longer holds the album media.

Every action is recorded in ``<albums_dir>/.organizer-state.json`` so that
``revert`` can undo it. Moves keep file times: Windows creation time and the
modification time stay the same, and file bytes (EXIF data) are never changed.
"""

from __future__ import annotations

import errno
import json
import os
import shutil
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

ProgressFn = Callable[[int, int, str], None]

MODES = ("symlink", "hardlink", "move")
STATE_FILENAME = ".organizer-state.json"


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


@dataclass
class RevertResult:
    """What the revert did, or would do in dry-run mode."""

    restored: int = 0  # moved back to the original library path
    removed: int = 0  # links discarded
    missing: list[str] = field(default_factory=list)
    errors: list[tuple[str, str]] = field(default_factory=list)


# --- time-preserving moves -------------------------------------------------


def _set_windows_creation_time(path: Path, creation_ns: int) -> None:
    """Set the Windows creation time of ``path`` (no-op on other systems)."""
    if sys.platform != "win32":
        return
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    create_file = kernel32.CreateFileW
    create_file.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    create_file.restype = wintypes.HANDLE
    set_file_time = kernel32.SetFileTime
    set_file_time.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
    ]
    set_file_time.restype = wintypes.BOOL
    close_handle = kernel32.CloseHandle
    close_handle.argtypes = [wintypes.HANDLE]
    close_handle.restype = wintypes.BOOL

    FILE_WRITE_ATTRIBUTES = 0x0100
    FILE_SHARE_READ_WRITE_DELETE = 0x07
    OPEN_EXISTING = 3
    FILE_ATTRIBUTE_NORMAL = 0x80
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

    handle = create_file(
        str(path),
        FILE_WRITE_ATTRIBUTES,
        FILE_SHARE_READ_WRITE_DELETE,
        None,
        OPEN_EXISTING,
        FILE_ATTRIBUTE_NORMAL,
        None,
    )
    if handle == INVALID_HANDLE_VALUE:
        return
    try:
        # FILETIME counts 100 ns units since 1601-01-01.
        filetime = creation_ns // 100 + 116444736000000000
        ft = wintypes.FILETIME(filetime & 0xFFFFFFFF, (filetime >> 32) & 0xFFFFFFFF)
        set_file_time(handle, ctypes.byref(ft), None, None)
    finally:
        close_handle(handle)


def _creation_time_ns(path: Path) -> int | None:
    """Return the creation time in ns, or None when not available."""
    stat = path.stat()
    birthtime = getattr(stat, "st_birthtime", None)
    if birthtime is not None:
        return int(birthtime * 1_000_000_000)
    if sys.platform == "win32":
        return stat.st_ctime_ns
    return None


def move_preserve_times(src: Path, dest: Path) -> None:
    """Move a file and keep its timestamps, including Windows creation time.

    On the same volume this is a rename, so Windows keeps every timestamp.
    Across volumes the file is copied byte for byte, its modification time
    and creation time are restored, and then the source is removed. File
    contents (such as EXIF metadata) are never changed.
    """
    creation_ns = _creation_time_ns(src)
    try:
        src.rename(dest)
        return
    except OSError as exc:
        if exc.errno != errno.EXDEV:
            raise
    # Different volume: copy, restore times, then delete the source.
    shutil.copy2(src, dest)
    if creation_ns is not None and sys.platform == "win32":
        _set_windows_creation_time(dest, creation_ns)
    src.unlink()


# --- album manifests -------------------------------------------------------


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


# --- state file ------------------------------------------------------------


def state_path(albums_dir: os.PathLike[str] | str) -> Path:
    """Path of the organizer state file."""
    return Path(albums_dir) / STATE_FILENAME


def _load_state(root: Path) -> list[dict[str, str]]:
    path = root / STATE_FILENAME
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return [dict(op) for op in data.get("operations", [])]


def _save_state(root: Path, operations: list[dict[str, str]]) -> None:
    path = root / STATE_FILENAME
    if not operations:
        if path.exists():
            path.unlink()
        return
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(
        json.dumps(
            {"version": 1, "operations": operations}, ensure_ascii=False, indent=2
        )
        + "\n",
        encoding="utf-8",
    )
    tmp.replace(path)


# --- organize --------------------------------------------------------------


def _place(src: Path, dest: Path, mode: str) -> None:
    """Create dest from src using the requested mode."""
    if mode == "move":
        move_preserve_times(src, dest)
    elif mode == "hardlink":
        os.link(src, dest)
    elif mode == "symlink":
        dest.symlink_to(src.resolve())
    else:
        raise ValueError(f"Unknown mode: {mode}")


def organize(
    source_dir: os.PathLike[str] | str,
    albums_dir: os.PathLike[str] | str,
    mode: str = "move",
    dry_run: bool = False,
    progress: ProgressFn | None = None,
) -> OrganizeResult:
    """Place album media from ``source_dir`` into the album folders.

    Files already present in the album folder are left alone. Files that are
    not in the source library are reported as missing. In ``move`` mode the
    caller must not expect the source file to stay in the library.

    Each placed file is recorded in the state file so ``revert`` can undo it.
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
    operations = _load_state(albums_root)
    total = sum(len(album.files) for album in albums)
    processed = 0

    for album in albums:
        dest_dir = albums_root / album.folder
        for name in album.files:
            processed += 1
            if progress is not None:
                progress(processed, total, f"{album.album}/{name}")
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
                # Use absolute paths without resolving links, so a symlink
                # entry keeps its own path and not its target.
                operations.append(
                    {
                        "album": album.album,
                        "mode": mode,
                        "source": str(src.absolute()),
                        "dest": str(dest.absolute()),
                    }
                )
                _save_state(albums_root, operations)
                if mode == "move":
                    index[name.lower()].remove(src)
            except OSError as exc:
                hint = ""
                if mode == "symlink" and os.name == "nt":
                    hint = (
                        " (on Windows, enable Developer Mode or run as admin"
                        " for symlinks)"
                    )
                result.errors.append((name, f"{exc}{hint}"))
    return result


# --- revert ----------------------------------------------------------------


def revert(
    albums_dir: os.PathLike[str] | str,
    dry_run: bool = False,
    progress: ProgressFn | None = None,
) -> RevertResult:
    """Undo the recorded organize actions, newest first.

    * ``move`` actions move the file back to its original library path.
    * ``hardlink`` and ``symlink`` actions discard the album entry and keep
      the library file. If the library file is gone, a hard link is moved
      back instead, so no data is lost.

    Timestamps (including Windows creation time) are kept on moves.
    """
    root = Path(albums_dir)
    if not root.is_dir():
        raise FileNotFoundError(f"Albums folder not found: {root}")

    operations = _load_state(root)
    result = RevertResult()
    remaining: list[dict[str, str]] = []
    total = len(operations)

    for position, op in enumerate(reversed(operations), start=1):
        if progress is not None:
            progress(position, total, Path(op["dest"]).name)
        mode = op.get("mode")
        src = Path(op["source"])
        dest = Path(op["dest"])
        try:
            if mode == "move":
                if not dest.exists() and not dest.is_symlink():
                    result.missing.append(str(dest))
                elif src.exists():
                    result.errors.append(
                        (str(dest), f"original path already exists: {src}")
                    )
                    remaining.append(op)
                elif dry_run:
                    result.restored += 1
                else:
                    src.parent.mkdir(parents=True, exist_ok=True)
                    move_preserve_times(dest, src)
                    result.restored += 1
            elif mode == "symlink":
                if dest.is_symlink():
                    if not dry_run:
                        dest.unlink()
                    result.removed += 1
                elif dest.exists():
                    result.errors.append((str(dest), "album entry is not a symlink"))
                    remaining.append(op)
                else:
                    result.missing.append(str(dest))
            elif mode == "hardlink":
                if not dest.exists():
                    result.missing.append(str(dest))
                elif not src.exists():
                    # Library copy is gone; move the album file back.
                    if dry_run:
                        result.restored += 1
                    else:
                        src.parent.mkdir(parents=True, exist_ok=True)
                        move_preserve_times(dest, src)
                        result.restored += 1
                elif src.samefile(dest):
                    if not dry_run:
                        dest.unlink()
                    result.removed += 1
                else:
                    result.errors.append(
                        (
                            str(dest),
                            "album entry is not a hard link to the library file",
                        )
                    )
                    remaining.append(op)
            else:
                result.errors.append((str(dest), f"unknown recorded mode: {mode}"))
                remaining.append(op)
        except OSError as exc:
            result.errors.append((str(dest), str(exc)))
            remaining.append(op)

    if not dry_run:
        remaining.reverse()
        _save_state(root, remaining)
    return result
