# Project Zap

Project Zap is a modular Tkinter desktop application for physics-lab workflows with built-in accessibility controls (Text-to-Speech, adjustable voice settings, and dynamic font controls).

## Features

- Text-to-Speech (English voice profiles)
- Adjustable speech speed and volume
- Voice selection from default + custom voice definitions
- Dynamic font family selection
- Adjustable font size
- Modular experiment launcher (simple experiments, Arduino/data workflows, custom experiments)
- Structured input/output artifact storage (`Files/input`, `Files/output`)

## Project Structure

```text
Project_Zap/
├── desktop/
│   └── app.py                          # Main launcher UI and module routing
├── core/
│   ├── tts/
│   │   ├── manager.py                  # TTS engine wrapper and playback control
│   │   └── settings_window.py          # Settings UI (voice/speed/volume/fonts)
│   └── utilities/
│       ├── fonts.py                    # Font discovery and lookup
│       ├── voices.py                   # Voice registry loader (JSON-based)
│       ├── fonts/                      # Bundled font files
│       └── voices/                     # Optional custom voice JSON files
├── utilities/
│   └── Voices/                         # Optional user voice JSON files
├── Exp/
│   ├── Arduino/
│   │   └── GUI.py                      # Arduino/data acquisition + plotting UI
│   ├── Simple_Exp/
│   │   ├── Resonance/
│   │   │   └── resonance.py            # Resonance peak finder (CSV + spectrum)
│   │   └── Newton's Ring/
│   │       └── Image_v1proto.py        # Image-based Newton's ring measurement UI
│   └── Custom_Exp/                     # Place custom experiment modules here
├── Files/
│   ├── input/                          # Archived source inputs + metadata
│   └── output/                         # Generated CSV/JSON/plots
├── tests/                              # Sample files used for manual testing
├── build/                              # Build artifacts (generated)
├── requirements.txt
└── README.md
```

## Architecture Summary

- `desktop/app.py` is the entry point and experiment router.
- Experiments are loaded dynamically from `Exp/...` paths using import-by-file.
- Accessibility controls are shared globally through a single `TTSManager`.
- Experiment modules are embedded in the main frame and support back navigation.
- Data artifacts are persisted with timestamped `run_id` naming.

## Data and Artifact Flow

### Input archive
- User-selected files are copied into `Files/input/`.
- Each input gets a companion metadata file: `*.metadata.json`.

### Output archive
- Result CSV files are written to `Files/output/`.
- Output metadata JSON files are written to `Files/output/`.
- Resonance spectrum plots are also saved to `Files/output/` as PNG files.

## Requirements

- Python 3.12 recommended
- pip
- System packages for Tkinter and Speech Dispatcher (`spd-say`) on Linux

Python dependencies in `requirements.txt`:

- `pyttsx3`
- `numpy`
- `scipy`
- `matplotlib`
- `pandas`
- `pyserial`
- `Pillow`

## Setup

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
python -m desktop.app
```

## How to Add a New Experiment Module

1. Add your experiment under `Exp/` (for example in `Exp/Custom_Exp/<YourExperiment>/`).
2. Expose a UI class that can be instantiated with a Tkinter parent frame.
3. Prefer constructor compatibility with:

```python
YourAppClass(parent, standalone=False, on_back=callback)
```

4. Register or route it from `desktop/app.py` if needed.

## Notes

- `build/` and `venv/` are generated folders and should not be treated as source code.
- `tests/` currently contains sample assets for manual testing, not a full automated test suite.

## Custom TTS Voices

- Default profiles now include: `male1`, `male2`, `female1`, `female2`.
- Custom voices are loaded from either:
  - `core/utilities/voices/*.json`
  - `utilities/Voices/*.json`
- Add a JSON file with this format:

```json
{
  "voices": [
    { "name": "Female Soft", "id": "female2" },
    { "name": "Male Deep", "id": "male2" }
  ]
}
```

- Use valid Speech Dispatcher voice IDs (used by `spd-say -t`), not `.wav`/`.mp3` files.
