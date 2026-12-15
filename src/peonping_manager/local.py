"""Discover Peon Ping's data and inspect it without making changes."""

import json
import os
import shutil
from pathlib import Path

from .models import Pack, Sound, normalize_tags


def discover(peon_dir: Path | None = None, *, cwd: Path | None = None,
             env: dict[str, str] | None = None, executable: str | None = None) -> tuple[Path, Path, str]:
    env = os.environ if env is None else env
    cwd = Path.cwd() if cwd is None else cwd
    executable = executable or shutil.which("peon", path=env.get("PATH"))
    if not executable:
        raise ValueError("Peon Ping's 'peon' command was not found on PATH.")
    home = Path(env.get("HOME", str(Path.home()))).expanduser()
    invoked = Path(os.path.abspath(executable)).parent
    script_dir = Path(executable).resolve().parent
    initial = Path(peon_dir or env.get("CLAUDE_PEON_DIR") or script_dir).expanduser()
    # Peon falls back if the requested data directory has no packs directory.
    hooks = Path(env.get("CLAUDE_CONFIG_DIR") or home / ".claude") / "hooks/peon-ping"
    fallback = home / ".openpeon"
    if (initial / "packs").is_dir():
        data = initial
    elif peon_dir is not None:
        raise ValueError(f"No packs directory found in {initial}.")
    else:
        candidates = ([invoked] if not env.get("CLAUDE_PEON_DIR") else []) + [hooks, fallback]
        data = next((p for p in candidates if (p / "packs").is_dir()), fallback)
    if not (data / "packs").is_dir():
        raise ValueError(f"No Peon Ping packs directory found at {data / 'packs'}.")
    project_config = cwd / ".claude/hooks/peon-ping/config.json"
    config = project_config if project_config.is_file() else data / "config.json"
    return data, config, executable


def is_paused(data: Path) -> bool:
    return (data / ".paused").is_file()


def read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"Cannot read {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Expected a JSON object in {path}.")
    return data


def manifest_sounds(manifest: dict) -> list[Sound]:
    sounds = []
    categories = manifest.get("categories", {})
    if not isinstance(categories, dict):
        return sounds
    for category, info in sorted(categories.items()):
        if not isinstance(info, dict) or not isinstance(info.get("sounds", []), list):
            continue
        for item in info.get("sounds", []):
            if isinstance(item, dict) and isinstance(item.get("file"), str):
                sounds.append(Sound(category, item["file"], str(item.get("label") or "")))
    return sounds


def inventory(data: Path, config_path: Path) -> tuple[dict[str, Pack], dict, list[str]]:
    warnings = []
    try:
        config = read_json(config_path)
    except ValueError as exc:
        config = {}
        warnings.append(str(exc))
    default = config.get("default_pack", config.get("active_pack", "peon"))
    packs = {}
    for directory in sorted((data / "packs").iterdir()):
        if not directory.is_dir():
            continue
        manifest_path = next((directory / n for n in ("openpeon.json", "manifest.json")
                              if (directory / n).is_file()), None)
        if manifest_path is None:
            continue
        try:
            manifest = read_json(manifest_path)
        except ValueError as exc:
            warnings.append(str(exc))
            continue
        sounds = manifest_sounds(manifest)
        root = directory.resolve()
        def missing(sound: Sound) -> bool:
            # Peon looks up bare filenames in sounds/ and other paths at the pack root.
            base = directory if "/" in sound.filename else directory / "sounds"
            path = (base / sound.filename).resolve()
            return not path.is_relative_to(root) or not path.is_file()
        packs[directory.name] = Pack(
            name=directory.name,
            display_name=str(manifest.get("display_name") or manifest.get("name") or directory.name),
            description=str(manifest.get("description") or ""),
            language=str(manifest.get("language") or ""),
            tags=normalize_tags(manifest.get("tags")),
            sound_count=len(sounds), installed=True, default=directory.name == default,
            partial=any(missing(s) for s in sounds), draft=bool(manifest.get("x_openpeon_draft")),
            sounds=sounds,
        )
    return packs, config, warnings
