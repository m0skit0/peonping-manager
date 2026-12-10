import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "install.sh"
WHEEL = "https://github.com/m0skit0/peonping-manager/releases/download/v1/peonping_manager-1-py3-none-any.whl"


class InstallerTests(unittest.TestCase):
    def run_installer(self, assets, curl_status=0, pipx_status=0):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "release.json").write_text(json.dumps({"assets": assets}))
            (root / "curl").write_text(
                '#!/bin/sh\n'
                'while [ "$1" != "--output" ]; do shift; done\n'
                'cp "$RELEASE" "$2"\n'
                'exit "$CURL_STATUS"\n'
            )
            (root / "pipx").write_text(
                '#!/bin/sh\nprintf "%s\\n" "$@" > "$PIPX_ARGS"\nexit "$PIPX_STATUS"\n'
            )
            for name in ("curl", "pipx"):
                (root / name).chmod(0o755)
            env = dict(os.environ, PATH=f"{root}:{os.environ['PATH']}",
                       RELEASE=str(root / "release.json"),
                       PIPX_ARGS=str(root / "args"),
                       CURL_STATUS=str(curl_status), PIPX_STATUS=str(pipx_status))
            result = subprocess.run(
                ["bash"], input=SCRIPT.read_text(), text=True,
                capture_output=True, env=env,
            )
            args = (root / "args").read_text().splitlines() if (root / "args").exists() else []
            return result, args

    def test_installs_release_wheel_when_piped_to_bash(self):
        result, args = self.run_installer([
            {"name": "peonping_manager-1-py3-none-any.whl", "browser_download_url": WHEEL},
            {"name": "peonping_manager-1.tar.gz", "browser_download_url": "ignored"},
        ])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(args, ["install", "--force", WHEEL])

    def test_missing_wheel_does_not_install(self):
        result, args = self.run_installer([])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("could not find a release wheel", result.stderr)
        self.assertEqual(args, [])

    def test_download_failure_does_not_install(self):
        result, args = self.run_installer([], curl_status=22)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(args, [])

    def test_pipx_failure_is_not_reported_as_success(self):
        result, _ = self.run_installer([
            {"name": "peonping_manager-1-py3-none-any.whl", "browser_download_url": WHEEL},
        ], pipx_status=1)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("Done.", result.stdout)


if __name__ == "__main__":
    unittest.main()
