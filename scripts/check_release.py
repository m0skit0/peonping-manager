"""Validate a release tag against the package version."""

import os
from pathlib import Path
import tomllib

from packaging.version import Version


tag = os.environ["TAG"]
with Path("pyproject.toml").open("rb") as file:
    version = tomllib.load(file)["project"]["version"]
if tag != f"v{version}":
    raise SystemExit(f"Release tag {tag!r} does not match package version {version!r}")

parsed = Version(version)
if str(parsed) != version:
    raise SystemExit(f"Package version {version!r} must be normalized")
with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as file:
    print(f"prerelease={'true' if parsed.is_prerelease or parsed.is_devrelease else 'false'}", file=file)
