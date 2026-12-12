from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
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


@dataclass(frozen=True)
class Field:
    id: str
    label: Text
    default: str | int | float
    choices: tuple[str, ...] = ()
    source: str | None = None
    unit: Text | None = None
    maximum: int | None = None

    def parse(self, value):
        if isinstance(self.default, str):
            if not isinstance(value, str) or (self.choices and value not in self.choices):
                raise ValueError(value)
            return value
        try:
            number = Decimal(str(value).strip().replace(",", "."))
            if not number.is_finite() or number <= 0 or (self.maximum is not None and number > self.maximum):
                raise ValueError(value)
            if isinstance(self.default, int):
                if number != number.to_integral_value() or number.adjusted() >= 308:
                    raise ValueError(value)
                return int(number)
            if number * 10 != (number * 10).to_integral_value():
                raise ValueError(value)
            return float(number)
        except InvalidOperation as error:
            raise ValueError(value) from error


Layers = dict[str, Image]
OptionValue = bool | str | int | float
Options = Mapping[str, OptionValue]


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
    composition: Callable[[Mapping[str, Path], int, Options], str]
    fields: tuple[tuple[Field, ...], ...] = ()
    minimum_duration: Callable[[Options], float] | None = None
