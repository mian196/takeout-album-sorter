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

SAMPLE = """<!DOCTYPE html><html><head><style>
.extracted-list .extracted-file-name { padding-left: 40px; }
</style></head><body>
<div class="extracted-list">
<div class="table-row"><button class="extracted-folder">
<svg><path d="M0 0h24v24H0z"></path></svg>
<div class="extracted-folder-name">Trip &amp; Fun</div></button>
<div class="extracted-child extracted-file-name"><div class="file-leaf"><div class="extracted-file-name"> IMG_1.HEIC</div></div></div>
<div class="extracted-child extracted-file-name"><div class="file-leaf"><div class="extracted-file-name"> IMG_1.HEIC.supplemental-metadata.json</div></div></div>
<div class="extracted-child extracted-file-name"><div class="file-leaf"><div class="extracted-file-name"> IMG_1.HEIC</div></div></div>
<div class="extracted-child extracted-file-name"><div class="file-leaf"><div class="extracted-file-name"> movie.MOV</div></div></div>
<div class="extracted-child extracted-file-name"><div class="file-leaf"><div class="extracted-file-name"> metadata.json</div></div></div>
</div>
<div class="table-row"><button class="extracted-folder">
<div class="extracted-folder-name">Only JSON</div></button>
<div class="extracted-child extracted-file-name"><div class="file-leaf"><div class="extracted-file-name"> metadata.json</div></div></div>
</div>
</div></body></html>
"""


class ParserTests(unittest.TestCase):
    def test_parses_albums_and_excludes_json(self):
        albums = parse_report(SAMPLE)
        self.assertEqual(len(albums), 2)
        self.assertEqual(albums[0].name, "Trip & Fun")
        self.assertEqual(albums[0].files, ["IMG_1.HEIC", "movie.MOV"])
        self.assertEqual(albums[1].name, "Only JSON")
        self.assertEqual(albums[1].files, [])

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
