import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    from peonping_manager.app import PeonPingApp
    from textual.widgets import DataTable, Input
except ImportError:
    PeonPingApp = None


@unittest.skipIf(PeonPingApp is None, "Textual is not installed")
class AppTests(unittest.IsolatedAsyncioTestCase):
    async def test_browser_filters_installed_packs(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            directory = data / "packs/custom"
            directory.mkdir(parents=True)
            (directory / "openpeon.json").write_text(json.dumps({
                "display_name": "Custom", "categories": {}}))
            config = data / "config.json"
            config.write_text('{"default_pack":"custom"}')
            app = PeonPingApp(data, config, "/usr/bin/peon")
            with patch("peonping_manager.app.load_registry", return_value=([], "offline")):
                async with app.run_test() as pilot:
                    await app.workers.wait_for_complete()
                    await pilot.pause()
                    table = app.query_one("#packs", DataTable)
                    self.assertEqual(table.row_count, 1)
                    app.query_one("#search", Input).value = "not found"
                    await pilot.pause()
                    self.assertEqual(table.row_count, 0)
