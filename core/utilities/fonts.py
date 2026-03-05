from pathlib import Path

BASE_DIR = Path(__file__).parent
FONTS_DIR = BASE_DIR / "fonts"
FONTS_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_FONTS = [
    "Arial",
    "Cambria",
    "Comic Sans MS",
    "Jokerman",
    "Georgia",
    "Verdana",
]

SUPPORTED_FONT_EXTS = {".ttf", ".otf", ".ttc", ".otc"}


def _normalize_font_label(name: str) -> str:
    label = str(name or "").replace("_", " ").replace("-", " ").strip()
    return " ".join(label.split())


def _iter_font_files():
    for p in sorted(FONTS_DIR.iterdir(), key=lambda item: item.name.lower()):
        if p.is_file() and p.suffix.lower() in SUPPORTED_FONT_EXTS:
            yield p


def _build_font_map():
    mapping = {}
    for p in _iter_font_files():
        label = _normalize_font_label(p.stem)
        if label:
            mapping.setdefault(label, p)
        mapping.setdefault(p.stem, p)
    return mapping


def get_available_fonts():
    fonts = list(DEFAULT_FONTS)
    seen = {f.casefold() for f in fonts}
    for p in _iter_font_files():
        label = _normalize_font_label(p.stem)
        if not label:
            continue
        key = label.casefold()
        if key in seen:
            continue
        seen.add(key)
        fonts.append(label)
    return fonts


def get_font_path(font_name: str):
    if not font_name:
        return ""

    font_map = _build_font_map()
    if font_name in font_map:
        return str(font_map[font_name])

    normalized = _normalize_font_label(font_name)
    if normalized:
        for label, path in font_map.items():
            if str(label).casefold() == normalized.casefold():
                return str(path)

    for ext in SUPPORTED_FONT_EXTS:
        p = FONTS_DIR / f"{font_name}{ext}"
        if p.exists():
            return str(p)
    return str(font_name)
