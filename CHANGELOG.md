# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Interactive terminal UI (`takeout-album-sorter tui` and
  `takeout-album-sorter-tui`) to parse reports, organize media and revert
  actions with progress and a log.
- `textual` dependency for the terminal UI.

## [0.1.1] - 2027-01-01

### Added

- `revert` command that undoes organizer actions: it moves files back for
  `move` entries and removes album links for `hardlink` and `symlink` entries.
  It reads the state file written by `organize`.
- Organizer state file `<albums>/.organizer-state.json` that records each
  placed file with its album, mode, source path and album path.
- Moves keep the Windows creation time and the modification time, also across
  drives. File contents (EXIF data) are not changed.
- Progress output for `organize` and `revert`, with a `--silent` option.
- `--summary PATH` option to write a JSON result summary.
- `--version` option on the command line.
- `--all` option to list every missing file, error or revert entry.
- GitHub Actions workflow that runs ruff and the tests on push and pull
  request.
- Dev optional dependencies (`ruff`, `pre-commit`) in `pyproject.toml`.
- `.gitattributes` to normalize line endings.
- `AGENTS.md` with project instructions.
- Unit tests for the CLI, the ambiguous-name case, and a sample report fixture.

### Changed

- Lint and format the code with ruff. Pre-commit hooks run ruff check and
  ruff format.
- Replace hardcoded paths in docs with placeholders.

## [0.1.0] - 2027-01-01

First release.

### Added

- Report parser for the album-only Google Takeout `archive_browser.html`.
  It writes one `albums/<album folder>/album.json` per album and excludes
  supplementary `.json` metadata files.
- Organizer that matches album file names against a cleaned Takeout library
  and places the media into album folders with `move`, `hardlink` or `symlink`.
- `--dry-run` option to preview organizer actions without changing files.
- Command line interface: `python -m takeout_album_sorter parse` and
  `python -m takeout_album_sorter organize`.
- Unit tests for the parser and the organizer.
- README with the full workflow, `CHANGELOG.md`, and `pyproject.toml`.
