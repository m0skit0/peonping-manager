"""Registry retrieval, caching, and local/remote inventory merging."""

import hashlib
import json
import os
import re
import tempfile
from http.client import HTTPException
from pathlib import Path
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, build_opener, urlopen

from .local import manifest_sounds
from .models import Pack

REGISTRY_URL = "https://peonping.github.io/registry/index.json"
SAFE_NAME = re.compile(r"^[A-Za-z0-9._-]+$")
MAX_MANIFEST_BYTES = 1024 * 1024


class _GitHubRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if target.scheme != "https" or target.netloc != "raw.githubusercontent.com":
            raise ValueError("Manifest redirect points outside GitHub.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def manifest_source(item: dict) -> tuple[str, str, str, str]:
    """Validate source coordinates and return a cache key."""
    repo, ref = item.get("source_repo"), item.get("source_ref")
    path = item.get("source_path", "")
    digest = item.get("manifest_sha256") or ""
    if not isinstance(repo, str) or len(repo.split("/")) != 2:
        raise ValueError("Invalid manifest repository.")
    def valid_parts(value):
        return all(SAFE_NAME.fullmatch(part) and part not in (".", "..")
                   and not part.startswith("-") for part in value.split("/"))
    if not valid_parts(repo):
        raise ValueError("Invalid manifest repository.")
    if not isinstance(ref, str) or not valid_parts(ref):
        raise ValueError("Invalid manifest reference.")
    if not isinstance(path, str) or (path not in ("", ".") and not valid_parts(path)):
        raise ValueError("Invalid manifest path.")
    if not isinstance(digest, str) or (digest and not re.fullmatch(r"[a-fA-F0-9]{64}", digest)):
        raise ValueError("Invalid manifest checksum.")
    return repo, ref, "" if path == "." else path, digest.lower()


def load_remote_sounds(source: tuple[str, str, str, str], *, opener=None):
    """Fetch and verify a remote manifest without downloading its audio."""
    repo, ref, path, digest = manifest_source(dict(zip(
        ("source_repo", "source_ref", "source_path", "manifest_sha256"), source)))
    url = "https://raw.githubusercontent.com/" + "/".join(quote(p, safe="") for p in repo.split("/"))
    url += "/" + quote(ref, safe="")
    if path:
        url += "/" + "/".join(quote(p, safe="") for p in path.split("/"))
    url += "/openpeon.json"
    if opener is None:
        opener = build_opener(_GitHubRedirects()).open
    with opener(url, timeout=10) as response:
        raw = response.read(MAX_MANIFEST_BYTES + 1)
    if len(raw) > MAX_MANIFEST_BYTES:
        raise ValueError("Manifest is too large.")
    if digest and hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Manifest checksum does not match the registry.")
    try:
        manifest = json.loads(raw)
    except (ValueError, UnicodeError) as exc:
        raise ValueError("Invalid manifest JSON.") from exc
    if not isinstance(manifest, dict) or not isinstance(manifest.get("categories"), dict):
        raise ValueError("Invalid manifest categories.")
    for category, info in manifest["categories"].items():
        if (not isinstance(category, str) or not isinstance(info, dict)
                or not isinstance(info.get("sounds"), list)
                or any(not isinstance(sound, dict) or not isinstance(sound.get("file"), str)
                       for sound in info["sounds"])):
            raise ValueError("Invalid manifest sound list.")
    return manifest_sounds(manifest)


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
    except (OSError, HTTPException, ValueError, UnicodeError) as exc:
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
        pack.description = str(item.get("description") or pack.description)
        pack.language = str(item.get("language") or pack.language)
        tags = item.get("tags", [])
        pack.tags = tuple(str(tag) for tag in tags) if isinstance(tags, list) else ()
        if not pack.installed:
            count = item.get("sound_count")
            pack.sound_count = count if isinstance(count, int) else None
        packs[name] = pack
    return sorted(packs.values(), key=lambda p: p.name.casefold())
