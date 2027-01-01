# AGENTS.md

Instructions for AI agents and contributors working on this repository.

## Project

`takeout-album-sorter` is a Python tool that removes duplicate media from
Google Takeout photo libraries.

- The parser reads the album-only Takeout report (`archive_browser.html`),
  removes supplementary `.json` metadata, and writes one
  `albums/<album folder>/album.json` per album.
- The organizer matches album file names against a cleaned Takeout library
  (for example a GPTH output folder) and places the media into album folders.
  Modes: `move`, `hardlink`, `symlink`.
- The revert command undoes organizer actions from the state file
  `<albums>/.organizer-state.json`.

No third-party runtime dependencies. Python 3.10 or newer.

## Layout

```
src/takeout_album_sorter/
  parser.py       report parsing and album.json output
  organizer.py    organize, revert, state file, time-preserving moves
  cli.py          argparse command line interface
  tui.py          Textual terminal user interface
  __main__.py     entry point for python -m takeout_album_sorter
  __init__.py     package version
tests/            unittest tests
ruff.toml         ruff lint and format config
.pre-commit-config.yaml  ruff hooks
pyproject.toml    package metadata, src layout discovery
CHANGELOG.md      release history (Keep a Changelog format)
```

## Commands

```bash
pip install -e .                       # install package and CLI
ruff check .                           # lint
ruff format .                          # format
pre-commit run --all-files             # run hooks
python -m unittest discover -v         # run tests
```

Run the parser:

```bash
python -m takeout_album_sorter parse archive_browser.html albums
```

Run the organizer:

```bash
python -m takeout_album_sorter organize "Google Photos" albums --mode move --dry-run
python -m takeout_album_sorter organize "Google Photos" albums --mode move
```

Run revert:

```bash
python -m takeout_album_sorter revert albums --dry-run
python -m takeout_album_sorter revert albums
```

Run the terminal UI:

```bash
takeout-album-sorter tui
takeout-album-sorter-tui
```

## Rules from the user

- Add and update tests when logic changes. Keep all tests passing.
- Run `ruff format .` and `ruff check .` before finishing. The pre-commit
  hooks run ruff check and ruff format.
- Update `README.md` and `CHANGELOG.md` for every user-visible change.
  Put unreleased changes under `## [Unreleased]` in `CHANGELOG.md`.
- Commit each logical change as its own commit. Write short, clear commit
  messages that say why.
- Commit as the repository user. Do not add a co-author or AI attribution to
  commits.
- Do not push. Only push when the user asks.
- Only commit when the user asks, or when the current request includes it.
- Never edit, delete, or move media in the user's Takeout folders unless the
  user asks for it. Dry-run first when working with real libraries.
- Keep the package in the `src/` layout. Do not add random top-level folders.
- Keep the parser and organizer on the Python standard library. The TUI uses
  Textual. Use `unittest` for tests.
- Preserve timestamps when moving files: Windows creation time and the
  modification time must stay the same. Never change file contents (EXIF).
- Keep code, docs, and CLI output in simple English.

## Data and formats

- Do not hardcode paths in code, docs, scripts, or tests. Pass paths as
  arguments or use placeholders such as `<takeout>/archive_browser.html` and
  `<library>/Google Photos`.
- Ask the user for the report file and library folder paths when a task needs
  real data. Read them only. Never modify the user's Takeout files.
- Report HTML lists each album in an `extracted-folder-name` div. File names
  are in `extracted-file-name` divs inside `file-leaf` divs. Remove all
  `.json` entries.
- `album.json` fields: `album`, `folder`, `media_count`, `files`.
- State file fields per operation: `album`, `mode`, `source`, `dest`.
  Store absolute paths without resolving symlinks.

## Versioning

- Current release: `0.1.0`, tag `v0.1`.
- Update the version in `pyproject.toml` and
  `src/takeout_album_sorter/__init__.py` together, update `CHANGELOG.md`,
  commit, and add an annotated tag when the user asks for a release.
