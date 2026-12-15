import json
import shutil
import tempfile
import threading
import unittest
from http.client import IncompleteRead
from pathlib import Path
from unittest.mock import patch

from peonping_manager.models import Sound

try:
    from peonping_manager.app import PeonPingApp
    from rich.style import Style
    from textual.events import Click
    from textual.widgets import DataTable, Input, OptionList, Select
except ImportError:
    PeonPingApp = None


@unittest.skipIf(PeonPingApp is None, "Textual is not installed")
class AppTests(unittest.IsolatedAsyncioTestCase):
    async def test_notifications_reach_right_edge(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            app = PeonPingApp(data, data / "config.json", "/usr/bin/peon")
            with patch("peonping_manager.app.load_registry", return_value=([], "ok")):
                async with app.run_test(notifications=True) as pilot:
                    app.notify("Test notification")
                    await pilot.pause()
                    toast = app.screen.query_one("Toast")
                    self.assertEqual(toast.region.right, app.screen.region.right)

    async def test_version_is_displayed_at_bottom_right(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            app = PeonPingApp(data, data / "config.json", "/usr/bin/peon")
            with patch("peonping_manager.app.version", return_value="1.2.3"), \
                 patch("peonping_manager.app.load_registry", return_value=([], "ok")):
                async with app.run_test() as pilot:
                    await pilot.pause()
                    widget = app.query_one("#version")
                    self.assertIn("v1.2.3", str(widget.render()))
                    self.assertEqual(widget.region.right, app.screen.region.right)
                    self.assertEqual(widget.region.bottom, app.screen.region.bottom)

    async def test_main_menu_toggles_peon_and_updates_footer(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / "packs").mkdir()
            config = data / "config.json"
            config.write_text("{}")
            paused = data / ".paused"
            paused.touch()
            peon = data / "peon"
            peon.write_text(
                '#!/bin/sh\n'
                'case "$1" in\n'
                '  pause) touch "$CLAUDE_PEON_DIR/.paused" ;;\n'
                '  resume) rm "$CLAUDE_PEON_DIR/.paused" ;;\n'
                '  *) exit 1 ;;\n'
                'esac\n'
            )
            peon.chmod(0o700)
            app = PeonPingApp(data, config, str(peon))
            with patch("peonping_manager.app.load_registry", return_value=([], "ok")):
                async with app.run_test() as pilot:
                    await app.workers.wait_for_complete()
                    footer = app.query_one("#peon-status")
                    self.assertEqual(footer.renderable, "Paused")
                    for target, label in ((False, "Active"), (True, "Paused")):
                        await pilot.press("ctrl+p")
                        await pilot.pause()
                        menu = app.screen.query_one("CommandList", OptionList)
                        self.assertIn("Toggle Peon Ping", str(menu.get_option_at_index(3).prompt))
                        self.assertIn("Quit the application", str(menu.get_option_at_index(4).prompt))
                        await pilot.press("down", "down", "down", "enter")
                        await app.workers.wait_for_complete()
                        self.assertEqual(paused.is_file(), target)
                        self.assertEqual(footer.renderable, label)
                    paused.unlink()
                    app.query_one("#packs", DataTable).focus()
                    await pilot.press("r")
                    await app.workers.wait_for_complete()
                    self.assertEqual(footer.renderable, "Active")

    async def test_global_volume_slider_updates_and_respects_bounds(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / "packs").mkdir()
            config = data / "config.json"
            config.write_text('{"volume":0.95}')
            app = PeonPingApp(data, config, "/usr/bin/peon")
            with patch("peonping_manager.app.load_registry", return_value=([], "ok")), \
                 patch("peonping_manager.app.set_volume", return_value={"volume": 1.0}) as volume:
                async with app.run_test() as pilot:
                    await app.workers.wait_for_complete()
                    await pilot.pause()
                    await pilot.press("ctrl+p", "down", "enter")
                    await pilot.pause()
                    self.assertIn("Global volume", str(app.screen.query_one("#volume-box").children[0].render()))
                    slider = app.screen.query_one("#volume-slider")
                    self.assertEqual(slider.value, 95)
                    await pilot.press("right", "right")
                    self.assertEqual(slider.value, 100)
                    self.assertEqual(app._volume(), 95)
                    await pilot.click("#volume-apply")
                    await pilot.pause()
                    self.assertEqual(app.screen, app.main_screen)
                    await app.workers.wait_for_complete()
                    await pilot.pause()
                    volume.assert_called_once()
                    self.assertEqual(volume.call_args.args[0], 1.0)
                    self.assertEqual(app._volume(), 100)
                    app.action_volume()
                    await pilot.pause()
                    await pilot.press("home", "left")
                    self.assertEqual(app.screen.query_one("#volume-slider").value, 0)
                    await pilot.click("#volume-slider", offset=(10, 0))
                    self.assertEqual(app.screen.query_one("#volume-slider").value, 50)
                    await pilot.mouse_down("#volume-slider", offset=(10, 0))
                    await pilot.hover("#volume-slider", offset=(16, 0))
                    self.assertEqual(app.screen.query_one("#volume-slider").value, 80)
                    await pilot.mouse_up("#volume-slider", offset=(16, 0))
                    await pilot.hover("#volume-slider", offset=(2, 0))
                    self.assertEqual(app.screen.query_one("#volume-slider").value, 80)
                    await pilot.press("escape")
                    volume.assert_called_once()

    async def test_help_shortcut_and_main_menu_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            app = PeonPingApp(data, data / "config.json", "/usr/bin/peon")
            with patch("peonping_manager.app.load_registry", return_value=([], "ok")):
                async with app.run_test() as pilot:
                    await app.workers.wait_for_complete()
                    app.query_one("#packs", DataTable).focus()
                    await pilot.press("question_mark")
                    self.assertEqual(type(app.screen).__name__, "HelpScreen")
                    text = str(app.screen.query_one("#help-text").render())
                    for shortcut in ("/  Search", "c  Clear", "i  Install", "u  Uninstall",
                                     "a / Enter", "r  Refresh", "Ctrl+Q"):
                        self.assertIn(shortcut, text)
                    await pilot.press("escape")
                    self.assertEqual(app.screen, app.main_screen)
                    app.query_one("#search", Input).focus()
                    await pilot.press("f1")
                    self.assertEqual(type(app.screen).__name__, "HelpScreen")
                    await pilot.press("escape")
                    self.assertEqual(app.screen, app.main_screen)
                    self.assertNotIn("Install", str(app.query_one("#peon-status").render()))
                    commands = list(app.get_system_commands(app.main_screen))
                    help_command = next(command for command in commands if command.title == "Help")
                    help_command.callback()
                    await pilot.pause()
                    self.assertEqual(type(app.screen).__name__, "HelpScreen")
                    await pilot.click("#help-close")
                    self.assertEqual(app.screen, app.main_screen)

    async def test_active_widget_shows_effective_configuration_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / "peon"
            (data / "packs").mkdir(parents=True)
            project = root / "project"
            project_config = project / ".claude/hooks/peon-ping/config.json"
            project_config.parent.mkdir(parents=True)
            project_config.write_text('{"default_pack":"project-pack"}')
            global_config = data / "config.json"
            global_config.write_text('{"default_pack":"global-pack"}')
            for config, scope, name in ((project_config, "project-local", "project-pack"),
                                        (global_config, "global", "global-pack")):
                with self.subTest(scope=scope):
                    app = PeonPingApp(data, config, "/usr/bin/peon")
                    app.cwd = project
                    with patch("peonping_manager.app.load_registry", return_value=([], "ok")):
                        async with app.run_test() as pilot:
                            await app.workers.wait_for_complete()
                            await pilot.pause()
                            detail = str(app.query_one("#active-pack").render())
                            self.assertIn(f"Active: {name}", detail)
                            self.assertIn(f"Config ({scope}): {config}", detail)

    async def test_registry_metadata_for_installed_and_available_packs(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            directory = data / "packs/installed"
            directory.mkdir(parents=True)
            (directory / "openpeon.json").write_text('{"categories": {}}')
            config = data / "config.json"
            config.write_text("{}")
            registry = [
                {"name": "available", "author": {"name": "Alice"},
                 "total_size_bytes": 1234567, "trust_tier": "community"},
                {"name": "installed", "author": {"github": "bob"},
                 "total_size_bytes": 0, "trust_tier": "verified"},
                {"name": "missing", "author": [], "total_size_bytes": -1,
                 "trust_tier": {}},
            ]
            app = PeonPingApp(data, config, "/usr/bin/peon")
            with patch("peonping_manager.app.load_registry", return_value=(registry, "ok")):
                async with app.run_test() as pilot:
                    await app.workers.wait_for_complete()
                    await pilot.pause()
                    detail = str(app.query_one("#detail-text").render())
                    self.assertIn("Author: Alice", detail)
                    self.assertIn("Registry size: 1,205.6 KiB", detail)
                    self.assertIn("Registry trust tier: community", detail)
                    table = app.query_one("#packs", DataTable)
                    table.move_cursor(row=1)
                    await pilot.pause()
                    detail = str(app.query_one("#detail-text").render())
                    self.assertIn("Author: bob", detail)
                    self.assertIn("Registry size: 0.0 KiB", detail)
                    self.assertIn("Registry trust tier: verified", detail)
                    table.move_cursor(row=2)
                    await pilot.pause()
                    detail = str(app.query_one("#detail-text").render())
                    self.assertNotIn("Author:", detail)
                    self.assertNotIn("Registry size:", detail)
                    self.assertNotIn("Registry trust tier:", detail)

    async def test_remote_details_cache_and_preview(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / "packs").mkdir()
            config = data / "config.json"
            config.write_text("{}")
            registry = [{"name": "alpha", "source_repo": "owner/alpha", "source_ref": "v1"},
                        {"name": "beta", "source_repo": "owner/beta", "source_ref": "v1",
                         "preview_sounds": ["preview.wav"], "sound_count": 3}]
            def fetch(source):
                if source[0] == "owner/beta":
                    raise IncompleteRead(b"", 10)
                return [Sound("task.complete", "done.wav", "Done")]
            app = PeonPingApp(data, config, "/usr/bin/peon")
            with patch("peonping_manager.app.load_registry", return_value=(registry, "ok")), \
                 patch("peonping_manager.app.load_remote_sounds", side_effect=fetch) as loader:
                async with app.run_test() as pilot:
                    await app.workers.wait_for_complete()
                    await pilot.pause()
                    await app.workers.wait_for_complete()
                    self.assertIn("done.wav", str(app.query_one("#detail-text").render()))
                    table = app.query_one("#packs", DataTable)
                    table.move_cursor(row=1)
                    await pilot.pause()
                    await app.workers.wait_for_complete()
                    detail = str(app.query_one("#detail-text").render())
                    self.assertIn("IncompleteRead", detail)
                    self.assertIn("preview.wav", detail)
                    self.assertIn("incomplete", detail)
                    self.assertIn("3", detail)
                    table.move_cursor(row=0)
                    await pilot.pause()
                    self.assertIn("done.wav", str(app.query_one("#detail-text").render()))
                    self.assertEqual(loader.call_count, 2)

    async def test_remote_result_does_not_replace_new_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / "packs").mkdir()
            config = data / "config.json"
            config.write_text("{}")
            registry = [{"name": "alpha", "source_repo": "owner/alpha", "source_ref": "v1"},
                        {"name": "beta", "description": "Beta details"}]
            started, release = threading.Event(), threading.Event()
            def fetch(source):
                started.set()
                release.wait(5)
                return [Sound("task.complete", "alpha.wav")]
            app = PeonPingApp(data, config, "/usr/bin/peon")
            with patch("peonping_manager.app.load_registry", return_value=(registry, "ok")), \
                 patch("peonping_manager.app.load_remote_sounds", side_effect=fetch):
                async with app.run_test() as pilot:
                    for _ in range(20):
                        if started.is_set():
                            break
                        await pilot.pause(0.05)
                    self.assertTrue(started.is_set())
                    app.query_one("#packs", DataTable).move_cursor(row=1)
                    await pilot.pause()
                    release.set()
                    await app.workers.wait_for_complete()
                    await pilot.pause()
                    detail = str(app.query_one("#detail-text").render())
                    self.assertIn("Beta details", detail)
                    self.assertNotIn("alpha.wav", detail)

    async def test_remote_result_updates_main_screen_while_dialog_is_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / "packs").mkdir()
            config = data / "config.json"
            config.write_text("{}")
            registry = [{"name": "alpha", "source_repo": "owner/alpha", "source_ref": "v1"}]
            started, release = threading.Event(), threading.Event()

            def fetch(source):
                started.set()
                release.wait(5)
                return [Sound("task.complete", "alpha.wav")]

            app = PeonPingApp(data, config, "/usr/bin/peon")
            with patch("peonping_manager.app.load_registry", return_value=(registry, "ok")), \
                 patch("peonping_manager.app.load_remote_sounds", side_effect=fetch):
                try:
                    async with app.run_test() as pilot:
                        for _ in range(50):
                            if started.is_set():
                                break
                            await pilot.pause(0.02)
                        self.assertTrue(started.is_set())
                        await pilot.press("ctrl+q")
                        self.assertTrue(app.screen.query("#quit-confirm"))
                        release.set()
                        await app.workers.wait_for_complete()
                        await pilot.pause()
                        self.assertTrue(app.screen.query("#quit-confirm"))
                        await pilot.press("escape")
                        self.assertIn("alpha.wav", str(app.query_one("#detail-text").render()))
                finally:
                    release.set()

    async def test_inventory_updates_main_screen_while_dialog_is_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / "packs").mkdir()
            config = data / "config.json"
            config.write_text('{"default_pack":"base"}')
            started, release = threading.Event(), threading.Event()

            def load(cache):
                started.set()
                release.wait(5)
                return [{"name": "alpha"}], "ok"

            app = PeonPingApp(data, config, "/usr/bin/peon")
            with patch("peonping_manager.app.load_registry", side_effect=load):
                try:
                    async with app.run_test() as pilot:
                        for _ in range(50):
                            if started.is_set():
                                break
                            await pilot.pause(0.02)
                        self.assertTrue(started.is_set())
                        await pilot.press("ctrl+q")
                        self.assertTrue(app.screen.query("#quit-confirm"))
                        release.set()
                        await app.workers.wait_for_complete()
                        await pilot.pause()
                        self.assertTrue(app.screen.query("#quit-confirm"))
                        await pilot.press("escape")
                        self.assertEqual(app.query_one("#packs", DataTable).row_count, 1)
                        self.assertIn("Active: base", str(app.query_one("#active-pack").render()))
                finally:
                    release.set()

    async def test_command_menu_has_no_search_field(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / "packs").mkdir()
            config = data / "config.json"
            config.write_text("{}")
            app = PeonPingApp(data, config, "/usr/bin/peon")
            with patch("peonping_manager.app.load_registry", return_value=([], "ok")):
                async with app.run_test() as pilot:
                    await app.workers.wait_for_complete()
                    await pilot.press("ctrl+p")
                    await pilot.pause()
                    self.assertFalse(app.screen.query_one("#--input").display)
                    self.assertTrue(app.screen.query_one(Input).disabled)
                    self.assertTrue(app.screen.query("CommandList"))
                    await pilot.press("down", "down", "enter")
                    await pilot.pause()
                    self.assertTrue(app.screen.query("#help-text"))

    async def test_unwanted_system_commands_are_hidden(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / "packs").mkdir()
            config = data / "config.json"
            config.write_text("{}")
            app = PeonPingApp(data, config, "/usr/bin/peon")
            with patch("peonping_manager.app.load_registry", return_value=([], "ok")):
                async with app.run_test() as pilot:
                    await app.workers.wait_for_complete()
                    app.query_one("#packs", DataTable).focus()
                    commands = list(app.get_system_commands(app.screen))
                    titles = [command.title for command in commands]
                    self.assertNotIn("Maximize", titles)
                    self.assertNotIn("Maximize current widget", titles)
                    self.assertNotIn("Save screenshot", titles)
                    self.assertNotIn("Show keys and help panel", titles)
                    self.assertNotIn("Hide keys and help panel", titles)
                    app.action_show_help_panel()
                    await pilot.pause()
                    self.assertFalse(app.query("HelpPanel"))
                    quit_command = next(command for command in commands if command.title == "Quit the application")
                    quit_command.callback()
                    await pilot.pause()
                    self.assertEqual(len(app.screen_stack), 2)

    async def test_ctrl_q_confirms_before_quitting(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / "packs").mkdir()
            config = data / "config.json"
            config.write_text("{}")
            app = PeonPingApp(data, config, "/usr/bin/peon")
            with patch("peonping_manager.app.load_registry", return_value=([], "ok")):
                async with app.run_test() as pilot:
                    await app.workers.wait_for_complete()
                    await pilot.press("ctrl+q")
                    self.assertEqual(len(app.screen_stack), 2)
                    await pilot.press("ctrl+q")
                    self.assertEqual(len(app.screen_stack), 2)
                    await pilot.press("escape")
                    self.assertEqual(len(app.screen_stack), 1)
                    await pilot.press("ctrl+q")
                    await pilot.press("right", "enter")
                    await pilot.pause()
                    self.assertFalse(app.is_running)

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
                    self.assertIn("Active: custom", str(app.query_one("#active-pack").render()))
                    self.assertEqual(table.get_cell_at((0, 0)).style, "bold yellow")
                    self.assertIn("active", table.get_cell_at((0, 3)).plain)
                    app.query_one("#search", Input).value = "not found"
                    await pilot.pause()
                    self.assertEqual(table.row_count, 0)
                    self.assertIn("Active: custom", str(app.query_one("#active-pack").render()))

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

    async def test_searchable_tag_dropdown_and_combined_filters(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / "packs").mkdir()
            config = data / "config.json"
            config.write_text("{}")
            registry = [{"name": "alpha", "language": "en", "tags": ["Sci Fi", "OVERWATCH"]},
                        {"name": "beta", "language": "es", "tags": ["sci_fi"]},
                        {"name": "gamma", "language": "en", "tags": ["Fantasy"]}]
            app = PeonPingApp(data, config, "/usr/bin/peon")
            with patch("peonping_manager.app.load_registry", return_value=(registry, "ok")):
                async with app.run_test(size=(120, 40)) as pilot:
                    await app.workers.wait_for_complete()
                    await pilot.pause()
                    await pilot.click("#tag-filter")
                    await pilot.press("s", "c", "i")
                    await pilot.pause()
                    options = app.screen.query_one("#tag-options", OptionList)
                    self.assertEqual(options.option_count, 2)
                    self.assertEqual(str(options.get_option_at_index(1).prompt), "sci-fi")
                    await pilot.press("enter")
                    await pilot.pause()
                    table = app.query_one("#packs", DataTable)
                    self.assertEqual(app.selected_tag, "sci-fi")
                    self.assertEqual(table.row_count, 2)
                    app._apply_inventory(app.packs, app.config, registry, "ok",
                                         app.inventory_generation)
                    self.assertEqual(app.selected_tag, "sci-fi")
                    app.query_one("#language", Input).value = "en"
                    await pilot.pause()
                    self.assertEqual(table.row_count, 1)
                    self.assertEqual(table.get_cell_at((0, 0)).plain, "alpha")
                    app.query_one("#search", Input).value = "gamma"
                    await pilot.pause()
                    self.assertEqual(table.row_count, 0)
                    await pilot.click("#tag-filter")
                    await pilot.press("down", "enter")
                    await pilot.pause()
                    self.assertEqual(app.selected_tag, "")
                    self.assertEqual(table.row_count, 1)

                    await pilot.click("#tag-filter")
                    await pilot.press("z", "z", "z", "enter")
                    self.assertEqual(len(app.screen_stack), 2)
                    await pilot.press("escape")
                    self.assertEqual(app.selected_tag, "")

    async def test_clear_tag_shortcut_preserves_other_filters(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / "packs").mkdir()
            config = data / "config.json"
            config.write_text("{}")
            registry = [{"name": "alpha", "tags": ["sci-fi"]},
                        {"name": "beta", "tags": ["fantasy"]}]
            app = PeonPingApp(data, config, "/usr/bin/peon")
            with patch("peonping_manager.app.load_registry", return_value=(registry, "ok")):
                async with app.run_test(size=(120, 40)) as pilot:
                    await app.workers.wait_for_complete()
                    app._select_tag("sci-fi")
                    search = app.query_one("#search", Input)
                    search.value = "beta"
                    search.focus()
                    await pilot.pause()
                    table = app.query_one("#packs", DataTable)
                    self.assertEqual(table.row_count, 0)
                    await pilot.press("c")
                    self.assertEqual(search.value, "betac")
                    search.value = "beta"
                    table.focus()
                    await pilot.press("c")
                    await pilot.pause()
                    self.assertEqual(app.selected_tag, "")
                    self.assertEqual(search.value, "beta")
                    self.assertEqual(table.row_count, 1)
                    self.assertEqual(table.get_cell_at((0, 0)).plain, "beta")
                    self.assertIn("All tags", str(app.query_one("#tag-filter").label))

    async def test_details_follow_selection_when_filters_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / "packs").mkdir()
            config = data / "config.json"
            config.write_text("{}")
            registry = [{"name": "alpha", "description": "Alpha details"},
                        {"name": "beta", "description": "Beta details"}]
            app = PeonPingApp(data, config, "/usr/bin/peon")
            with patch("peonping_manager.app.load_registry", return_value=(registry, "ok")):
                async with app.run_test() as pilot:
                    await app.workers.wait_for_complete()
                    await pilot.pause()
                    table = app.query_one("#packs", DataTable)
                    table.move_cursor(row=1)
                    await pilot.pause()
                    self.assertIn("Beta details", str(app.query_one("#detail-text").render()))

                    search = app.query_one("#search", Input)
                    search.value = "alpha"
                    await pilot.pause()
                    self.assertEqual(table.get_cell_at((table.cursor_row, 0)).plain, "alpha")
                    self.assertIn("Alpha details", str(app.query_one("#detail-text").render()))

                    search.value = "not found"
                    await pilot.pause()
                    self.assertEqual(table.row_count, 0)
                    self.assertIn("Select a pack", str(app.query_one("#detail-text").render()))

                    search.value = ""
                    await pilot.pause()
                    selected = table.get_cell_at((table.cursor_row, 0)).plain
                    self.assertIn(f"{selected.title()} details", str(app.query_one("#detail-text").render()))

    async def test_details_follow_selection_after_filtered_install(self):
        for remaining in (True, False):
            with self.subTest(remaining=remaining), tempfile.TemporaryDirectory() as tmp:
                data = Path(tmp)
                (data / "packs").mkdir()
                config = data / "config.json"
                config.write_text("{}")
                registry = [{"name": "alpha", "description": "Alpha details"}]
                if remaining:
                    registry.append({"name": "beta", "description": "Beta details"})
                app = PeonPingApp(data, config, "/usr/bin/peon")

                def install(action, name, **kwargs):
                    directory = data / "packs" / name
                    directory.mkdir()
                    (directory / "openpeon.json").write_text('{"categories": {}}')
                    return f"Installed {name}."

                with patch("peonping_manager.app.load_registry", return_value=(registry, "ok")), \
                     patch("peonping_manager.app.manage_pack", side_effect=install):
                    async with app.run_test() as pilot:
                        await app.workers.wait_for_complete()
                        app.query_one("#pack-status", Select).value = "available"
                        await pilot.pause()
                        table = app.query_one("#packs", DataTable)
                        table.focus()
                        await pilot.press("i")
                        await app.workers.wait_for_complete()
                        await pilot.pause()
                        detail = str(app.query_one("#detail-text").render())
                        if remaining:
                            self.assertEqual(table.get_cell_at((table.cursor_row, 0)).plain, "beta")
                            self.assertIn("Beta details", detail)
                        else:
                            self.assertEqual(table.row_count, 0)
                            self.assertIn("Select a pack", detail)
                        self.assertNotIn("Alpha details", detail)

    async def test_details_follow_selection_after_uninstall(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            for name in ("alpha", "beta", "gamma"):
                directory = data / "packs" / name
                directory.mkdir(parents=True)
                (directory / "openpeon.json").write_text(json.dumps({
                    "display_name": f"{name.title()} pack", "categories": {}}))
            config = data / "config.json"
            config.write_text('{"default_pack":"alpha"}')
            app = PeonPingApp(data, config, "/usr/bin/peon")

            def remove(action, name, **kwargs):
                shutil.rmtree(data / "packs" / name)
                return f"Uninstalled {name}."

            with patch("peonping_manager.app.load_registry", return_value=([], "ok")), \
                 patch("peonping_manager.app.manage_pack", side_effect=remove):
                async with app.run_test() as pilot:
                    await app.workers.wait_for_complete()
                    await pilot.pause()
                    table = app.query_one("#packs", DataTable)
                    table.focus()
                    table.move_cursor(row=1)
                    await pilot.pause()
                    self.assertIn("Beta pack", str(app.query_one("#detail-text").render()))
                    await pilot.press("u", "right", "enter")
                    await app.workers.wait_for_complete()
                    await pilot.pause()
                    self.assertEqual(table.get_cell_at((table.cursor_row, 0)).plain, "gamma")
                    detail = str(app.query_one("#detail-text").render())
                    self.assertIn("Gamma pack", detail)
                    self.assertNotIn("Beta pack", detail)

    async def test_uninstall_requires_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            for name in ("base", "other"):
                directory = data / "packs" / name
                directory.mkdir(parents=True)
                (directory / "openpeon.json").write_text('{"categories": {}}')
            config = data / "config.json"
            config.write_text('{"default_pack":"base"}')
            app = PeonPingApp(data, config, "/usr/bin/peon")
            with patch("peonping_manager.app.load_registry", return_value=([], "ok")), \
                 patch("peonping_manager.app.manage_pack", return_value="Uninstalled other.") as manage, \
                 patch.object(app, "notify") as notify:
                async with app.run_test() as pilot:
                    await app.workers.wait_for_complete()
                    await pilot.pause()
                    table = app.query_one("#packs", DataTable)
                    table.focus()
                    table.move_cursor(row=1)
                    await pilot.press("u")
                    await pilot.pause()
                    self.assertEqual(len(app.screen_stack), 2)
                    await pilot.press("right")
                    self.assertTrue(app.screen.query_one("#confirm").has_focus)
                    await pilot.press("left")
                    self.assertTrue(app.screen.query_one("#cancel").has_focus)
                    await pilot.press("down")
                    self.assertTrue(app.screen.query_one("#confirm").has_focus)
                    await pilot.press("up")
                    self.assertTrue(app.screen.query_one("#cancel").has_focus)
                    await pilot.press("escape")
                    await pilot.pause()
                    manage.assert_not_called()
                    await pilot.press("u")
                    await pilot.pause()
                    await pilot.click("#confirm")
                    await app.workers.wait_for_complete()
                    manage.assert_called_once()
                    self.assertTrue(manage.call_args.kwargs["confirmed"])
                    notify.assert_any_call("Uninstalled other.", severity="information", timeout=8)

    async def test_active_pack_cannot_be_uninstalled(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            directory = data / "packs/active"
            directory.mkdir(parents=True)
            (directory / "openpeon.json").write_text('{"categories": {}}')
            config = data / "config.json"
            config.write_text('{"default_pack":"active"}')
            app = PeonPingApp(data, config, "/usr/bin/peon")
            with patch("peonping_manager.app.load_registry", return_value=([], "ok")), \
                 patch("peonping_manager.app.manage_pack") as manage, \
                 patch.object(app, "notify") as notify:
                async with app.run_test() as pilot:
                    await app.workers.wait_for_complete()
                    await pilot.pause()
                    notify.reset_mock()
                    app.query_one("#packs", DataTable).focus()
                    await pilot.press("u")
                    self.assertEqual(len(app.screen_stack), 1)
                    manage.assert_not_called()
                    notify.assert_called_once_with(
                        "Cannot uninstall the active pack. Switch to another active pack first.",
                        severity="warning", timeout=8)

    async def test_selection_is_preserved_after_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / "packs").mkdir()
            config = data / "config.json"
            config.write_text("{}")
            registry = [{"name": f"pack{i:02d}"} for i in range(50)]
            app = PeonPingApp(data, config, "/usr/bin/peon")

            def install(action, name, **kwargs):
                directory = data / "packs" / name
                directory.mkdir()
                (directory / "openpeon.json").write_text('{"categories": {}}')
                return f"Installed {name}."

            with patch("peonping_manager.app.load_registry", return_value=(registry, "ok")), \
                 patch("peonping_manager.app.manage_pack", side_effect=install):
                async with app.run_test() as pilot:
                    await app.workers.wait_for_complete()
                    await pilot.pause()
                    table = app.query_one("#packs", DataTable)
                    table.focus()
                    table.move_cursor(row=25)
                    await pilot.pause()
                    table.scroll_to(y=20, animate=False, force=True)
                    await pilot.pause()
                    scroll_y = table.scroll_y
                    with patch.object(table, "clear", wraps=table.clear) as clear:
                        await pilot.press("i")
                        await app.workers.wait_for_complete()
                        await pilot.pause()
                        clear.assert_not_called()
                    self.assertEqual(table.cursor_row, 25)
                    self.assertEqual(table.scroll_y, scroll_y)
                    self.assertEqual(table.get_cell_at((table.cursor_row, 0)).plain, "pack25")
                    self.assertIn("installed", table.get_cell_at((table.cursor_row, 3)).plain)

    async def test_refresh_cannot_overwrite_pack_operation(self):
        for finish_refresh_during_operation in (True, False):
            with self.subTest(during_operation=finish_refresh_during_operation), \
                 tempfile.TemporaryDirectory() as tmp:
                data = Path(tmp)
                (data / "packs").mkdir()
                config = data / "config.json"
                config.write_text("{}")
                app = PeonPingApp(data, config, "/usr/bin/peon")
                refresh_started, release_refresh = threading.Event(), threading.Event()
                operation_started, release_operation = threading.Event(), threading.Event()
                registry = [{"name": "alpha"}]
                calls = 0

                def load(cache):
                    nonlocal calls
                    calls += 1
                    if calls == 2:
                        refresh_started.set()
                        release_refresh.wait(5)
                    return registry, "ok"

                def install(action, name, **kwargs):
                    operation_started.set()
                    release_operation.wait(5)
                    directory = data / "packs" / name
                    directory.mkdir()
                    (directory / "openpeon.json").write_text('{"categories": {}}')
                    return f"Installed {name}."

                with patch("peonping_manager.app.load_registry", side_effect=load), \
                     patch("peonping_manager.app.manage_pack", side_effect=install):
                    try:
                        async with app.run_test() as pilot:
                            await app.workers.wait_for_complete()
                            await pilot.pause()
                            refresh = app.action_refresh_inventory()
                            for _ in range(50):
                                if refresh_started.is_set():
                                    break
                                await pilot.pause(0.02)
                            self.assertTrue(refresh_started.is_set())
                            table = app.query_one("#packs", DataTable)
                            table.focus()
                            await pilot.press("i")
                            for _ in range(50):
                                if operation_started.is_set():
                                    break
                                await pilot.pause(0.02)
                            self.assertTrue(operation_started.is_set())

                            if finish_refresh_during_operation:
                                release_refresh.set()
                                await refresh.wait()
                                self.assertTrue(app.busy)
                                self.assertIn("running", table.get_cell_at((0, 3)).plain)
                                release_operation.set()
                            else:
                                release_operation.set()
                                for _ in range(100):
                                    if not app.busy:
                                        break
                                    await pilot.pause(0.02)
                                self.assertFalse(app.busy)
                                self.assertTrue(app.packs[0].installed)
                                release_refresh.set()
                                await refresh.wait()

                            await app.workers.wait_for_complete()
                            await pilot.pause()
                            self.assertTrue(app.packs[0].installed)
                            self.assertIn("installed", table.get_cell_at((0, 3)).plain)
                            self.assertFalse(app.busy)
                    finally:
                        release_refresh.set()
                        release_operation.set()

    async def test_operations_are_queued_and_run_sequentially(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / "packs").mkdir()
            config = data / "config.json"
            config.write_text("{}")
            registry = [{"name": "alpha"}, {"name": "beta"}]
            app = PeonPingApp(data, config, "/usr/bin/peon")
            release = threading.Event()
            calls = []

            def install(action, name, **kwargs):
                calls.append(name)
                if name == "alpha":
                    release.wait(timeout=5)
                directory = data / "packs" / name
                directory.mkdir()
                (directory / "openpeon.json").write_text('{"categories": {}}')
                return f"Installed {name}."

            with patch("peonping_manager.app.load_registry", return_value=(registry, "ok")), \
                 patch("peonping_manager.app.manage_pack", side_effect=install):
                try:
                    async with app.run_test() as pilot:
                        await app.workers.wait_for_complete()
                        await pilot.pause()
                        table = app.query_one("#packs", DataTable)
                        table.focus()
                        await pilot.press("i")
                        table.move_cursor(row=1)
                        await pilot.press("i")
                        await pilot.press("i")  # Duplicate must not be queued.
                        self.assertEqual(list(app.pending), [("install", "beta")])
                        self.assertIn("queued", table.get_cell_at((1, 3)).plain)
                        release.set()
                        await pilot.pause()
                        await app.workers.wait_for_complete()
                        await pilot.pause()
                        await app.workers.wait_for_complete()
                        self.assertEqual(calls, ["alpha", "beta"])
                        self.assertFalse(app.busy)
                        self.assertIn("installed", table.get_cell_at((1, 3)).plain)
                finally:
                    release.set()

    async def test_activation_queued_during_install_and_cancelled_on_failure(self):
        for fail in (False, True):
            with self.subTest(fail=fail), tempfile.TemporaryDirectory() as tmp:
                data = Path(tmp)
                (data / "packs").mkdir()
                config = data / "config.json"
                config.write_text("{}")
                app = PeonPingApp(data, config, "/usr/bin/peon")
                started, release = threading.Event(), threading.Event()
                calls = []

                def manage(action, name, **kwargs):
                    calls.append(action)
                    if action == "install":
                        started.set()
                        release.wait(5)
                        if fail:
                            raise ValueError("Install failed.")
                        directory = data / "packs" / name
                        directory.mkdir()
                        (directory / "openpeon.json").write_text('{"categories": {}}')
                    else:
                        config.write_text(json.dumps({"default_pack": name}))
                    return "Done."

                with patch("peonping_manager.app.load_registry", return_value=([{"name": "new"}], "ok")), \
                     patch("peonping_manager.app.manage_pack", side_effect=manage):
                    try:
                        async with app.run_test() as pilot:
                            await app.workers.wait_for_complete()
                            app.action_install_pack("new")
                            for _ in range(100):
                                if started.is_set():
                                    break
                                await pilot.pause(0.01)
                            self.assertTrue(started.is_set())
                            app.action_activate_pack("new")
                            app.action_activate_pack("new")
                            self.assertEqual(list(app.pending), [("use", "new")])
                            release.set()
                            for _ in range(100):
                                if not app.busy:
                                    break
                                await pilot.pause(0.02)
                            self.assertFalse(app.busy)
                            self.assertEqual(calls, ["install"] if fail else ["install", "use"])
                    finally:
                        release.set()

    async def test_activation_can_queue_current_active_pack_after_another(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            for name in ("base", "other"):
                directory = data / "packs" / name
                directory.mkdir(parents=True)
                (directory / "openpeon.json").write_text('{"categories": {}}')
            config = data / "config.json"
            config.write_text('{"default_pack":"base"}')
            app = PeonPingApp(data, config, "/usr/bin/peon")
            started, release = threading.Event(), threading.Event()
            calls = []

            def activate(action, name, **kwargs):
                calls.append(name)
                if name == "other":
                    started.set()
                    release.wait(5)
                config.write_text(json.dumps({"default_pack": name}))
                return "Activated."

            with patch("peonping_manager.app.load_registry", return_value=([], "ok")), \
                 patch("peonping_manager.app.manage_pack", side_effect=activate):
                try:
                    async with app.run_test() as pilot:
                        await app.workers.wait_for_complete()
                        app.action_activate_pack("other")
                        for _ in range(100):
                            if started.is_set():
                                break
                            await pilot.pause(0.01)
                        self.assertTrue(started.is_set())
                        app.action_activate_pack("base")
                        self.assertEqual(list(app.pending), [("use", "base")])
                        release.set()
                        for _ in range(100):
                            if not app.busy:
                                break
                            await pilot.pause(0.02)
                        self.assertFalse(app.busy)
                        self.assertEqual(calls, ["other", "base"])
                finally:
                    release.set()

    async def test_queued_operations_finish_while_confirmation_is_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / "packs").mkdir()
            config = data / "config.json"
            config.write_text("{}")
            registry = [{"name": "alpha"}, {"name": "beta"}, {"name": "gamma"}]
            app = PeonPingApp(data, config, "/usr/bin/peon")
            started, release = threading.Event(), threading.Event()
            calls = []

            def install(action, name, **kwargs):
                calls.append(name)
                if name == "alpha":
                    started.set()
                    release.wait(5)
                directory = data / "packs" / name
                directory.mkdir()
                (directory / "openpeon.json").write_text('{"categories": {}}')
                return f"Installed {name}."

            with patch("peonping_manager.app.load_registry", return_value=(registry, "ok")), \
                 patch("peonping_manager.app.manage_pack", side_effect=install):
                try:
                    async with app.run_test() as pilot:
                        await app.workers.wait_for_complete()
                        await pilot.pause()
                        table = app.query_one("#packs", DataTable)
                        table.focus()
                        await pilot.press("i")
                        for _ in range(50):
                            if started.is_set():
                                break
                            await pilot.pause(0.02)
                        self.assertTrue(started.is_set())
                        table.move_cursor(row=1)
                        await pilot.press("i")
                        table.move_cursor(row=2)
                        await pilot.press("enter")
                        self.assertTrue(app.screen.query("#install-confirm"))
                        release.set()
                        for _ in range(100):
                            if not app.busy:
                                break
                            await pilot.pause(0.02)
                        self.assertFalse(app.busy)
                        self.assertEqual(calls, ["alpha", "beta"])
                        self.assertTrue(app.screen.query("#install-confirm"))
                        await pilot.press("escape")
                        self.assertIn("installed", table.get_cell_at((0, 3)).plain)
                        self.assertIn("installed", table.get_cell_at((1, 3)).plain)
                finally:
                    release.set()

    async def test_activation_updates_both_markers_without_clearing_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            for name in ("base", "other"):
                directory = data / "packs" / name
                directory.mkdir(parents=True)
                (directory / "openpeon.json").write_text('{"categories": {}}')
            config = data / "config.json"
            config.write_text('{"default_pack":"base"}')
            app = PeonPingApp(data, config, "/usr/bin/peon")

            def activate(action, name, **kwargs):
                self.assertEqual((action, name), ("use", "other"))
                config.write_text('{"default_pack":"other"}')
                return "Activated other as the default pack."

            with patch("peonping_manager.app.load_registry", return_value=([], "ok")), \
                 patch("peonping_manager.app.manage_pack", side_effect=activate):
                async with app.run_test() as pilot:
                    await app.workers.wait_for_complete()
                    await pilot.pause()
                    table = app.query_one("#packs", DataTable)
                    table.focus()
                    table.move_cursor(row=1)
                    self.assertEqual(table.get_cell_at((0, 0)).style, "bold yellow")
                    self.assertEqual(table.get_cell_at((1, 0)).style, "green")
                    with patch.object(table, "clear", wraps=table.clear) as clear:
                        await pilot.press("enter")
                        await app.workers.wait_for_complete()
                        await pilot.pause()
                        clear.assert_not_called()
                    self.assertNotIn("active", table.get_cell_at((0, 3)).plain)
                    self.assertIn("active", table.get_cell_at((1, 3)).plain)
                    self.assertEqual(table.get_cell_at((0, 0)).style, "green")
                    self.assertEqual(table.get_cell_at((1, 0)).style, "bold yellow")
                    self.assertEqual(table.get_cell_at((1, 3)).style, "bold yellow")
                    self.assertIn("Active: other", str(app.query_one("#active-pack").render()))

    async def test_active_line_warns_about_ide_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / "packs").mkdir()
            config = data / "config.json"
            config.write_text('{"default_pack":"base","ide_rules":[{"ide":"x","pack":"other"}]}')
            app = PeonPingApp(data, config, "/usr/bin/peon")
            with patch("peonping_manager.app.load_registry", return_value=([], "ok")):
                async with app.run_test() as pilot:
                    await app.workers.wait_for_complete()
                    await pilot.pause()
                    self.assertIn("playback may vary", str(app.query_one("#active-pack").render()))

    async def test_single_click_selects_and_double_click_activates(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            for name in ("base", "other"):
                directory = data / "packs" / name
                directory.mkdir(parents=True)
                (directory / "openpeon.json").write_text('{"categories": {}}')
            config = data / "config.json"
            config.write_text('{"default_pack":"base"}')
            app = PeonPingApp(data, config, "/usr/bin/peon")
            with patch("peonping_manager.app.load_registry", return_value=([], "ok")), \
                 patch("peonping_manager.app.manage_pack", return_value="Activated.") as manage:
                async with app.run_test() as pilot:
                    await app.workers.wait_for_complete()
                    await pilot.pause()
                    table = app.query_one("#packs", DataTable)
                    await pilot.click(table, offset=(2, 2))
                    await pilot.pause()
                    self.assertEqual(table.cursor_row, 1)
                    manage.assert_not_called()
                    table.post_message(Click(table, 2, 2, 0, 0, 1, False, False, False,
                                             style=Style(meta={"row": 1, "column": 0}), chain=2))
                    await pilot.pause()
                    await app.workers.wait_for_complete()
                    manage.assert_called_once()
                    self.assertEqual(manage.call_args.args[:2], ("use", "other"))

    async def test_right_click_pack_menu_actions_and_safeguards(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            for name in ("base", "other"):
                directory = data / "packs" / name
                directory.mkdir(parents=True)
                (directory / "openpeon.json").write_text('{"categories": {}}')
            config = data / "config.json"
            config.write_text('{"default_pack":"base"}')
            app = PeonPingApp(data, config, "/usr/bin/peon")
            registry = [{"name": "new"}]
            with patch("peonping_manager.app.load_registry", return_value=(registry, "ok")), \
                 patch.object(app, "_start_operation") as start:
                async with app.run_test() as pilot:
                    await app.workers.wait_for_complete()
                    await pilot.pause()
                    table = app.query_one("#packs", DataTable)

                    async def right_click(name):
                        row = next(i for i in range(table.row_count)
                                   if table.coordinate_to_cell_key((i, 0)).row_key.value == name)
                        table.post_message(Click(table, 2, row + 1, 0, 0, 3, False, False, False,
                                                 screen_x=2, screen_y=row + 4,
                                                 style=Style(meta={"row": row, "column": 0})))
                        await pilot.pause()
                        self.assertEqual(table.cursor_row, row)
                        menu = app.screen.query_one("#pack-menu")
                        self.assertEqual((menu.region.x, menu.region.y), (2, row + 4))

                    await right_click("new")
                    self.assertFalse(app.screen.query_one("#menu-install").disabled)
                    self.assertTrue(app.screen.query_one("#menu-uninstall").disabled)
                    await pilot.click("#menu-install")
                    await pilot.pause()
                    start.assert_called_once_with("install", "new")
                    start.reset_mock()

                    await right_click("new")
                    await pilot.click("#menu-activate")
                    await pilot.pause()
                    self.assertEqual(type(app.screen).__name__, "ConfirmInstallAndActivate")
                    await pilot.press("escape")
                    start.assert_not_called()

                    app.pending.append(("install", "new"))
                    await right_click("new")
                    self.assertTrue(app.screen.query_one("#menu-install").disabled)
                    self.assertFalse(app.screen.query_one("#menu-uninstall").disabled)
                    self.assertFalse(app.screen.query_one("#menu-activate").disabled)
                    await pilot.press("escape")
                    app.pending.clear()

                    await right_click("base")
                    self.assertTrue(app.screen.query_one("#menu-uninstall").disabled)
                    self.assertTrue(app.screen.query_one("#menu-activate").disabled)
                    await pilot.press("escape")

                    await right_click("other")
                    await pilot.click("#menu-uninstall")
                    await pilot.pause()
                    self.assertEqual(type(app.screen).__name__, "ConfirmRemoval")
                    await pilot.press("escape")
                    start.assert_not_called()
                    await right_click("other")
                    await pilot.click("#menu-activate")
                    await pilot.pause()
                    start.assert_called_once_with("use", "other")

    async def test_menu_queues_followup_during_install(self):
        for action in ("activate", "uninstall"):
            for fail in (False, True):
                with self.subTest(action=action, fail=fail), tempfile.TemporaryDirectory() as tmp:
                    data = Path(tmp)
                    (data / "packs").mkdir()
                    config = data / "config.json"
                    config.write_text('{"default_pack":"base"}')
                    app = PeonPingApp(data, config, "/usr/bin/peon")
                    started, release = threading.Event(), threading.Event()
                    calls = []

                    def manage(operation, name, **kwargs):
                        calls.append(operation)
                        if operation == "install":
                            started.set()
                            release.wait(5)
                            if fail:
                                raise ValueError("Install failed")
                            directory = data / "packs" / name
                            directory.mkdir()
                            (directory / "openpeon.json").write_text('{"categories": {}}')
                        return "Done."

                    with patch("peonping_manager.app.load_registry",
                               return_value=([{"name": "new"}], "ok")), \
                         patch("peonping_manager.app.manage_pack", side_effect=manage):
                        try:
                            async with app.run_test() as pilot:
                                await app.workers.wait_for_complete()
                                app.action_install_pack("new")
                                for _ in range(100):
                                    if started.is_set():
                                        break
                                    await pilot.pause(0.01)
                                self.assertTrue(started.is_set())
                                app.show_pack_menu("new", 1, 1)
                                await pilot.pause()
                                await pilot.click(f"#menu-{action}")
                                await pilot.pause()
                                if action == "uninstall":
                                    self.assertEqual(type(app.screen).__name__, "ConfirmRemoval")
                                    await pilot.press("right", "enter")
                                await pilot.pause()
                                followup = "use" if action == "activate" else "remove"
                                self.assertEqual(list(app.pending), [(followup, "new")])
                                app.show_pack_menu("new", 1, 1)
                                await pilot.pause()
                                self.assertTrue(app.screen.query_one("#menu-activate").disabled)
                                self.assertTrue(app.screen.query_one("#menu-uninstall").disabled)
                                await pilot.press("escape")
                                release.set()
                                for _ in range(100):
                                    if not app.busy:
                                        break
                                    await pilot.pause(0.02)
                                self.assertFalse(app.busy)
                                self.assertEqual(calls, ["install"] if fail else ["install", followup])
                        finally:
                            release.set()

    async def test_double_click_available_pack_only_installs(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            directory = data / "packs" / "base"
            directory.mkdir(parents=True)
            (directory / "openpeon.json").write_text('{"categories": {}}')
            config = data / "config.json"
            config.write_text('{"default_pack":"base"}')
            app = PeonPingApp(data, config, "/usr/bin/peon")
            with patch("peonping_manager.app.load_registry",
                       return_value=([{"name": "new"}], "ok")), \
                 patch.object(app, "_start_operation") as start:
                async with app.run_test() as pilot:
                    await app.workers.wait_for_complete()
                    await pilot.pause()
                    table = app.query_one("#packs", DataTable)
                    row = next(i for i in range(table.row_count)
                               if table.coordinate_to_cell_key((i, 0)).row_key.value == "new")
                    table.post_message(Click(table, 2, row + 1, 0, 0, 1, False, False, False,
                                             style=Style(meta={"row": row, "column": 0}), chain=2))
                    await pilot.pause()
                    self.assertEqual(table.cursor_row, row)
                    start.assert_called_once_with("install", "new")
                    self.assertEqual(app.screen, app.main_screen)

    async def test_available_pack_confirmation_installs_then_activates(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / "packs").mkdir()
            config = data / "config.json"
            config.write_text("{}")
            app = PeonPingApp(data, config, "/usr/bin/peon")
            calls = []

            def manage(action, name, **kwargs):
                calls.append(action)
                if action == "install":
                    directory = data / "packs" / name
                    directory.mkdir()
                    (directory / "openpeon.json").write_text('{"categories": {}}')
                    return "Installed."
                config.write_text(json.dumps({"default_pack": name}))
                return "Activated."

            with patch("peonping_manager.app.load_registry", return_value=([{"name": "new"}], "ok")), \
                 patch("peonping_manager.app.manage_pack", side_effect=manage):
                async with app.run_test() as pilot:
                    await app.workers.wait_for_complete()
                    await pilot.pause()
                    app.query_one("#packs", DataTable).focus()
                    await pilot.press("enter")
                    await pilot.press("escape")
                    self.assertEqual(calls, [])
                    await pilot.press("enter")
                    await pilot.press("right", "enter")
                    await app.workers.wait_for_complete()
                    await pilot.pause()
                    self.assertEqual(calls, ["install", "use"])
                    self.assertIn("active", app.query_one("#packs", DataTable).get_cell_at((0, 3)).plain)

    async def test_failed_install_does_not_activate(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / "packs").mkdir()
            config = data / "config.json"
            config.write_text("{}")
            app = PeonPingApp(data, config, "/usr/bin/peon")
            with patch("peonping_manager.app.load_registry", return_value=([{"name": "new"}], "ok")), \
                 patch("peonping_manager.app.manage_pack", side_effect=ValueError("incomplete")) as manage:
                async with app.run_test() as pilot:
                    await app.workers.wait_for_complete()
                    await pilot.pause()
                    app.query_one("#packs", DataTable).focus()
                    await pilot.press("a", "right", "enter")
                    await app.workers.wait_for_complete()
                    manage.assert_called_once()
                    self.assertEqual(manage.call_args.args[0], "install")
