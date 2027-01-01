# takeout-album-sorter

A Python tool that removes duplicate media from Google Takeout photo libraries.

Google Takeout exports each album as a full copy of its media. This tool finds
the album media in a clean library and moves (or links) it into album folders,
so the library keeps only media that is not in any album.

The tool has two parts:

1. **Parser** - reads the album-only Takeout report (`archive_browser.html`),
   removes the supplementary JSON metadata, and writes one
   `albums/<album folder>/album.json` file per album.
2. **Organizer** - reads the `album.json` files, finds the media in the cleaned
   Takeout library, and places it into the album folders with **move**,
   **hardlink** or **symlink**.

The parser and organizer use only the Python standard library. The optional
terminal UI uses [Textual](https://textual.textualize.io/). Python 3.10 or
newer is required.

## Install

Install the tool globally with pip from the project folder:

```bash
pip install .
```

Install directly from GitHub with pip and git:

```bash
pip install "git+https://github.com/mian196/takeout-album-sorter.git"
```

To install a released version, add the tag:

```bash
pip install "git+https://github.com/mian196/takeout-album-sorter.git@v0.1.1"
```

This installs two commands that you can run from any folder:

- `takeout-album-sorter` - the command line interface. Check the version with
  `takeout-album-sorter --version`.
- `takeout-album-sorter-tui` - the interactive terminal UI.

For development, install in editable mode:

```bash
pip install -e ".[dev]"
```

You can also run the package with `python -m takeout_album_sorter`.

## Project layout

```
src/takeout_album_sorter/
  parser.py       parse the Takeout report into album.json files
  organizer.py    place album media with move, hardlink or symlink
  cli.py          command line interface
  tui.py          interactive terminal user interface
  __main__.py     entry point for python -m takeout_album_sorter
  __init__.py     package version
tests/            unit tests
pyproject.toml    package metadata and build configuration
CHANGELOG.md      release history
```

## Workflow

1. Request a Google Takeout export of **photos only** (yearly archives, and
   Trash if you want). Leave albums unchecked. Download the ZIP files, run
   [GPTH_Neo](https://github.com/Xentraxx/GooglePhotosTakeoutHelper_Neo), and get a
   clean library folder (for example `Google Photos`).
2. Request a second Takeout export of **albums only** with a 50 GB ZIP size.
3. Download only the report file from the album export and save it as
   `archive_browser.html`.
4. Parse the report:

   ```bash
   python -m takeout_album_sorter parse archive_browser.html albums
   ```

   This creates:

   ```
   albums/
     Case Pictures/
       album.json
     Instagram/
       album.json
     ...
   ```

   Each `album.json` looks like this:

   ```json
   {
     "album": "Case Pictures",
     "folder": "Case Pictures",
     "media_count": 69,
     "files": ["IMG_1930.HEIC", "IMG_1931.HEIC"]
   }
   ```

   All `.json` files in the report are skipped. Album names that contain
   characters not allowed in folder names get `_` instead of the character.

5. Organize the clean library. First look at the plan with `--dry-run`:

   ```bash
   python -m takeout_album_sorter organize "path/to/Google Photos" albums --mode move --dry-run
   ```

   Then run it for real:

   ```bash
   python -m takeout_album_sorter organize "path/to/Google Photos" albums --mode move
   ```

   Useful options for `organize` and `revert`:

   | Option | Result |
   | --- | --- |
   | `--dry-run` | Show what would happen without changing any file. |
   | `--silent` | Do not show progress lines. |
   | `--all` | List every missing file, error or revert entry instead of the first 20. |
   | `--summary PATH` | Write the result summary to a JSON file. |

   Modes:

   | Mode | Result |
   | --- | --- |
   | `move` (default) | Moves album media out of the library into its album folder. No duplicate data. |
   | `hardlink` | Adds a hard link in the album folder. Same disk space, library keeps the file. |
   | `symlink` | Adds a symbolic link in the album folder. On Windows, enable Developer Mode or run as admin. |

## Terminal UI

Start the interactive terminal UI from any folder:

```bash
takeout-album-sorter-tui
# or
takeout-album-sorter tui
```

Enter the report file, library folder and albums folder. Select the mode
(`move`, `hardlink` or `symlink`), then press a button: Parse report,
Organize dry-run, Organize, Revert dry-run, or Revert. Progress and results
show in the progress bar, the status line and the log. Press `Ctrl+Q` to quit.

## Revert

`organize` records every action in `<albums>/.organizer-state.json`. To undo:

```bash
python -m takeout_album_sorter revert albums --dry-run
python -m takeout_album_sorter revert albums
```

- `move` entries are moved back to their original library path.
- `symlink` and `hardlink` entries are removed from the album folder. The
  library file stays. If a library file is missing, a hard link is moved back
  instead so no data is lost.
- Files that were already in an album folder are not recorded and are not
  changed by revert.
- If the original library path already has a file, revert skips that entry and
  reports an error. It does not overwrite.

## Timestamps and EXIF

Moves keep file times. On the same drive, files are renamed, so Windows keeps
the creation time and the modification time. Across drives, files are copied
byte for byte and the creation time and modification time are restored before
the source is removed. File contents, including EXIF metadata, are never
changed.

## Behavior details

- Media is matched by file name, ignoring case. The organizer searches the
  whole source folder tree.
- If a file is already in the album folder, it is skipped. Running the command
  again is safe.
- Files listed in the report but not yet in the library are shown as
  "Not found". This is normal while a download is still in progress.
- In `move` mode, a media file that belongs to two albums goes to one album
  only. Use `hardlink` or `symlink` if you want it visible in both.

## Development

Install the package in editable mode with the dev tools, then run the tests:

```bash
pip install -e ".[dev]"
python -m unittest discover -v
```

Without installing, run the tests with:

```bash
PYTHONPATH=src python -m unittest discover -v
```

Lint and format with [ruff](https://docs.astral.sh/ruff/):

```bash
ruff check .
ruff format .
```

### Pre-commit hooks

The repo has `.pre-commit-config.yaml`, which runs ruff check and ruff format
before each commit. Install the hooks once:

```bash
pip install -e ".[dev]"
pre-commit install
```

Run the hooks on all files at any time:

```bash
pre-commit run --all-files
```
