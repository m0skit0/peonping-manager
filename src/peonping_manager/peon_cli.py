"""Changes delegated to the Peon Ping CLI."""

import os
import math
import subprocess
from pathlib import Path

from .catalog import SAFE_NAME
from .local import inventory, is_paused, read_json


def toggle_pause(*, data: Path, executable: str, cwd: Path) -> bool:
    """Toggle the installation-wide pause state and return the verified state."""
    data = data.resolve()
    if not (data / "packs").is_dir():
        raise ValueError(f"No Peon Ping packs directory found at {data / 'packs'}.")
    target_paused = not is_paused(data)
    command = "pause" if target_paused else "resume"
    env = os.environ.copy()
    env["CLAUDE_PEON_DIR"] = str(data)
    env["NO_COLOR"] = "1"
    try:
        result = subprocess.run([executable, command], text=True, capture_output=True,
                                cwd=cwd, env=env, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError(f"Peon Ping {command} failed or timed out: {exc}") from exc
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()
        raise ValueError(f"Peon Ping {command} failed: {detail or f'exit {result.returncode}'}")
    if is_paused(data) != target_paused:
        raise ValueError(f"Peon Ping {command} was not confirmed.")
    return target_paused


def set_volume(volume: float, *, data: Path, config: Path, executable: str, cwd: Path) -> dict:
    """Set volume through Peon and return the verified effective configuration."""
    if not math.isfinite(volume) or not 0 <= volume <= 1:
        raise ValueError("Volume must be between 0 and 1.")
    project = cwd / ".claude/hooks/peon-ping/config.json"
    expected = project if project.is_file() else data / "config.json"
    if os.path.abspath(config) != os.path.abspath(expected):
        raise ValueError("The effective configuration changed. Restart the manager before changing volume.")
    read_json(config)
    env = os.environ.copy()
    env["CLAUDE_PEON_DIR"] = str(data)
    env["NO_COLOR"] = "1"
    try:
        result = subprocess.run([executable, "volume", f"{volume:.2f}"], text=True,
                                capture_output=True, cwd=cwd, env=env, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError(f"Volume command failed or timed out: {exc}. Refresh to check state.") from exc
    if result.returncode:
        raise ValueError(f"Volume command failed: {(result.stderr or result.stdout).strip() or result.returncode}")
    updated = read_json(config)
    value = updated.get("volume")
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) or abs(value - volume) > 0.001):
        raise ValueError("Volume change was not confirmed in the effective configuration.")
    return updated


def manage_pack(action: str, name: str, *, data: Path, config: Path,
                executable: str, cwd: Path, registry_names: set[str],
                confirmed: bool = False) -> str:
    if action not in ("install", "remove", "use"):
        raise ValueError("Unsupported pack action.")
    if not SAFE_NAME.fullmatch(name) or name in (".", "..") or name.startswith("-"):
        raise ValueError("Unsafe pack name.")
    packs, _, _ = inventory(data, config)
    if action == "install":
        if name not in registry_names:
            raise ValueError("This pack is not in the registry.")
        if name in packs:
            raise ValueError("This pack is already installed.")
    elif action == "use":
        if name not in packs:
            raise ValueError("This pack is not installed.")
        if packs[name].draft:
            raise ValueError("Cannot activate an unapproved draft pack.")
        if packs[name].partial or not packs[name].sounds:
            raise ValueError("Cannot activate an incomplete pack or one with no readable sounds.")
        read_json(config)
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
    if action == "use":
        updated = read_json(config)
        if updated.get("default_pack", updated.get("active_pack", "peon")) != name:
            raise ValueError("Activation was not confirmed in the effective configuration.")
        return f"Activated {name} as the default pack."
    if name in packs or (data / "packs" / name).exists():
        raise ValueError("Removal was not completed; the pack directory still exists.")
    return f"Uninstalled {name}."
