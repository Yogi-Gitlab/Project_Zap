import json
from pathlib import Path

BASE_DIR = Path(__file__).parent
PROJECT_ROOT = BASE_DIR.parent.parent

VOICE_CONFIG_DIRS = [
    BASE_DIR / "voices",
    PROJECT_ROOT / "utilities" / "Voices",
]

for voice_dir in VOICE_CONFIG_DIRS:
    voice_dir.mkdir(parents=True, exist_ok=True)

DEFAULT_VOICES = [
    {"name": "Male 1", "id": "male1"},
    {"name": "Male 2", "id": "male2"},
    {"name": "Female 1", "id": "female1"},
    {"name": "Female 2", "id": "female2"},
]


def _normalize_voice_entry(entry):
    if not isinstance(entry, dict):
        return None
    name = str(entry.get("name", "")).strip()
    voice_id = str(entry.get("id", "")).strip()
    if not name or not voice_id:
        return None
    return {"name": name, "id": voice_id}


def _load_voice_entries_from_file(path: Path):
    entries = []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return entries

    if isinstance(data, dict):
        if "voices" in data and isinstance(data["voices"], list):
            for item in data["voices"]:
                norm = _normalize_voice_entry(item)
                if norm:
                    entries.append(norm)
        else:
            norm = _normalize_voice_entry(data)
            if norm:
                entries.append(norm)
    elif isinstance(data, list):
        for item in data:
            norm = _normalize_voice_entry(item)
            if norm:
                entries.append(norm)
    return entries


def _load_custom_voices():
    voices = []
    for voice_dir in VOICE_CONFIG_DIRS:
        for p in sorted(voice_dir.glob("*.json"), key=lambda item: item.name.lower()):
            voices.extend(_load_voice_entries_from_file(p))
    return voices


def get_available_voices():
    voices = []
    seen_ids = set()

    for entry in DEFAULT_VOICES + _load_custom_voices():
        voice_id = str(entry["id"]).casefold()
        if voice_id in seen_ids:
            continue
        seen_ids.add(voice_id)
        voices.append({"name": entry["name"], "id": entry["id"]})

    return voices
