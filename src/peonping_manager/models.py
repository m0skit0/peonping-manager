"""Read-only inventory models."""

from dataclasses import dataclass, field
import re


def normalize_tags(tags) -> tuple[str, ...]:
    """Normalize and deduplicate tag metadata without changing its source."""
    if not isinstance(tags, (list, tuple)):
        return ()
    result = []
    for tag in tags:
        if not isinstance(tag, str):
            continue
        normalized = re.sub(r"[\W_]+", "-", tag.casefold(), flags=re.UNICODE).strip("-")
        if normalized and normalized not in result:
            result.append(normalized)
    return tuple(result)


@dataclass(frozen=True)
class Sound:
    category: str
    filename: str
    label: str = ""


@dataclass
class Pack:
    name: str
    display_name: str
    description: str = ""
    language: str = ""
    tags: tuple[str, ...] = ()
    sound_count: int | None = None
    installed: bool = False
    default: bool = False
    partial: bool = False
    draft: bool = False
    sounds: list[Sound] = field(default_factory=list)
    registry: dict = field(default_factory=dict)
