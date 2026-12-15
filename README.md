# Peon Ping Manager

A terminal interface for managing [Peon Ping](https://peonping.com/) sound packs. Browse and filter registry and installed packs, inspect their sounds, and install, uninstall, or activate packs.

The detail pane also shows author, registry-reported size in KiB, and trust tier when available.

![Peon Ping Manager showing installed sound packs and pack details](assets/peonping-manager.png)

## Install a release

Python 3.11+ and an existing `peon` installation are required. See the
[Peon Ping website](https://peonping.com/) for installation instructions.

With `curl` and [pipx](https://pipx.pypa.io/stable/installation/) installed,
install or upgrade to the latest stable GitHub release:

```sh
curl -fsSL https://raw.githubusercontent.com/m0skit0/peonping-manager/main/install.sh | bash
```

The script uses `pipx install --force` and does not install Peon Ping itself.
You can inspect `install.sh` before running it. If the command is not found
after installation, run `pipx ensurepath` and restart your shell.

Alternatively, download the
`.whl` file from the desired [GitHub Release](https://github.com/m0skit0/peonping-manager/releases).

Then install and run it:

```sh
pipx install ./peonping_manager-<version>-py3-none-any.whl
peonping-manager
```

Replace `<version>` with the downloaded wheel's version.

To upgrade, download the new wheel and run
`pipx install --force ./peonping_manager-<version>-py3-none-any.whl`.

To remove the application, run `pipx uninstall peonping-manager`.

Neither operation installs or removes Peon Ping itself.

## Development

For an editable installation from a checkout:

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -e .
peonping-manager
```

Use `peonping-manager --peon-dir /path/to/peon-ping` to select an existing data directory.

The working directory determines whether Peon Ping's project-local config is used. The active-pack bar shows the effective configuration's scope and path.

Use `/` to focus the pack filter, Tab to reach the language, tag, and status filters, arrow keys to navigate, `i` to install, `u` to uninstall, `r` to refresh, and `Ctrl+Q` to quit with confirmation.

Open Help from the main menu, press `F1`, or press `?` outside a text field to see the shortcuts.

Choose **Global volume** from the main menu to adjust volume for all packs. Click or drag the slider, or use the arrow keys, then choose Apply. When a project-local configuration is active, its volume is changed instead of the installation-wide configuration.

Choose **Toggle Peon Ping** from the main menu to pause or resume Peon Ping for the installation. The bottom bar shows whether Peon Ping is active or paused. Press `r` to refresh it after a change made outside the manager.

Right-click a pack to open its install, uninstall, and activate context menu. Unavailable actions are disabled; Escape closes the menu.

The pack filter searches names, descriptions, and tags. Language filtering matches codes such as `en`, including regional variants such as `en-US`; packs without language metadata are excluded while the filter is set.

The tag dropdown searches available tags and filters by one selected tag. Tags from registry and local manifests are normalized to lowercase kebab-case; select “All tags” or press `c` outside a text field to clear the tag filter. All filters work together.

Uninstall requires confirmation and may remove the pack from Peon Ping's rotation; the active/default pack is protected.

The registry is cached under `$XDG_CACHE_HOME/peonping-manager` (or `~/.cache/peonping-manager`) for offline use.

Installed pack details come from the local manifest. For available packs, sound details are fetched on demand from GitHub and checked against the registry checksum when provided. Successfully fetched manifests are cached in memory for the session.

If retrieval fails, the detail pane shows any registry preview filenames and count; the preview may be incomplete. Refresh the inventory to retry failed requests.

Press `a` or Enter, or double-click an installed pack, to set it as the default (shown as active in the pack list and the bar below it). Double-clicking an uninstalled pack installs it without activating it. A single click only selects the pack.

For an available pack, confirm to install it first and then activate it; activation is skipped if installation fails. Rotation, session overrides, and bindings can still select a different pack for playback; activation does not change those settings.

You can queue multiple installs, confirmed uninstalls, and activations while an operation is running. They run one at a time; rows show `queued` or `running`, and notifications report progress and results.

The queue is held in memory; quitting while work is running or queued warns that queued operations will be lost.

## Tests

```sh
PYTHONPATH=src python -m unittest discover -s tests
```

See [PLAN.md](PLAN.md) for the remaining project plan.

## License

This project is licensed under the [GNU General Public License, version 3](LICENSE).
