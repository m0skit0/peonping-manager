import hashlib
import io
import json
import unittest
from urllib.error import URLError
from urllib.request import Request

from peonping_manager.catalog import (
    MAX_MANIFEST_BYTES, _GitHubRedirects, load_remote_sounds, manifest_source,
)


class RemoteManifestTests(unittest.TestCase):
    def setUp(self):
        self.raw = json.dumps({"categories": {"task.complete": {
            "sounds": [{"file": "sounds/done.wav", "label": "Done"}]}}}).encode()
        self.item = {"source_repo": "owner/repo", "source_ref": "v1",
                     "source_path": ".", "manifest_sha256": hashlib.sha256(self.raw).hexdigest()}
        self.source = manifest_source(self.item)

    def test_fetch_and_verify(self):
        requests = []
        def open_manifest(url, timeout):
            requests.append((url, timeout))
            return io.BytesIO(self.raw)
        sounds = load_remote_sounds(self.source, opener=open_manifest)
        self.assertEqual(requests, [("https://raw.githubusercontent.com/owner/repo/v1/openpeon.json", 10)])
        self.assertEqual((sounds[0].category, sounds[0].filename, sounds[0].label),
                         ("task.complete", "sounds/done.wav", "Done"))

    def test_rejects_bad_coordinates_and_redirects(self):
        for field, value in (("source_repo", "evil.example/../x"),
                             ("source_ref", "../main"), ("source_path", "../x"),
                             ("manifest_sha256", "bad")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                manifest_source({**self.item, field: value})
        with self.assertRaises(ValueError):
            _GitHubRedirects().redirect_request(Request("https://raw.githubusercontent.com/a/b"),
                                                None, 302, "", {}, "https://example.com/")

    def test_hash_size_and_structure_validation(self):
        with self.assertRaisesRegex(ValueError, "checksum"):
            load_remote_sounds(self.source, opener=lambda *a, **k: io.BytesIO(b"{}"))
        no_hash = (*self.source[:3], "")
        for raw in (b"{", b'{"categories":[]}', b'{"categories":{"x":{"sounds":[1]}}}'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                load_remote_sounds(no_hash, opener=lambda *a, **k: io.BytesIO(raw))
        with self.assertRaisesRegex(ValueError, "too large"):
            load_remote_sounds(no_hash, opener=lambda *a, **k: io.BytesIO(b"x" * (MAX_MANIFEST_BYTES + 1)))

    def test_network_failure_propagates(self):
        def offline(*args, **kwargs):
            raise URLError("offline")
        with self.assertRaises(OSError):
            load_remote_sounds(self.source, opener=offline)
