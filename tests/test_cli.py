import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from takeout_album_sorter import __version__
from takeout_album_sorter.cli import main

FIXTURE = Path(__file__).parent / "fixtures" / "archive_browser.html"


def run_cli(*argv: str) -> tuple[int, str, str]:
    out = io.StringIO()
    err = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.library = self.root / "library"
        (self.library / "Photos from 2024").mkdir(parents=True)
        (self.library / "Photos from 2024" / "IMG_1.HEIC").write_bytes(b"one")
        (self.library / "Photos from 2024" / "movie.MOV").write_bytes(b"two")
        self.albums = self.root / "albums"
        code, _out, _err = run_cli("parse", str(FIXTURE), str(self.albums))
        self.assertEqual(code, 0)

    def tearDown(self):
        self._tmp.cleanup()

    def test_version(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as ctx:
            main(["--version"])
        self.assertEqual(ctx.exception.code, 0)
        self.assertEqual(out.getvalue().strip(), f"takeout-album-sorter {__version__}")

    def test_parse_writes_album_json(self):
        first = json.loads(
            (self.albums / "Trip & Fun" / "album.json").read_text(encoding="utf-8")
        )
        self.assertEqual(first["files"], ["IMG_1.HEIC", "movie.MOV"])

    def test_organize_dry_run_summary_and_silent(self):
        summary = self.root / "out" / "summary.json"
        code, out, err = run_cli(
            "organize",
            str(self.library),
            str(self.albums),
            "--dry-run",
            "--silent",
            "--summary",
            str(summary),
        )
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertIn("Would place 2 files", out)
        self.assertTrue((self.library / "Photos from 2024" / "IMG_1.HEIC").exists())
        data = json.loads(summary.read_text(encoding="utf-8"))
        self.assertEqual(data["command"], "organize")
        self.assertTrue(data["dry_run"])
        self.assertEqual(data["done"], 2)

    def test_organize_shows_progress_unless_silent(self):
        code, _out, err = run_cli(
            "organize", str(self.library), str(self.albums), "--dry-run"
        )
        self.assertEqual(code, 0)
        self.assertIn("[2/2]", err)

    def test_organize_all_lists_every_missing_file(self):
        files = [f"missing_{i}.jpg" for i in range(25)]
        album_dir = self.albums / "Many"
        album_dir.mkdir(parents=True)
        (album_dir / "album.json").write_text(
            json.dumps({"album": "Many", "folder": "Many", "files": files}),
            encoding="utf-8",
        )
        _code, out, _err = run_cli(
            "organize", str(self.library), str(self.albums), "--dry-run", "--silent"
        )
        self.assertIn("and 5 more (use --all to show all)", out)
        _code, out, _err = run_cli(
            "organize",
            str(self.library),
            str(self.albums),
            "--dry-run",
            "--silent",
            "--all",
        )
        self.assertIn("missing_24.jpg", out)
        self.assertNotIn("more (use --all", out)

    def test_organize_and_revert_with_summary(self):
        code, out, _err = run_cli(
            "organize", str(self.library), str(self.albums), "--silent"
        )
        self.assertEqual(code, 0)
        self.assertIn("Placed 2 files", out)
        summary = self.root / "revert.json"
        code, out, _err = run_cli(
            "revert", str(self.albums), "--silent", "--summary", str(summary)
        )
        self.assertEqual(code, 0)
        self.assertIn("move back 2 files", out)
        data = json.loads(summary.read_text(encoding="utf-8"))
        self.assertEqual(data["command"], "revert")
        self.assertEqual(data["restored"], 2)
        self.assertTrue((self.library / "Photos from 2024" / "IMG_1.HEIC").exists())


if __name__ == "__main__":
    unittest.main()
