from functools import lru_cache
from pathlib import Path

from PIL import ImageFont


FONT_DIR = Path(__file__).resolve().parent / "fonts"
FONTS = {
    "Montserrat": "Montserrat-Regular.woff2",
    "Noto Sans": "NotoSans-Regular.ttf",
    "Noto Serif Italic": "NotoSerif-Italic.ttf",
    "Liberation Mono Bold": "LiberationMono-Bold.ttf",
    "DejaVu Sans Condensed Bold": "DejaVuSansCondensed-Bold.ttf",
}
DEFAULT_FONT = "Montserrat"


@lru_cache(maxsize=32)
def load_font(name, size):
    return ImageFont.truetype(FONT_DIR / FONTS[name], size)
