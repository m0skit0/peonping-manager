import json
import tempfile
import unittest
from http.client import IncompleteRead, RemoteDisconnected
from pathlib import Path
from unittest.mock import MagicMock, patch

from peonping_manager.catalog import load_registry, merge, parse_registry
from peonping_manager.local import discover, inventory


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.data = self.root / "peon"
        (self.data / "packs/custom/sounds").mkdir(parents=True)
        (self.data / "packs/custom/sounds/a.wav").write_bytes(b"audio")
        (self.data / "packs/custom/openpeon.json").write_text(json.dumps({
            "display_name": "Custom", "categories": {"task.complete": {
                "sounds": [{"file": "sounds/a.wav", "label": "Done"},
                           {"file": "sounds/missing.wav"}]}}}))
        (self.data / "config.json").write_text('{"default_pack":"custom"}')

    def test_discovery_and_project_config(self):
        cwd = self.root / "project"
        config = cwd / ".claude/hooks/peon-ping/config.json"
        config.parent.mkdir(parents=True)
        config.write_text("{}")
        data, selected, _ = discover(self.data, cwd=cwd, env={}, executable="/usr/bin/peon")
        self.assertEqual(data, self.data)
        self.assertEqual(selected, config)

    def test_override_must_exist(self):
        with self.assertRaisesRegex(ValueError, "No packs directory"):
            discover(self.root / "missing", env={}, executable="/usr/bin/peon")

    def test_discovery_respects_symlink_and_environment(self):
        launcher = self.root / "bin/peon"
        launcher.parent.mkdir()
        script = self.data / "peon.sh"
        script.touch()
        launcher.symlink_to(script)
        data, config, _ = discover(cwd=self.root, env={"HOME": str(self.root)}, executable=str(launcher))
        self.assertEqual(data, self.data)
        self.assertEqual(config, self.data / "config.json")

    def test_inventory_and_merge(self):
        packs, _, warnings = inventory(self.data, self.data / "config.json")
        self.assertFalse(warnings)
        self.assertTrue(packs["custom"].default)
        self.assertTrue(packs["custom"].partial)
        self.assertEqual(packs["custom"].sounds[0].label, "Done")
        merged = merge([{"name": "other", "display_name": "Other", "sound_count": 5}], packs)
        self.assertEqual([p.name for p in merged], ["custom", "other"])
        self.assertFalse(merged[1].installed)

    def test_invalid_manifest_does_not_hide_other_packs(self):
        bad = self.data / "packs/broken"
        bad.mkdir()
        (bad / "openpeon.json").write_text("{")
        packs, _, warnings = inventory(self.data, self.data / "config.json")
        self.assertIn("custom", packs)
        self.assertTrue(warnings)

    def test_inventory_accepts_bare_sound_filenames(self):
        manifest = self.data / "packs/custom/openpeon.json"
        manifest.write_text(json.dumps({"categories": {"task.complete": {
            "sounds": [{"file": "a.wav"}, {"file": "sounds/a.wav"}]}}}))
        packs, _, _ = inventory(self.data, self.data / "config.json")
        self.assertFalse(packs["custom"].partial)

    def test_merge_preserves_local_description_when_registry_has_none(self):
        manifest = self.data / "packs/custom/openpeon.json"
        manifest.write_text('{"description": "Local details"}')
        packs, _, _ = inventory(self.data, self.data / "config.json")
        self.assertEqual(packs["custom"].description, "Local details")
        for item in ({"name": "custom"}, {"name": "custom", "description": ""}):
            with self.subTest(item=item):
                self.assertEqual(merge([item], packs)[0].description, "Local details")
        self.assertEqual(merge([{"name": "custom", "description": "Registry details"}],
                               packs)[0].description, "Registry details")

    def test_tags_are_normalized_and_merged(self):
        manifest = self.data / "packs/custom/openpeon.json"
        manifest.write_text(json.dumps({"tags": ["Sci Fi", "OVER_WATCH", "", 42]}))
        packs, _, _ = inventory(self.data, self.data / "config.json")
        self.assertEqual(packs["custom"].tags, ("sci-fi", "over-watch"))
        merged = merge([{"name": "custom", "tags": ["SCI-FI", "  Voice  Acting ", None]}], packs)
        self.assertEqual(merged[0].tags, ("sci-fi", "over-watch", "voice-acting"))

    def test_registry_cache_offline(self):
        cache = self.root / "cache/registry.json"
        cache.parent.mkdir()
        cache.write_text('{"packs":[{"name":"cached"}]}')
        with patch("peonping_manager.catalog.urlopen"):
            def offline(*args, **kwargs):
                raise OSError("offline")
            packs, status = load_registry(cache, opener=offline)
        self.assertEqual(packs[0]["name"], "cached")
        self.assertIn("cached", status)

    def test_interrupted_registry_response_uses_cache_without_overwriting_it(self):
        cache = self.root / "cache/registry.json"
        cache.parent.mkdir()
        cached = b'{"packs":[{"name":"cached"}]}'
        cache.write_bytes(cached)
        for error in (IncompleteRead(b'{"packs":[{"name":"partial"}]}', 10),
                      RemoteDisconnected("connection closed")):
            with self.subTest(error=type(error).__name__):
                response = MagicMock()
                response.__enter__.return_value = response
                response.read.side_effect = error
                packs, status = load_registry(cache, opener=lambda *args, **kwargs: response)
                self.assertEqual([pack["name"] for pack in packs], ["cached"])
                self.assertIn("Offline: using cached registry", status)
                self.assertEqual(cache.read_bytes(), cached)

    def test_interrupted_registry_response_without_usable_cache(self):
        cache = self.root / "cache/registry.json"
        for cached in (None, b"invalid json"):
            with self.subTest(cached=cached):
                if cached is not None:
                    cache.parent.mkdir(exist_ok=True)
                    cache.write_bytes(cached)
                response = MagicMock()
                response.__enter__.return_value = response
                response.read.side_effect = IncompleteRead(b'{"packs":[]}', 10)
                packs, status = load_registry(cache, opener=lambda *args, **kwargs: response)
                self.assertEqual(packs, [])
                self.assertIn("Registry unavailable:", status)
                if cached is not None:
                    self.assertEqual(cache.read_bytes(), cached)

    def test_registry_rejects_bad_names(self):
        packs = parse_registry(b'{"packs":[{"name":"../bad"},{"name":"ok"},{"name":".."}]}')
        self.assertEqual([p["name"] for p in packs], ["ok"])


if __name__ == "__main__":
    unittest.main()
