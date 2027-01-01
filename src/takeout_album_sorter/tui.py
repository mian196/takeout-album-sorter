"""Interactive terminal user interface for takeout-album-sorter.

Run it with ``takeout-album-sorter tui``, ``takeout-album-sorter-tui``, or
``python -m takeout_album_sorter tui``. The TUI uses the same parser,
organizer and revert functions as the command line interface.
"""

from __future__ import annotations

from textual.app import App, ComposeResult
from textual.containers import Horizontal, VerticalScroll
from textual.widgets import (
    Button,
    Footer,
    Header,
    Input,
    Label,
    ProgressBar,
    RichLog,
    Select,
    Static,
)

from .organizer import MODES, organize, revert
from .parser import parse_report_file, save_albums

MODES_HELP = (
    "move: move media into album folders | "
    "hardlink: add hard links | "
    "symlink: add symbolic links"
)


class SorterApp(App[None]):
    """Terminal UI with path inputs, actions, progress and a log."""

    TITLE = "takeout-album-sorter"
    SUB_TITLE = "Google Takeout album sorter"
    CSS = """
    #form {
        padding: 0 2;
        height: auto;
    }
    .field-label {
        margin-top: 1;
        color: $text-muted;
    }
    #buttons {
        height: auto;
        margin-top: 1;
    }
    #buttons Button {
        margin-right: 1;
    }
    #progress {
        margin-top: 1;
    }
    #status {
        margin-top: 0;
        color: $text-muted;
    }
    #log {
        height: 1fr;
        margin: 1 2 0 2;
        border: solid $primary;
    }
    """

    def __init__(self) -> None:
        super().__init__()
        self._busy = False

    def compose(self) -> ComposeResult:
        yield Header()
        with VerticalScroll(id="form"):
            yield Label("Report file (archive_browser.html)", classes="field-label")
            yield Input(placeholder="path/to/archive_browser.html", id="report")
            yield Label("Library folder (e.g. Google Photos)", classes="field-label")
            yield Input(placeholder="path/to/Google Photos", id="library")
            yield Label("Albums folder", classes="field-label")
            yield Input(placeholder="path/to/albums", id="albums")
            yield Label(f"Mode: {MODES_HELP}", classes="field-label")
            yield Select(
                [(mode, mode) for mode in MODES],
                value="move",
                allow_blank=False,
                id="mode",
            )
            with Horizontal(id="buttons"):
                yield Button("Parse report", id="parse")
                yield Button("Organize dry-run", id="organize-dry")
                yield Button("Organize", id="organize", variant="primary")
                yield Button("Revert dry-run", id="revert-dry")
                yield Button("Revert", id="revert", variant="warning")
                yield Button("Clear log", id="clear")
            yield ProgressBar(id="progress", total=100, show_eta=False)
            yield Static("Ready.", id="status")
        yield RichLog(id="log", wrap=True, markup=False)
        yield Footer()

    # --- helpers (main thread) --------------------------------------------

    def _log(self, message: str) -> None:
        self.query_one("#log", RichLog).write(message)

    def _set_status(self, message: str) -> None:
        self.query_one("#status", Static).update(message)

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        for button in self.query("#buttons Button"):
            button.disabled = busy
        self.query_one("#clear", Button).disabled = False

    def _on_progress(self, done: int, total: int, label: str) -> None:
        bar = self.query_one("#progress", ProgressBar)
        bar.update(total=max(total, 1), progress=done)
        self._set_status(f"[{done}/{total}] {label}")

    def _reset_progress(self) -> None:
        bar = self.query_one("#progress", ProgressBar)
        bar.update(total=100, progress=0)

    def _input_value(self, widget_id: str) -> str:
        return self.query_one(f"#{widget_id}", Input).value.strip()

    # --- actions -----------------------------------------------------------

    def on_button_pressed(self, event: Button.Pressed) -> None:
        action = event.button.id or ""
        if action == "clear":
            self.query_one("#log", RichLog).clear()
            self._set_status("Log cleared.")
            return
        if self._busy:
            return
        if not self._validate(action):
            return
        # Read widget values on the main thread, then hand them to the worker.
        report = self._input_value("report")
        library = self._input_value("library")
        albums = self._input_value("albums")
        mode_value = self.query_one("#mode", Select).value
        mode = str(mode_value) if mode_value else "move"
        self._set_busy(True)
        self._reset_progress()
        self.run_worker(
            lambda: self._run_action(action, report, library, albums, mode),
            thread=True,
            exclusive=True,
        )

    def _validate(self, action: str) -> bool:
        report = self._input_value("report")
        library = self._input_value("library")
        albums = self._input_value("albums")
        if action == "parse" and (not report or not albums):
            self._log("ERROR: Enter the report file and the albums folder.")
            return False
        if action.startswith("organize") and (not library or not albums):
            self._log("ERROR: Enter the library folder and the albums folder.")
            return False
        if action.startswith("revert") and not albums:
            self._log("ERROR: Enter the albums folder.")
            return False
        return True

    def _progress_fn(self, done: int, total: int, label: str) -> None:
        self.call_from_thread(self._on_progress, done, total, label)

    def _run_action(
        self,
        action: str,
        report: str,
        library: str,
        albums: str,
        mode: str,
    ) -> None:
        """Run one action in a worker thread and log the result."""
        summary = "Finished."
        try:
            if action == "parse":
                parsed = parse_report_file(report)
                written = save_albums(parsed, albums)
                media = sum(len(album.files) for album in parsed)
                self.call_from_thread(
                    self._log,
                    f"Parsed {len(parsed)} albums, {media} media files.",
                )
                for path in written:
                    self.call_from_thread(self._log, f"  wrote {path}")
                summary = f"Parsed {len(parsed)} albums ({media} media files)."
            elif action in ("organize", "organize-dry"):
                dry_run = action.endswith("-dry")
                result = organize(
                    library,
                    albums,
                    mode=mode,
                    dry_run=dry_run,
                    progress=self._progress_fn,
                )
                prefix = "Would place" if dry_run else "Placed"
                lines = [
                    f"{prefix} {result.done} files ({result.mode}).",
                    f"Already in album folder: {result.already_present}",
                ]
                if result.missing:
                    lines.append(f"Not found in library: {len(result.missing)}")
                    lines.extend(f"  {album}/{name}" for album, name in result.missing)
                if result.errors:
                    lines.append(f"Errors: {len(result.errors)}")
                    lines.extend(
                        f"  {name}: {message}" for name, message in result.errors
                    )
                for line in lines:
                    self.call_from_thread(self._log, line)
                summary = f"{prefix} {result.done} files ({result.mode})."
            elif action in ("revert", "revert-dry"):
                dry_run = action.endswith("-dry")
                result = revert(albums, dry_run=dry_run, progress=self._progress_fn)
                prefix = "Would" if dry_run else ""
                lines = [
                    f"{prefix} move back {result.restored} files.".strip(),
                    f"{prefix} remove {result.removed} links.".strip(),
                ]
                if result.missing:
                    lines.append(f"Already gone: {len(result.missing)}")
                    lines.extend(f"  {path}" for path in result.missing)
                if result.errors:
                    lines.append(f"Errors: {len(result.errors)}")
                    lines.extend(
                        f"  {name}: {message}" for name, message in result.errors
                    )
                for line in lines:
                    self.call_from_thread(self._log, line)
                summary = (
                    f"{prefix} move back {result.restored} files, "
                    f"{prefix} remove {result.removed} links.".strip()
                )
            else:
                summary = f"ERROR: Unknown action: {action}"
                self.call_from_thread(self._log, summary)
        except (OSError, ValueError) as exc:
            summary = f"ERROR: {exc}"
            self.call_from_thread(self._log, summary)
        finally:
            self.call_from_thread(self._set_status, summary)
            self.call_from_thread(self._set_busy, False)


def run_tui() -> int:
    """Start the TUI and return when the user quits."""
    SorterApp().run()
    return 0


def main() -> int:
    """Entry point for the ``takeout-album-sorter-tui`` script."""
    return run_tui()


if __name__ == "__main__":
    raise SystemExit(main())
