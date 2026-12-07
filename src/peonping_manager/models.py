"""Read-only inventory models."""

from dataclasses import dataclass, field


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
