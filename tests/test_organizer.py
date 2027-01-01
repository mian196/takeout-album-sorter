import json
import os
import tempfile
import unittest
from pathlib import Path

from takeout_album_sorter.organizer import organize


def make_album(root: Path, album: str, folder: str, files: list[str]) -> None:
    album_dir = root / folder
    album_dir.mkdir(parents=True, exist_ok=True)
    (album_dir / "album.json").write_text(
        json.dumps({"album": album, "folder": folder, "files": files}),
        encoding="utf-8",
    )


class OrganizerTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.source = self.root / "library"
        (self.source / "Photos from 2024").mkdir(parents=True)
        (self.source / "Photos from 2024" / "IMG_1.HEIC").write_bytes(b"one")
        (self.source / "Photos from 2024" / "IMG_2.MOV").write_bytes(b"two")
        (self.source / "Photos from 2024" / "not_in_album.jpg").write_bytes(b"keep")
        self.albums = self.root / "albums"
        make_album(self.albums, "Trip", "Trip", ["IMG_1.HEIC", "IMG_2.MOV", "gone.jpg"])

    def tearDown(self):
        self._tmp.cleanup()

    def test_move_places_media_and_keeps_other_files(self):
        result = organize(self.source, self.albums, mode="move")
        self.assertEqual(result.done, 2)
        self.assertEqual(len(result.missing), 1)
        self.assertFalse((self.source / "Photos from 2024" / "IMG_1.HEIC").exists())
        self.assertTrue((self.albums / "Trip" / "IMG_1.HEIC").exists())
        self.assertTrue((self.source / "Photos from 2024" / "not_in_album.jpg").exists())

    def test_hardlink_keeps_source(self):
        result = organize(self.source, self.albums, mode="hardlink")
        self.assertEqual(result.done, 2)
        src = self.source / "Photos from 2024" / "IMG_1.HEIC"
        dest = self.albums / "Trip" / "IMG_1.HEIC"
        self.assertTrue(src.exists())
        self.assertTrue(dest.exists())
        self.assertEqual(os.stat(src).st_ino, os.stat(dest).st_ino)

    def test_symlink_keeps_source(self):
        try:
            with tempfile.TemporaryDirectory() as tmp:
                os.symlink(self.source, Path(tmp) / "probe")
        except (OSError, NotImplementedError):
            self.skipTest("symlinks are not permitted on this system")
        result = organize(self.source, self.albums, mode="symlink")
        self.assertEqual(result.done, 2)
        dest = self.albums / "Trip" / "IMG_1.HEIC"
        self.assertTrue(dest.is_symlink())
        self.assertTrue((self.source / "Photos from 2024" / "IMG_1.HEIC").exists())

    def test_dry_run_changes_nothing(self):
        result = organize(self.source, self.albums, mode="move", dry_run=True)
        self.assertEqual(result.done, 2)
        self.assertTrue((self.source / "Photos from 2024" / "IMG_1.HEIC").exists())
        self.assertFalse((self.albums / "Trip" / "IMG_1.HEIC").exists())

    def test_second_run_skips_existing_and_case_insensitive(self):
        organize(self.source, self.albums, mode="move")
        make_album(self.albums, "Other", "Other", ["img_2.MOV"])
        result = organize(self.source, self.albums, mode="move")
        self.assertEqual(result.already_present, 2)
        self.assertEqual(result.done, 0)


if __name__ == "__main__":
    unittest.main()
