"""Safe pack mutations delegated to the Peon Ping CLI."""

import os
import subprocess
from pathlib import Path

from .catalog import SAFE_NAME
from .local import inventory, read_json


def manage_pack(action: str, name: str, *, data: Path, config: Path,
                executable: str, cwd: Path, registry_names: set[str],
                confirmed: bool = False) -> str:
    if action not in ("install", "remove"):
        raise ValueError("Unsupported pack action.")
    if not SAFE_NAME.fullmatch(name) or name in (".", "..") or name.startswith("-"):
        raise ValueError("Unsafe pack name.")
    packs, _, _ = inventory(data, config)
    if action == "install":
        if name not in registry_names:
            raise ValueError("This pack is not in the registry.")
        if name in packs:
            raise ValueError("This pack is already installed.")
    else:
        # Refuse to guess the active pack if either config cannot be read.
        effective = read_json(config)
        global_config = read_json(data / "config.json")
        if not confirmed:
            raise ValueError("Removal requires confirmation.")
        if name not in packs:
            raise ValueError("This pack is not installed.")
        defaults = {cfg.get("default_pack", cfg.get("active_pack", "peon"))
                    for cfg in (effective, global_config)}
        if name in defaults:
            raise ValueError("Cannot remove the active/default pack. Switch packs first.")
        if len(packs) <= 1:
            raise ValueError("Cannot remove the last installed pack.")
    env = os.environ.copy()
    env["CLAUDE_PEON_DIR"] = str(data)
    env["NO_COLOR"] = "1"
    try:
        result = subprocess.run(
            [executable, "packs", action, name], input="y\n" if action == "remove" else "",
            text=True, capture_output=True, cwd=cwd, env=env, timeout=300, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError(f"Peon command failed or timed out: {exc}. Refresh to check state.") from exc
    packs, _, _ = inventory(data, config)
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()
        raise ValueError(f"Peon command failed: {detail or f'exit {result.returncode}'}")
    if action == "install":
        pack = packs.get(name)
        if pack is None:
            raise ValueError("Installation did not produce a readable pack. Check Peon output and retry.")
        if pack.partial or not pack.sounds:
            raise ValueError("Installation is incomplete or has no readable sounds. Retry or inspect the pack.")
        return f"Installed {name}."
    if name in packs or (data / "packs" / name).exists():
        raise ValueError("Removal was not completed; the pack directory still exists.")
    return f"Uninstalled {name}."
