from dataclasses import dataclass
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


@dataclass(frozen=True)
class Text:
    ru: str
    en: str

    def for_language(self, language):
        return self.en if language == "en" else self.ru


MESSAGES = {
    "effects": Text("Эффекты", "Effects"),
    "sources": Text("Источники", "Sources"),
    "format": Text("{width} × {height}   ·   {duration} сек", "{width} × {height}   ·   {duration} sec"),
    "sample": Text("Из примера", "Demo image"),
    "replace": Text("Заменить", "Replace"),
    "image_files": Text("Изображения", "Images"),
    "exr": Text("EXR для совместимости", "EXR for compatibility"),
    "open_export": Text("Открыть папку экспорта", "Open export folder"),
    "export": Text("Экспорт .comp", "Export .comp"),
    "play": Text("▶  Воспроизвести", "▶  Play"),
    "stop": Text("■  Остановить", "■  Stop"),
    "demo_loading": Text("Подготавливаю пример…", "Preparing demo…"),
    "demo_ready": Text("Выбери свои изображения или экспортируй готовый пример.",
                       "Choose your images or export the demo."),
    "source_loading": Text("Подготавливаю «{source}»…", "Preparing {source}…"),
    "effect_ready": Text("Коллаж обновлён.", "Collage updated."),
    "choose_export": Text("Куда сохранить коллаж", "Choose an export folder"),
    "exporting": Text("Сохраняю композицию и картинки…", "Saving the composition and images…"),
    "saved": Text("Сохранено в {folder} · {file}", "Saved to {folder} · {file}"),
    "operation_failed": Text("Операция не завершилась.", "The operation could not be completed."),
    "invalid_source": Text("Выбери изображение JPG или PNG.", "Choose a JPG or PNG image."),
    "wait": Text("Дождись окончания текущей операции.", "Wait for the current operation to finish."),
    "settings_unsaved": Text("Не удалось сохранить настройки для следующего запуска.",
                             "Could not save the settings for the next launch."),
    "demo_fallback": Text("Демо вместо удалённого файла", "Demo in place of missing file"),
    "restored": Text("Восстановлены настройки коллажа.", "Collage settings restored."),
    "invalid_size": Text("Введи целый процент больше нуля.", "Enter a whole percentage above zero."),
    "duration_range": Text("Длительность от {minimum} до 60 сек с шагом 0,1.",
                           "Enter a duration from {minimum} to 60 sec in 0.1 sec increments."),
    "duration_extended": Text("Клип продлён до {minimum} сек, чтобы все элементы успели появиться.",
                              "Clip extended to {minimum} sec so all elements have time to appear."),
}


def settings_path():
    local_data = os.environ.get("LOCALAPPDATA")
    directory = Path(local_data) if local_data else Path.home() / "AppData" / "Local"
    return directory / "Collage Maker" / "settings.json"


def load_settings():
    try:
        settings = json.loads(settings_path().read_text(encoding="utf-8"))
        if isinstance(settings, dict):
            return settings
    except (OSError, ValueError):
        pass
    return {}


def save_settings(settings):
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(settings, stream, ensure_ascii=False, indent=2)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
