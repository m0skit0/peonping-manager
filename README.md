# Peon Ping Manager

A work-in-progress terminal interface for Peon Ping. Browse and filter registry and installed packs, inspect locally installed sounds, and install or uninstall packs. Activation and remote sound details are not implemented yet.

## Requirements and running

Python 3.11+ and an existing `peon` installation are required.

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -e .
peonping-manager
```

Use `peonping-manager --peon-dir /path/to/peon-ping` to select an existing data directory. The working directory determines whether Peon Ping's project-local config is used. The effective config path is displayed in the UI.

Use `/` to focus the pack filter, Tab to reach the language and status filters, arrow keys to navigate, `i` to install, `u` to uninstall, `r` to refresh, and `q` to quit. Uninstall requires confirmation and may remove the pack from Peon Ping's rotation; the active/default pack is protected. Language filtering matches codes such as `en`, including regional variants such as `en-US`; packs without language metadata are excluded while the filter is set. The registry is cached under `$XDG_CACHE_HOME/peonping-manager` (or `~/.cache/peonping-manager`) for offline use. The default pack is not necessarily the pack used for every sound: Peon Ping's rotation and bindings can override it.

## Tests

```sh
PYTHONPATH=src python -m unittest discover -s tests
```

See [PLAN.md](PLAN.md) for the full implementation plan.
