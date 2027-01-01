import json
import tempfile
import unittest
from pathlib import Path

from takeout_album_sorter.parser import (
    Album,
    parse_report,
    safe_folder_name,
    save_albums,
)

FIXTURE = Path(__file__).parent / "fixtures" / "archive_browser.html"
SAMPLE = FIXTURE.read_text(encoding="utf-8")


class ParserTests(unittest.TestCase):
    def test_parses_albums_and_excludes_json(self):
        albums = parse_report(SAMPLE)
        self.assertEqual(len(albums), 2)
        self.assertEqual(albums[0].name, "Trip & Fun")
        self.assertEqual(albums[0].files, ["IMG_1.HEIC", "movie.MOV"])
        self.assertEqual(albums[1].name, "Only JSON")
        self.assertEqual(albums[1].files, [])

    def test_parses_sample_fixture_file(self):
        from takeout_album_sorter.parser import parse_report_file

        albums = parse_report_file(FIXTURE)
        self.assertEqual([a.name for a in albums], ["Trip & Fun", "Only JSON"])
        self.assertEqual(albums[0].files, ["IMG_1.HEIC", "movie.MOV"])

    def test_safe_folder_name(self):
        self.assertEqual(safe_folder_name("A/B:C?D"), "A_B_C_D")
        self.assertEqual(safe_folder_name("CON"), "_CON")
        self.assertEqual(safe_folder_name("  name.  "), "name")

    def test_save_albums_writes_one_json_per_album(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            written = save_albums(
                [Album("A/B", ["x.jpg"]), Album("A:B", ["y.jpg"])], root
            )
            self.assertEqual(len(written), 2)
            first = json.loads(
                (root / "A_B" / "album.json").read_text(encoding="utf-8")
            )
            self.assertEqual(first["album"], "A/B")
            self.assertEqual(first["folder"], "A_B")
            self.assertEqual(first["files"], ["x.jpg"])
            self.assertEqual(first["media_count"], 1)
            second = json.loads(
                (root / "A_B (2)" / "album.json").read_text(encoding="utf-8")
            )
            self.assertEqual(second["album"], "A:B")
            self.assertEqual(second["folder"], "A_B (2)")


if __name__ == "__main__":
    unittest.main()
