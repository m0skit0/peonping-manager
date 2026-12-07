"""Registry retrieval, caching, and local/remote inventory merging."""

import json
import os
import re
import tempfile
from pathlib import Path
from urllib.request import urlopen

from .models import Pack

REGISTRY_URL = "https://peonping.github.io/registry/index.json"
SAFE_NAME = re.compile(r"^[A-Za-z0-9._-]+$")


def parse_registry(raw: bytes) -> list[dict]:
    obj = json.loads(raw)
    if not isinstance(obj, dict) or not isinstance(obj.get("packs"), list):
        raise ValueError("Invalid registry: expected a packs list")
    result = []
    for pack in obj["packs"]:
        if (isinstance(pack, dict) and isinstance(pack.get("name"), str)
                and SAFE_NAME.fullmatch(pack["name"]) and pack["name"] not in (".", "..")):
            result.append(pack)
    return result


def load_registry(cache: Path, *, opener=urlopen) -> tuple[list[dict], str]:
    try:
        with opener(REGISTRY_URL, timeout=10) as response:
            raw = response.read()
        packs = parse_registry(raw)
    except (OSError, ValueError, UnicodeError) as exc:
        try:
            return parse_registry(cache.read_bytes()), f"Offline: using cached registry ({exc})"
        except (OSError, ValueError, UnicodeError):
            return [], f"Registry unavailable: {exc}"
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=cache.parent, delete=False) as file:
            temp = Path(file.name)
            file.write(raw)
        try:
            os.replace(temp, cache)
        finally:
            temp.unlink(missing_ok=True)
    except OSError:
        pass
    return packs, "Registry up to date"


def merge(registry: list[dict], local: dict[str, Pack]) -> list[Pack]:
    packs = dict(local)
    for item in registry:
        name = item["name"]
        pack = packs.get(name) or Pack(name=name, display_name=str(item.get("display_name") or name))
        pack.registry = item
        pack.description = str(item.get("description") or "")
        pack.language = str(item.get("language") or pack.language)
        tags = item.get("tags", [])
        pack.tags = tuple(str(tag) for tag in tags) if isinstance(tags, list) else ()
        if not pack.installed:
            count = item.get("sound_count")
            pack.sound_count = count if isinstance(count, int) else None
        packs[name] = pack
    return sorted(packs.values(), key=lambda p: p.name.casefold())
