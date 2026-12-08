# Peon Ping Manager

A terminal interface for managing Peon Ping sound packs. Browse and filter registry and installed packs, inspect their sounds, and install, uninstall, or activate packs.

The detail pane also shows author, registry-reported size in KiB, and trust tier when available.

## Install a release

Python 3.11+ and an existing `peon` installation are required.
Install [pipx](https://pipx.pypa.io/stable/installation/) and download the
`.whl` file from the desired [GitHub Release](https://github.com/m0skit0/peonping-manager/releases).
Then install and run it:

```sh
pipx install ./peonping_manager-<version>-py3-none-any.whl
peonping-manager
```

Replace `<version>` with the downloaded wheel's version. To upgrade, download
the new wheel and run `pipx install --force ./peonping_manager-<version>-py3-none-any.whl`.
To remove the application, run `pipx uninstall peonping-manager`. Neither
operation installs or removes Peon Ping itself.

## Development

For an editable installation from a checkout:

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -e .
peonping-manager
```

Use `peonping-manager --peon-dir /path/to/peon-ping` to select an existing data directory. The working directory determines whether Peon Ping's project-local config is used. The active-pack bar shows the effective configuration's scope and path.

Use `/` to focus the pack filter, Tab to reach the language and status filters, arrow keys to navigate, `i` to install, `u` to uninstall, `r` to refresh, and `Ctrl+Q` to quit with confirmation. The pack filter searches names, descriptions, and tags. Language filtering matches codes such as `en`, including regional variants such as `en-US`; packs without language metadata are excluded while the filter is set. Uninstall requires confirmation and may remove the pack from Peon Ping's rotation; the active/default pack is protected. The registry is cached under `$XDG_CACHE_HOME/peonping-manager` (or `~/.cache/peonping-manager`) for offline use.

Installed pack details come from the local manifest. For available packs, sound details are fetched on demand from GitHub and checked against the registry checksum when provided. Successfully fetched manifests are cached in memory for the session. If retrieval fails, the detail pane shows any registry preview filenames and count; the preview may be incomplete. Refresh the inventory to retry failed requests.

Press `a` or Enter, or double-click an installed pack, to set it as the default (shown as active in the pack list and the bar below it). A single click only selects the pack. For an available pack, confirm to install it first and then activate it; activation is skipped if installation fails. Rotation, session overrides, and bindings can still select a different pack for playback; activation does not change those settings.

You can queue multiple installs, confirmed uninstalls, and activations while an operation is running. They run one at a time; rows show `queued` or `running`, and notifications report progress and results. The queue is held in memory; quitting while work is running or queued warns that queued operations will be lost.

## Tests

```sh
PYTHONPATH=src python -m unittest discover -s tests
```

## Creating a release

1. Develop on `develop`, then merge the release-ready changes into `main`.
2. Set the version in `pyproject.toml` and update [CHANGELOG.md](CHANGELOG.md).
   Follow the versioning policy in [AGENTS.md](AGENTS.md).
3. Before tagging, run the tests and packaging checks:

   ```sh
   python -m pip install build twine
   python -m unittest discover -s tests
   python -m build
   python -m twine check dist/*
   python scripts/check_distribution.py dist wheel
   python scripts/check_distribution.py dist sdist
   ```

   Use a clean `dist/` directory so it contains only the intended version.
4. On the release commit on `main`, create and push a matching tag, for example
   `git tag v0.1.0` and `git push origin v0.1.0`. For a release candidate use
   a Python-compatible version and matching tag, such as `0.2.0rc1` and
   `v0.2.0rc1`.
5. The GitHub Actions workflow tests the project and both built artifacts before
   creating a GitHub Release. It rejects a tag that does not match the package
   version or whose commit is not reachable from `main`. Prereleases are marked
   accordingly. Confirm the release has both a wheel and a source archive, and
   review its generated release notes against `CHANGELOG.md`.

The workflow creates a new release and does not replace an existing one. If it
fails, investigate the Actions logs and rerun it when appropriate; do not move
an already published release tag.

See [PLAN.md](PLAN.md) for the remaining project plan.

## License

This project is licensed under the [GNU General Public License, version 3](LICENSE).
