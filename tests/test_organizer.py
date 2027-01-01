import json
import os
import tempfile
import unittest
from pathlib import Path

from takeout_album_sorter.organizer import organize, revert, state_path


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
        self.assertTrue(
            (self.source / "Photos from 2024" / "not_in_album.jpg").exists()
        )

    def test_hardlink_keeps_source(self):
        result = organize(self.source, self.albums, mode="hardlink")
        self.assertEqual(result.done, 2)
        src = self.source / "Photos from 2024" / "IMG_1.HEIC"
        dest = self.albums / "Trip" / "IMG_1.HEIC"
        self.assertTrue(src.exists())
        self.assertTrue(dest.exists())
        self.assertEqual(src.stat().st_ino, dest.stat().st_ino)

    def test_symlink_keeps_source(self):
        try:
            with tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / "probe").symlink_to(self.source)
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

    def test_ambiguous_name_picks_first_sorted_match(self):
        (self.source / "A").mkdir()
        (self.source / "B").mkdir()
        (self.source / "A" / "DUP.jpg").write_bytes(b"first")
        (self.source / "B" / "DUP.jpg").write_bytes(b"second")
        make_album(self.albums, "Dup", "Dup", ["DUP.jpg"])
        result = organize(self.source, self.albums, mode="move")
        self.assertEqual(result.done, 3)
        self.assertEqual((self.albums / "Dup" / "DUP.jpg").read_bytes(), b"first")
        self.assertFalse((self.source / "A" / "DUP.jpg").exists())
        self.assertEqual((self.source / "B" / "DUP.jpg").read_bytes(), b"second")

    def test_move_keeps_content_and_times(self):
        src = self.source / "Photos from 2024" / "IMG_1.HEIC"
        os.utime(src, (1_000_000_000, 1_000_000_000))
        before = src.stat()
        organize(self.source, self.albums, mode="move")
        dest = self.albums / "Trip" / "IMG_1.HEIC"
        self.assertEqual(dest.read_bytes(), b"one")
        self.assertEqual(dest.stat().st_mtime, before.st_mtime)
        if hasattr(before, "st_birthtime"):
            self.assertEqual(dest.stat().st_birthtime, before.st_birthtime)

    def test_move_writes_state_file(self):
        organize(self.source, self.albums, mode="move")
        data = json.loads(state_path(self.albums).read_text(encoding="utf-8"))
        self.assertEqual(len(data["operations"]), 2)
        self.assertEqual(data["operations"][0]["mode"], "move")

    def test_revert_move_restores_files(self):
        organize(self.source, self.albums, mode="move")
        result = revert(self.albums)
        self.assertEqual(result.restored, 2)
        self.assertEqual(result.errors, [])
        self.assertTrue((self.source / "Photos from 2024" / "IMG_1.HEIC").exists())
        self.assertFalse((self.albums / "Trip" / "IMG_1.HEIC").exists())
        self.assertFalse(state_path(self.albums).exists())

    def test_revert_hardlink_removes_links_and_keeps_source(self):
        organize(self.source, self.albums, mode="hardlink")
        result = revert(self.albums)
        self.assertEqual(result.removed, 2)
        self.assertFalse((self.albums / "Trip" / "IMG_1.HEIC").exists())
        self.assertTrue((self.source / "Photos from 2024" / "IMG_1.HEIC").exists())

    def test_revert_hardlink_moves_back_when_source_is_gone(self):
        organize(self.source, self.albums, mode="hardlink")
        src = self.source / "Photos from 2024" / "IMG_1.HEIC"
        src.unlink()
        result = revert(self.albums)
        self.assertEqual(result.restored, 1)
        self.assertEqual(result.removed, 1)
        self.assertTrue(src.exists())
        self.assertEqual(src.read_bytes(), b"one")

    def test_revert_symlink_removes_links_and_keeps_source(self):
        try:
            with tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / "probe").symlink_to(self.source)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks are not permitted on this system")
        organize(self.source, self.albums, mode="symlink")
        result = revert(self.albums)
        self.assertEqual(result.removed, 2)
        dest = self.albums / "Trip" / "IMG_1.HEIC"
        self.assertFalse(dest.exists() or dest.is_symlink())
        self.assertTrue((self.source / "Photos from 2024" / "IMG_1.HEIC").exists())

    def test_revert_dry_run_changes_nothing(self):
        organize(self.source, self.albums, mode="move")
        result = revert(self.albums, dry_run=True)
        self.assertEqual(result.restored, 2)
        self.assertTrue((self.albums / "Trip" / "IMG_1.HEIC").exists())
        self.assertTrue(state_path(self.albums).exists())

    def test_revert_keeps_entry_when_source_path_exists(self):
        organize(self.source, self.albums, mode="move")
        src = self.source / "Photos from 2024" / "IMG_1.HEIC"
        src.write_bytes(b"new")
        result = revert(self.albums)
        self.assertEqual(len(result.errors), 1)
        self.assertEqual(result.restored, 1)
        self.assertEqual(src.read_bytes(), b"new")
        data = json.loads(state_path(self.albums).read_text(encoding="utf-8"))
        self.assertEqual(len(data["operations"]), 1)


if __name__ == "__main__":
    unittest.main()
