import tempfile
import unittest
from pathlib import Path

from textual.widgets import Input

from takeout_album_sorter.tui import SorterApp

FIXTURE = Path(__file__).parent / "fixtures" / "archive_browser.html"


class TuiTests(unittest.IsolatedAsyncioTestCase):
    async def test_app_mounts(self):
        app = SorterApp()
        async with app.run_test() as pilot:
            await pilot.pause()
            for widget_id in (
                "#report",
                "#library",
                "#albums",
                "#mode",
                "#parse",
                "#organize",
                "#revert",
                "#log",
            ):
                self.assertIsNotNone(app.query_one(widget_id))

    async def test_parse_button_writes_album_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            albums = Path(tmp) / "albums"
            app = SorterApp()
            async with app.run_test() as pilot:
                app.query_one("#report", Input).value = str(FIXTURE)
                app.query_one("#albums", Input).value = str(albums)
                await pilot.click("#parse")
                await pilot.pause()
                await app.workers.wait_for_complete()
                await pilot.pause()
            self.assertTrue((albums / "Trip & Fun" / "album.json").exists())


if __name__ == "__main__":
    unittest.main()
