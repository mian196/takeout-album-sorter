# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- `revert` command that undoes organizer actions: it moves files back for
  `move` entries and removes album links for `hardlink` and `symlink` entries.
  It reads the state file written by `organize`.
- Organizer state file `<albums>/.organizer-state.json` that records each
  placed file with its album, mode, source path and album path.
- Moves keep the Windows creation time and the modification time, also across
  drives. File contents (EXIF data) are not changed.
- Unit tests for revert and for timestamp preservation.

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
