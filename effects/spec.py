from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from PIL.Image import Image

from localization import Text


class UnsupportedImage(ValueError):
    pass


@dataclass(frozen=True)
class Source:
    id: str
    label: Text
    demo_file: str


@dataclass(frozen=True)
class Toggle:
    id: str
    label: Text
    source: str
    reprepare: bool = False
    default: bool = False


Layers = dict[str, Image]
Options = Mapping[str, bool]


@dataclass(frozen=True)
class Effect:
    id: str
    title: Text
    duration_seconds: int
    sources: tuple[Source, ...]
    toggles: tuple[Toggle, ...]
    messages: Mapping[str, Text]
    prepare_source: Callable[[str, Path, Options], tuple[Layers, str | None]]
    preview_at: Callable[[Layers, int, int, Options], Image]
    export_layers: Callable[[Layers, Options], Layers]
    composition: Callable[[Mapping[str, Path], int], str]
