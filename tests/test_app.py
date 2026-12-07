import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    from peonping_manager.app import PeonPingApp
    from textual.widgets import DataTable, Input, Select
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
                    self.assertEqual(table.get_cell_at((0, 0)).style, "green")
                    app.query_one("#search", Input).value = "not found"
                    await pilot.pause()
                    self.assertEqual(table.row_count, 0)

    async def test_navigation_keys_focus_list_from_search(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / "packs").mkdir()
            config = data / "config.json"
            config.write_text("{}")
            app = PeonPingApp(data, config, "/usr/bin/peon")
            with patch("peonping_manager.app.load_registry", return_value=([], "offline")):
                async with app.run_test() as pilot:
                    await app.workers.wait_for_complete()
                    search = app.query_one("#search", Input)
                    table = app.query_one("#packs", DataTable)
                    for key in ("up", "down", "enter"):
                        search.focus()
                        await pilot.press(key)
                        self.assertTrue(table.has_focus)

    async def test_available_and_installed_use_different_colors(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            directory = data / "packs/installed"
            directory.mkdir(parents=True)
            (directory / "openpeon.json").write_text('{"categories": {}}')
            config = data / "config.json"
            config.write_text("{}")
            app = PeonPingApp(data, config, "/usr/bin/peon")
            registry = [{"name": "available"}, {"name": "installed"}]
            with patch("peonping_manager.app.load_registry", return_value=(registry, "ok")):
                async with app.run_test() as pilot:
                    await app.workers.wait_for_complete()
                    await pilot.pause()
                    table = app.query_one("#packs", DataTable)
                    self.assertEqual(table.get_cell_at((0, 0)).style, "cyan")
                    self.assertEqual(table.get_cell_at((1, 0)).style, "green")

    async def test_language_and_status_filters_combine(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            directory = data / "packs/custom"
            directory.mkdir(parents=True)
            (directory / "openpeon.json").write_text('{"language":"en-US","categories":{}}')
            config = data / "config.json"
            config.write_text("{}")
            registry = [{"name": "english", "language": "en,fr"},
                        {"name": "spanish", "language": "es"},
                        {"name": "unknown"}]
            app = PeonPingApp(data, config, "/usr/bin/peon")
            with patch("peonping_manager.app.load_registry", return_value=(registry, "ok")):
                async with app.run_test() as pilot:
                    await app.workers.wait_for_complete()
                    await pilot.pause()
                    table = app.query_one("#packs", DataTable)
                    app.query_one("#language", Input).value = "EN"
                    await pilot.pause()
                    self.assertEqual(table.row_count, 2)
                    status = app.query_one("#pack-status", Select)
                    status.value = "installed"
                    await pilot.pause()
                    self.assertEqual(table.row_count, 1)
                    self.assertEqual(table.get_cell_at((0, 0)).plain, "custom")
                    status.value = "available"
                    await pilot.pause()
                    self.assertEqual(table.row_count, 1)
                    self.assertEqual(table.get_cell_at((0, 0)).plain, "english")
                    app.query_one("#search", Input).value = "spanish"
                    await pilot.pause()
                    self.assertEqual(table.row_count, 0)
