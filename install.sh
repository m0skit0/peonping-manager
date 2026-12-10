#!/usr/bin/env bash
set -euo pipefail

for command in curl python3 pipx; do
    if ! command -v "$command" >/dev/null 2>&1; then
        printf 'Error: %s is required. See https://github.com/m0skit0/peonping-manager#install-a-release\n' "$command" >&2
        exit 1
    fi
done

if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
    printf 'Error: Python 3.11 or newer is required.\n' >&2
    exit 1
fi

release_file=$(mktemp)
trap 'rm -f "$release_file"' EXIT

printf 'Looking up the latest stable release...\n'
curl --fail --silent --show-error --location \
    https://api.github.com/repos/m0skit0/peonping-manager/releases/latest \
    --output "$release_file"

wheel_url=$(python3 - "$release_file" <<'PY'
import json
import re
import sys

try:
    with open(sys.argv[1], encoding="utf-8") as release_file:
        release = json.load(release_file)
    assets = [
        asset["browser_download_url"]
        for asset in release["assets"]
        if re.fullmatch(r"peonping_manager-[^-]+-py3-none-any\.whl", asset["name"])
    ]
    if len(assets) != 1:
        raise ValueError("expected exactly one application wheel")
    print(assets[0])
except (KeyError, TypeError, ValueError, OSError) as exc:
    sys.exit(f"Error: could not find a release wheel: {exc}")
PY
)

printf 'Installing with pipx...\n'
pipx install --force "$wheel_url"
printf 'Done. Run peonping-manager to start. Peon Ping must be installed separately.\n'
