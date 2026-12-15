import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from peonping_manager.peon_cli import manage_pack, set_volume


class ManageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = Path(self.tmp.name)
        (self.data / "packs").mkdir()
        self.config = self.data / "config.json"
        self.config.write_text('{"default_pack":"base"}')
        self.make_pack("base")
        self.args = dict(data=self.data, config=self.config, executable="/usr/bin/peon",
                         cwd=self.data, registry_names={"new"})

    def make_pack(self, name, missing=False):
        root = self.data / "packs" / name
        root.mkdir()
        (root / "sounds").mkdir()
        (root / "openpeon.json").write_text(json.dumps({
            "categories": {"task.complete": {"sounds": [{"file": "sounds/a.wav"}]}}}))
        if not missing:
            (root / "sounds/a.wav").write_bytes(b"audio")

    def test_volume_uses_cli_and_verifies_effective_config(self):
        args = {key: value for key, value in self.args.items() if key != "registry_names"}
        def run(command, **kwargs):
            self.assertEqual(command, ["/usr/bin/peon", "volume", "0.55"])
            self.assertEqual(kwargs["env"]["CLAUDE_PEON_DIR"], str(self.data))
            self.config.write_text('{"default_pack":"base","volume":0.55}')
            return subprocess.CompletedProcess(command, 0, "", "")
        with patch("peonping_manager.peon_cli.subprocess.run", side_effect=run):
            self.assertEqual(set_volume(0.55, **args)["volume"], 0.55)
        with patch("peonping_manager.peon_cli.subprocess.run",
                   return_value=subprocess.CompletedProcess([], 0, "", "")):
            with self.assertRaisesRegex(ValueError, "not confirmed"):
                set_volume(0.6, **args)

    def test_volume_refuses_unreadable_or_changed_config(self):
        args = {key: value for key, value in self.args.items() if key != "registry_names"}
        self.config.write_text("invalid")
        with patch("peonping_manager.peon_cli.subprocess.run") as run:
            with self.assertRaisesRegex(ValueError, "Cannot read"):
                set_volume(0.5, **args)
            self.config.write_text("{}")
            project = self.data / ".claude/hooks/peon-ping/config.json"
            project.parent.mkdir(parents=True)
            project.write_text("{}")
            with self.assertRaisesRegex(ValueError, "configuration changed"):
                set_volume(0.5, **args)
            run.assert_not_called()

    def test_install_verifies_success_and_arguments(self):
        def run(*args, **kwargs):
            self.make_pack("new")
            self.assertEqual(args[0], ["/usr/bin/peon", "packs", "install", "new"])
            self.assertEqual(kwargs["env"]["CLAUDE_PEON_DIR"], str(self.data))
            return subprocess.CompletedProcess(args[0], 0, "", "")
        with patch("peonping_manager.peon_cli.subprocess.run", side_effect=run):
            self.assertEqual(manage_pack("install", "new", **self.args), "Installed new.")

    def test_partial_download_is_not_success(self):
        def run(*args, **kwargs):
            self.make_pack("new", missing=True)
            return subprocess.CompletedProcess(args[0], 0, "", "")
        with patch("peonping_manager.peon_cli.subprocess.run", side_effect=run):
            with self.assertRaisesRegex(ValueError, "incomplete"):
                manage_pack("install", "new", **self.args)

    def test_remove_requires_confirmation_and_protects_default(self):
        self.make_pack("other")
        with patch("peonping_manager.peon_cli.subprocess.run") as run:
            with self.assertRaisesRegex(ValueError, "confirmation"):
                manage_pack("remove", "other", **self.args)
            with self.assertRaisesRegex(ValueError, "active/default"):
                manage_pack("remove", "base", confirmed=True, **self.args)
            run.assert_not_called()

    def test_removal_passes_confirmation_after_user_agrees(self):
        self.make_pack("other")
        def run(*args, **kwargs):
            import shutil
            self.assertEqual(kwargs["input"], "y\n")
            shutil.rmtree(self.data / "packs/other")
            return subprocess.CompletedProcess(args[0], 0, "", "")
        with patch("peonping_manager.peon_cli.subprocess.run", side_effect=run):
            self.assertEqual(manage_pack("remove", "other", confirmed=True, **self.args),
                             "Uninstalled other.")

    def test_failed_or_cancelled_removal_is_not_success(self):
        self.make_pack("other")
        with patch("peonping_manager.peon_cli.subprocess.run",
                   return_value=subprocess.CompletedProcess([], 0, "Cancelled.", "")):
            with self.assertRaisesRegex(ValueError, "not completed"):
                manage_pack("remove", "other", confirmed=True, **self.args)

    def test_untrusted_or_unknown_pack_rejected(self):
        with patch("peonping_manager.peon_cli.subprocess.run") as run:
            for name in ("../bad", "--all", "unknown"):
                with self.assertRaises(ValueError):
                    manage_pack("install", name, **self.args)
            run.assert_not_called()

    def test_activate_uses_cli_and_verifies_config(self):
        self.make_pack("other")
        def run(*args, **kwargs):
            self.assertEqual(args[0], ["/usr/bin/peon", "packs", "use", "other"])
            self.config.write_text('{"default_pack":"other","volume":0.5}')
            return subprocess.CompletedProcess(args[0], 0, "", "")
        with patch("peonping_manager.peon_cli.subprocess.run", side_effect=run):
            self.assertEqual(manage_pack("use", "other", **self.args),
                             "Activated other as the default pack.")
        self.assertEqual(json.loads(self.config.read_text())["volume"], 0.5)

    def test_activate_rejects_missing_and_unverified_result(self):
        with self.assertRaisesRegex(ValueError, "not installed"):
            manage_pack("use", "missing", **self.args)
        self.make_pack("other")
        with patch("peonping_manager.peon_cli.subprocess.run",
                   return_value=subprocess.CompletedProcess([], 0, "", "")):
            with self.assertRaisesRegex(ValueError, "not confirmed"):
                manage_pack("use", "other", **self.args)

    def test_activate_rejects_pack_without_readable_sounds(self):
        self.make_pack("other")
        (self.data / "packs/other/openpeon.json").write_text('{"categories": {}}')
        with patch("peonping_manager.peon_cli.subprocess.run") as run:
            with self.assertRaisesRegex(ValueError, "no readable sounds"):
                manage_pack("use", "other", **self.args)
            run.assert_not_called()
