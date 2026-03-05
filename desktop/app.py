import importlib.util
import os
import re
import sys
from pathlib import Path
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, messagebox
from core.tts.manager import TTSManager
from core.tts.settings_window import SettingsWindowContent

root = tk.Tk()
root.title("Python GUI Application")
root.geometry("1280x720")

def _unique_paths(paths):
    seen = set()
    result = []
    for p in paths:
        if p is None:
            continue
        try:
            resolved = Path(p).resolve()
        except Exception:
            continue
        key = str(resolved)
        if key in seen:
            continue
        seen.add(key)
        result.append(resolved)
    return result


def _resolve_bundle_root():
    env_bundle = os.environ.get("PROJECT_ZAP_BUNDLE_ROOT")
    meipass = getattr(sys, "_MEIPASS", None)
    exe_dir = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else None
    source_root = Path(__file__).resolve().parents[1]

    candidates = _unique_paths([
        env_bundle,
        meipass,
        None if exe_dir is None else (exe_dir / "_internal"),
        exe_dir,
        source_root,
    ])

    for base in candidates:
        if (base / "Exp").exists():
            return base
    return source_root


def _resolve_data_root(bundle_root: Path):
    env_data = os.environ.get("PROJECT_ZAP_DATA_ROOT")
    if env_data:
        try:
            return Path(env_data).resolve()
        except Exception:
            pass
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return bundle_root


BUNDLE_ROOT = _resolve_bundle_root()
DATA_ROOT = _resolve_data_root(BUNDLE_ROOT)
os.environ.setdefault("PROJECT_ZAP_BUNDLE_ROOT", str(BUNDLE_ROOT))
os.environ.setdefault("PROJECT_ZAP_DATA_ROOT", str(DATA_ROOT))

PROJECT_ROOT = BUNDLE_ROOT


def _bundle_search_roots():
    meipass = getattr(sys, "_MEIPASS", None)
    exe_dir = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else None
    return _unique_paths([
        os.environ.get("PROJECT_ZAP_BUNDLE_ROOT"),
        meipass,
        None if exe_dir is None else (exe_dir / "_internal"),
        exe_dir,
        BUNDLE_ROOT,
        Path(__file__).resolve().parents[1],
    ])


def _resolve_script_path(relative_parts, filename):
    relative_parts = tuple(relative_parts)
    for root in _bundle_search_roots():
        candidate = root.joinpath(*relative_parts)
        if candidate.exists():
            return candidate

    # fallback: search by filename inside bundle roots
    for root in _bundle_search_roots():
        try:
            for found in root.rglob(filename):
                if found.is_file():
                    return found
        except Exception:
            continue

    return BUNDLE_ROOT.joinpath(*relative_parts)


RESONANCE_SCRIPT = _resolve_script_path(
    ("Exp", "Simple_Exp", "Resonance", "resonance.py"),
    "resonance.py",
)
NEWTON_SCRIPT = _resolve_script_path(
    ("Exp", "Simple_Exp", "Newton's Ring", "Image_v1proto.py"),
    "Image_v1proto.py",
)
ARDUINO_SCRIPT = _resolve_script_path(
    ("Exp", "Arduino", "GUI.py"),
    "GUI.py",
)
resonance_app_class = None
newton_app_class = None
arduino_app_class = None
module_load_errors = {}

# ---------------- STATE ----------------
current_font_size = 14
current_font_family = "Arial"
current_font_weight = "normal"
current_font_slant = "roman"
current_font_choice = "Arial"
_font_size_offsets = {}
_canvas_text_size_offsets = {}
tts_is_playing = False
tts_is_paused = False
current_tts_text = ""
current_tts_start_index = 0
resume_index = 0
tts_sync_job = None
previous_volume = 100  # Store volume before muting
paused_by_mute = False
app_closing = False

# instantiate single TTS manager and set sane defaults
tts_manager = TTSManager()
tts_manager.set_volume(100)   # accepts 0..200 -> normalized to 0..1
tts_manager.set_rate(1.0)     # multiplier (1.0x default)
try:
    # Try file-backed playback for more reliable stop behavior (optional)
    tts_manager.set_file_backend(True)
except Exception:
    pass

settings_dropdown = None
play_pause_btn = None
mute_btn = None

# ---------------- ROOT GRID SETUP ----------------
root.columnconfigure(0, weight=1)
root.columnconfigure(1, weight=0)
root.rowconfigure(0, weight=0)
root.rowconfigure(1, weight=1)

# ---------------- TTS FUNCTION ----------------
def get_current_resume_index():
    return max(
        int(resume_index),
        int(current_tts_start_index + tts_manager.get_progress_index())
    )

def speak_text(text, start_index=0):
    global tts_is_playing, tts_is_paused, current_tts_start_index
    current_tts_start_index = max(0, int(start_index))
    tts_is_paused = False
    tts_manager.speak(text)
    # Force set playing state immediately
    tts_is_playing = True
    update_play_pause_button()
    schedule_tts_state_sync()

def schedule_tts_state_sync():
    global tts_is_playing, tts_sync_job, resume_index, current_tts_start_index
    tts_sync_job = None
    if tts_is_playing:
        resume_index = max(resume_index, get_current_resume_index())

    is_active = tts_manager.is_speaking()
    if tts_is_playing != is_active:
        tts_is_playing = is_active
        if not is_active and not tts_is_paused:
            resume_index = 0
            current_tts_start_index = 0
        update_play_pause_button()
    if is_active:
        tts_sync_job = root.after(40, schedule_tts_state_sync)

def apply_tts_rate(value):
    try:
        rate_multiplier = float(value)
    except Exception:
        return
    tts_manager.set_rate(rate_multiplier)

def apply_tts_volume(value):
    global previous_volume
    try:
        vol = int(float(value))
    except Exception:
        return
    vol = max(0, min(200, vol))
    if vol > 0:
        previous_volume = vol
    tts_manager.set_volume(vol)
    update_mute_button_state()

def load_resonance_app_class():
    global resonance_app_class
    if resonance_app_class is not None:
        return resonance_app_class
    if not RESONANCE_SCRIPT.exists():
        module_load_errors["resonance"] = "Script file was not found."
        return None
    try:
        spec = importlib.util.spec_from_file_location(
            "project_zap_resonance_module",
            str(RESONANCE_SCRIPT)
        )
        if spec is None or spec.loader is None:
            return None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        resonance_app_class = getattr(module, "ResonanceApp", None)
        if resonance_app_class is None:
            module_load_errors["resonance"] = "ResonanceApp class not found in module."
        else:
            module_load_errors.pop("resonance", None)
    except Exception as exc:
        print(f"Failed to load resonance module: {exc}")
        module_load_errors["resonance"] = str(exc)
        resonance_app_class = None
    return resonance_app_class

def load_newton_app_class():
    global newton_app_class
    if newton_app_class is not None:
        return newton_app_class
    if not NEWTON_SCRIPT.exists():
        module_load_errors["newton"] = "Script file was not found."
        return None
    try:
        spec = importlib.util.spec_from_file_location(
            "project_zap_newton_module",
            str(NEWTON_SCRIPT)
        )
        if spec is None or spec.loader is None:
            return None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        newton_app_class = getattr(module, "ImageMeasureApp", None)
        if newton_app_class is None:
            module_load_errors["newton"] = "ImageMeasureApp class not found in module."
        else:
            module_load_errors.pop("newton", None)
    except Exception as exc:
        print(f"Failed to load newton module: {exc}")
        module_load_errors["newton"] = str(exc)
        newton_app_class = None
    return newton_app_class

def load_arduino_app_class():
    global arduino_app_class
    if arduino_app_class is not None:
        return arduino_app_class
    if not ARDUINO_SCRIPT.exists():
        module_load_errors["arduino"] = "Script file was not found."
        return None
    try:
        spec = importlib.util.spec_from_file_location(
            "project_zap_arduino_module",
            str(ARDUINO_SCRIPT)
        )
        if spec is None or spec.loader is None:
            return None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        arduino_app_class = getattr(module, "PhysicsLabGUI", None)
        if arduino_app_class is None:
            module_load_errors["arduino"] = "PhysicsLabGUI class not found in module."
        else:
            module_load_errors.pop("arduino", None)
    except Exception as exc:
        print(f"Failed to load arduino module: {exc}")
        module_load_errors["arduino"] = str(exc)
        arduino_app_class = None
    return arduino_app_class

def get_page_content():
    """Collect visible UI text from the active center panel for TTS."""
    content = []

    def normalize_text(value):
        txt = str(value or "").strip()
        if not txt:
            return ""
        txt = " ".join(txt.split())
        # Add an explicit pause marker after commas.
        txt = txt.replace(",", ", ...")
        return txt

    def add_text(value):
        txt = normalize_text(value)
        if txt:
            content.append(txt)

    def collect_text(widget):
        if widget is not main_frame:
            try:
                if not widget.winfo_ismapped():
                    return
            except Exception:
                pass
        try:
            if isinstance(widget, ttk.Treeview):
                headers = [
                    normalize_text(widget.heading(col).get("text", ""))
                    for col in widget["columns"]
                ]
                headers = [h for h in headers if h]
                if headers:
                    content.append(f"Table columns. {' , '.join(headers)}")
                for idx, row_id in enumerate(widget.get_children(), start=1):
                    values = widget.item(row_id).get("values", [])
                    if values:
                        row_text = normalize_text(" ".join(str(v) for v in values))
                        if row_text:
                            if idx == 1:
                                content.append(f"Row {idx}. {row_text}")
                            else:
                                content.append(f"Next line. Row {idx}. {row_text}")
            elif isinstance(widget, ttk.Combobox):
                add_text(widget.get())
            elif isinstance(widget, tk.Entry):
                add_text(widget.get())
            elif isinstance(widget, tk.Text):
                text_value = widget.get("1.0", "end")
                for line in text_value.splitlines():
                    add_text(line)
            elif hasattr(widget, 'cget'):
                add_text(widget.cget('text'))
        except Exception:
            pass

        try:
            for child in widget.winfo_children():
                collect_text(child)
        except Exception:
            pass
    
    if 'main_frame' in globals() and main_frame.winfo_exists():
        collect_text(main_frame)
    
    return "\n".join(content) if content else "No content on this page."

def toggle_play_pause():
    global tts_is_playing, tts_is_paused, current_tts_text, resume_index, tts_sync_job

    # If currently playing, stop immediately and cancel any sync job
    if tts_manager.is_speaking():
        resume_index = max(resume_index, get_current_resume_index())
        # Pause playback immediately without blocking UI thread
        try:
            tts_manager.pause()
        except Exception:
            pass
        tts_is_playing = False
        tts_is_paused = True
        # Cancel sync job if scheduled
        try:
            if tts_sync_job is not None:
                root.after_cancel(tts_sync_job)
                tts_sync_job = None
        except Exception:
            pass
        update_play_pause_button()
        return

    # Start/resume playback
    page_content = get_page_content()
    if (not tts_is_paused) or (current_tts_text != page_content):
        current_tts_text = page_content
        resume_index = 0

    start_index = max(0, min(int(resume_index), len(current_tts_text)))
    text_to_speak = current_tts_text[start_index:]
    if not text_to_speak.strip():
        tts_is_paused = False
        resume_index = 0
        update_play_pause_button()
        return

    # Start speaking in background
    try:
        speak_text(text_to_speak, start_index=start_index)
    except Exception:
        pass

def update_play_pause_button():
    global play_pause_btn
    if play_pause_btn and play_pause_btn.winfo_exists():
        try:
            text = "⏸" if tts_is_playing else "▶"
            play_pause_btn.config(text=text)
        except Exception:
            pass

def update_mute_button_state():
    global mute_btn
    if mute_btn and mute_btn.winfo_exists():
        try:
            is_muted = tts_manager.volume <= 0.0
            mute_btn.config(text="🔇" if is_muted else "🔊")
        except Exception:
            pass

# ---------------- FONT CONTROL ----------------
def _parse_font_choice(choice):
    text = str(choice or "").strip()
    if not text:
        return "Arial", "normal", "roman", "Arial"

    tokens = [t for t in re.split(r"[\s_-]+", text) if t]
    family_parts = []
    weight = "normal"
    slant = "roman"

    def apply_style_token(token_value):
        nonlocal weight, slant
        token = token_value.casefold()
        if token in {"italic", "oblique"}:
            slant = "italic"
            return True
        if token in {"bold", "semibold", "demibold", "extrabold", "black", "heavy", "ultrabold"}:
            weight = "bold"
            return True
        if token in {"bolditalic", "italicbold"}:
            weight = "bold"
            slant = "italic"
            return True
        if token in {"regular", "normal", "medium", "book", "light", "thin", "extralight", "ultralight"}:
            return True
        return False

    i = 0
    while i < len(tokens):
        t = tokens[i]
        low = t.casefold()
        if low == "extra" and i + 1 < len(tokens) and tokens[i + 1].casefold() == "bold":
            weight = "bold"
            i += 2
            continue
        if low == "semi" and i + 1 < len(tokens) and tokens[i + 1].casefold() == "bold":
            weight = "bold"
            i += 2
            continue
        if apply_style_token(t):
            i += 1
            continue
        family_parts.append(t)
        i += 1

    family = " ".join(family_parts).strip() or text
    if family.casefold() == "open dyslexic":
        family = "OpenDyslexic"
    return family, weight, slant, text


def _font_tuple(size):
    size = max(6, int(size))
    style = []
    if current_font_weight == "bold":
        style.append("bold")
    if current_font_slant == "italic":
        style.append("italic")
    if style:
        return (current_font_family, size, " ".join(style))
    return (current_font_family, size)


def _read_widget_size(widget):
    try:
        raw_font = widget.cget("font")
        if raw_font:
            actual_size = int(tkfont.Font(font=raw_font).cget("size"))
            return abs(actual_size) if actual_size else current_font_size
    except Exception:
        pass
    return current_font_size


def _read_canvas_text_size(canvas, item_id):
    try:
        raw_font = canvas.itemcget(item_id, "font")
        if raw_font:
            actual_size = int(tkfont.Font(font=raw_font).cget("size"))
            return abs(actual_size) if actual_size else current_font_size
    except Exception:
        pass
    return current_font_size


def _apply_ttk_font_theme():
    try:
        style = ttk.Style(root)
        base = _font_tuple(current_font_size)
        heading = _font_tuple(current_font_size + 1)
        style.configure(".", font=base)
        style.configure("TLabel", font=base)
        style.configure("TButton", font=base)
        style.configure("TCheckbutton", font=base)
        style.configure("TRadiobutton", font=base)
        style.configure("TEntry", font=base)
        style.configure("TCombobox", font=base)
        style.configure("TMenubutton", font=base)
        style.configure("TLabelframe.Label", font=heading)
        style.configure("Treeview", font=base, rowheight=max(20, current_font_size + 10))
        style.configure("Treeview.Heading", font=heading)
    except Exception:
        pass


def update_content_font():
    _apply_ttk_font_theme()
    try:
        root.option_add("*Font", _font_tuple(current_font_size))
    except Exception:
        pass

    if not root.winfo_exists():
        return

    def recurse(widget):
        for w in widget.winfo_children():
            try:
                if "font" in w.keys():
                    widget_key = str(w)
                    if widget_key not in _font_size_offsets:
                        _font_size_offsets[widget_key] = _read_widget_size(w) - current_font_size
                    target_size = current_font_size + _font_size_offsets[widget_key]
                    w.config(font=_font_tuple(target_size))
            except Exception:
                pass
            try:
                if isinstance(w, tk.Canvas):
                    for item_id in w.find_all():
                        if w.type(item_id) != "text":
                            continue
                        item_key = (str(w), int(item_id))
                        if item_key not in _canvas_text_size_offsets:
                            _canvas_text_size_offsets[item_key] = (
                                _read_canvas_text_size(w, item_id) - current_font_size
                            )
                        target_size = current_font_size + _canvas_text_size_offsets[item_key]
                        w.itemconfigure(item_id, font=_font_tuple(target_size))
            except Exception:
                pass
            try:
                if w.winfo_children():
                    recurse(w)
            except Exception:
                pass

    recurse(root)

def set_font_family(new_family):
    global current_font_family, current_font_weight, current_font_slant, current_font_choice
    family, weight, slant, choice = _parse_font_choice(new_family)
    current_font_family = family
    current_font_weight = weight
    current_font_slant = slant
    current_font_choice = choice
    update_content_font()

def get_font_family():
    return current_font_choice

def change_font_size(delta):
    global current_font_size
    current_font_size += delta
    if current_font_size < 6:
        current_font_size = 6
    update_content_font()

# ---------------- SETTINGS DROPDOWN ----------------
def open_settings():
    global settings_dropdown

    # Toggle behavior
    if settings_dropdown is not None and settings_dropdown.winfo_exists():
        settings_dropdown.destroy()
        settings_dropdown = None
        return

    settings_dropdown = tk.Frame(root, bd=1, relief="solid")
    settings_dropdown.place(relx=1.0, x=-10, y=40, anchor="ne")

    SettingsWindowContent(
        settings_dropdown,
        tts_manager,
        get_font_family,
        set_font_family,
        change_font_size,
        on_volume_change=apply_tts_volume,
        on_rate_change=apply_tts_rate
    )

# ---------------- SETTINGS BUTTON ----------------
settings_btn = tk.Button(root, text="⚙ Settings", command=open_settings)
settings_btn.grid(row=0, column=1, sticky="ne", padx=10, pady=10)

# ================= LOADING SCREEN =================
loading_frame = tk.Frame(root)
loading_frame.grid(row=1, column=0, columnspan=2, sticky="nsew")

tk.Label(loading_frame, text="Initialzing...", font=("Arial", 16)).pack(pady=10)

progress = ttk.Progressbar(
    loading_frame,
    orient="horizontal",
    length=400,
    mode="determinate"
)
progress.pack(pady=20)

def start_loading(count=0):
    if count > 20:
        try:
            loading_frame.destroy()
        except Exception:
            pass
        build_main_ui()
        return
    progress["value"] = count
    root.after(20, start_loading, count + 1)

start_loading()

# ================= MAIN UI AFTER LOAD =================
def build_main_ui():
    global main_frame, mute_btn

    main_frame = tk.Frame(root)
    main_frame.grid(row=1, column=0, columnspan=2, sticky="nsew")

    main_frame.columnconfigure(0, weight=1)
    main_frame.columnconfigure(1, weight=1)
    main_frame.rowconfigure(0, weight=1)

    def clear_center_panel():
        stale_widget_ids = set()
        stale_canvas_keys = set()

        def collect_widget_ids(widget):
            widget_id = str(widget)
            if widget_id in stale_widget_ids:
                return
            stale_widget_ids.add(widget_id)
            try:
                for nested in widget.winfo_children():
                    collect_widget_ids(nested)
            except Exception:
                pass

        for child in main_frame.winfo_children():
            collect_widget_ids(child)
            child.destroy()
        for widget_id in stale_widget_ids:
            _font_size_offsets.pop(widget_id, None)
        for key in list(_canvas_text_size_offsets.keys()):
            if key[0] in stale_widget_ids:
                stale_canvas_keys.add(key)
        for key in stale_canvas_keys:
            _canvas_text_size_offsets.pop(key, None)

    def render_home_panel():
        clear_center_panel()

        left_panel = tk.Frame(main_frame)
        left_panel.grid(row=0, column=0, sticky="nsew", padx=40, pady=40)

        simple_header = tk.Frame(left_panel)
        simple_header.pack(fill="x", pady=(10, 2))

        tk.Label(
            simple_header,
            text="Simple Experiments",
            font=(current_font_family, current_font_size + 2)
        ).pack(side="left")

        simple_options = []
        if RESONANCE_SCRIPT.exists():
            simple_options.append("Resonance")
        if NEWTON_SCRIPT.exists():
            simple_options.append("Newton's Ring")

        simple_enabled_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            simple_header,
            text="Enable",
            variable=simple_enabled_var,
            font=(current_font_family, max(9, current_font_size - 1))
        ).pack(side="right")

        default_option = "Select"
        simple_dropdown = ttk.Combobox(
            left_panel,
            values=[default_option] + simple_options,
            state="disabled"
        )
        simple_dropdown.pack(pady=5)
        simple_dropdown.current(0)

        custom_header = tk.Frame(left_panel)
        custom_header.pack(fill="x", pady=(20, 2))

        tk.Label(
            custom_header,
            text="Custom Experiments",
            font=(current_font_family, current_font_size + 2)
        ).pack(side="left")

        custom_enabled_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            custom_header,
            text="Enable",
            variable=custom_enabled_var,
            font=(current_font_family, max(9, current_font_size - 1))
        ).pack(side="right")

        custom_exp_dir = PROJECT_ROOT / "Exp" / "Custom_Exp"
        custom_options = sorted(
            [item.name for item in custom_exp_dir.iterdir() if item.is_dir()]
        ) if custom_exp_dir.exists() else []

        custom_default_option = "Select"
        complex_dropdown = ttk.Combobox(
            left_panel,
            values=[custom_default_option] + custom_options,
            state="disabled"
        )
        complex_dropdown.pack(pady=5)
        complex_dropdown.current(0)

        def toggle_simple_dropdown(*_):
            if simple_enabled_var.get():
                simple_dropdown.config(state="readonly")
            else:
                simple_dropdown.set(default_option)
                simple_dropdown.config(state="disabled")

        def toggle_custom_dropdown(*_):
            if custom_enabled_var.get():
                complex_dropdown.config(state="readonly")
            else:
                complex_dropdown.set(custom_default_option)
                complex_dropdown.config(state="disabled")

        simple_enabled_var.trace_add("write", toggle_simple_dropdown)
        custom_enabled_var.trace_add("write", toggle_custom_dropdown)

        right_panel = tk.Frame(main_frame)
        right_panel.grid(row=0, column=1, sticky="nsew", padx=40, pady=40)

        arduino_var = tk.BooleanVar(value=False)
        file_var = tk.BooleanVar(value=False)

        tk.Checkbutton(
            right_panel,
            text="Arduino Based",
            variable=arduino_var,
            font=(current_font_family, current_font_size)
        ).pack(pady=10)

        tk.Checkbutton(
            right_panel,
            text="File Based",
            variable=file_var,
            font=(current_font_family, current_font_size)
        ).pack(pady=10)

        def show_arduino_panel():
            clear_center_panel()

            arduino_wrap = tk.Frame(main_frame)
            arduino_wrap.grid(row=0, column=0, columnspan=2, sticky="nsew", padx=20, pady=20)
            arduino_wrap.columnconfigure(0, weight=1)
            arduino_wrap.rowconfigure(1, weight=1)

            top_bar = tk.Frame(arduino_wrap)
            top_bar.grid(row=0, column=0, sticky="ew", pady=(0, 8))

            tk.Label(
                top_bar,
                text="Data / Arduino",
                font=(current_font_family, current_font_size + 1)
            ).pack(side="left")

            tk.Button(
                top_bar,
                text="Back",
                command=render_home_panel,
                font=(current_font_family, current_font_size)
            ).pack(side="right")

            arduino_host = tk.Frame(arduino_wrap)
            arduino_host.grid(row=1, column=0, sticky="nsew")

            arduino_cls = load_arduino_app_class()
            if arduino_cls is None:
                detail = module_load_errors.get("arduino", "Unknown load failure.")
                messagebox.showerror(
                    "Missing Script",
                    f"Could not load script:\n{ARDUINO_SCRIPT}\n\nReason: {detail}"
                )
                render_home_panel()
                return
            try:
                arduino_cls(
                    arduino_host,
                    standalone=False,
                    on_back=render_home_panel
                )
            except TypeError:
                # compatibility fallback if constructor signature differs
                arduino_cls(arduino_host)
            except Exception as exc:
                messagebox.showerror("Launch Failed", f"Could not open Arduino Data UI:\n{exc}")
                render_home_panel()
                return
            update_content_font()
            
        def show_resonance_panel():
            clear_center_panel()

            resonance_wrap = tk.Frame(main_frame)
            resonance_wrap.grid(row=0, column=0, columnspan=2, sticky="nsew", padx=20, pady=20)
            resonance_wrap.columnconfigure(0, weight=1)
            resonance_wrap.rowconfigure(1, weight=1)

            top_bar = tk.Frame(resonance_wrap)
            top_bar.grid(row=0, column=0, sticky="ew", pady=(0, 8))

            tk.Label(
                top_bar,
                text="Simple Experiment / Resonance",
                font=(current_font_family, current_font_size + 1)
            ).pack(side="left")

            tk.Button(
                top_bar,
                text="Back",
                command=render_home_panel,
                font=(current_font_family, current_font_size)
            ).pack(side="right")

            resonance_host = tk.Frame(resonance_wrap)
            resonance_host.grid(row=1, column=0, sticky="nsew")

            resonance_cls = load_resonance_app_class()
            if resonance_cls is None:
                detail = module_load_errors.get("resonance", "Unknown load failure.")
                messagebox.showerror(
                    "Missing Script",
                    f"Could not load script:\n{RESONANCE_SCRIPT}\n\nReason: {detail}"
                )
                render_home_panel()
                return

            try:
                resonance_cls(
                    resonance_host,
                    standalone=False,
                    on_back=render_home_panel
                )
            except TypeError:
                # compatibility fallback if constructor signature differs
                resonance_cls(resonance_host)
            except Exception as exc:
                messagebox.showerror("Launch Failed", f"Could not open Resonance UI:\n{exc}")
                render_home_panel()
                return
            update_content_font()

        def show_newton_panel():
            clear_center_panel()

            newton_wrap = tk.Frame(main_frame)
            newton_wrap.grid(row=0, column=0, columnspan=2, sticky="nsew", padx=20, pady=20)
            newton_wrap.columnconfigure(0, weight=1)
            newton_wrap.rowconfigure(1, weight=1)

            top_bar = tk.Frame(newton_wrap)
            top_bar.grid(row=0, column=0, sticky="ew", pady=(0, 8))

            tk.Label(
                top_bar,
                text="Simple Experiment / Newton's Ring",
                font=(current_font_family, current_font_size + 1)
            ).pack(side="left")

            tk.Button(
                top_bar,
                text="Back",
                command=render_home_panel,
                font=(current_font_family, current_font_size)
            ).pack(side="right")

            newton_host = tk.Frame(newton_wrap)
            newton_host.grid(row=1, column=0, sticky="nsew")

            newton_cls = load_newton_app_class()
            if newton_cls is None:
                detail = module_load_errors.get("newton", "Unknown load failure.")
                messagebox.showerror(
                    "Missing Script",
                    f"Could not load script:\n{NEWTON_SCRIPT}\n\nReason: {detail}"
                )
                render_home_panel()
                return
            try:
                newton_cls(
                    newton_host,
                    standalone=False,
                    on_back=render_home_panel
                )
            except TypeError:
                # compatibility fallback if constructor signature differs
                newton_cls(newton_host)
            except Exception as exc:
                messagebox.showerror("Launch Failed", f"Could not open Newton's Ring UI:\n{exc}")
                render_home_panel()
                return
            update_content_font()

        def start_experiment():
            if arduino_var.get():
                show_arduino_panel()
                return

            selected = simple_dropdown.get().strip()
            if selected not in ("Resonance", "Newton's Ring"):
                messagebox.showwarning(
                    "Experiment Required",
                    "Select a valid Simple Experiment to continue."
                )
                return
            if not file_var.get():
                messagebox.showwarning(
                    "Mode Required",
                    "Enable 'File Based' before starting the selected experiment."
                )
                return
            if selected == "Resonance":
                show_resonance_panel()
            else:
                show_newton_panel()

        tk.Button(
            right_panel,
            text="Start",
            command=start_experiment,
            font=(current_font_family, current_font_size)
        ).pack(pady=20)
        update_content_font()

    render_home_panel()

    # ================= CONTROL BUTTONS (Bottom Right) =================
    control_frame = tk.Frame(root, bg="lightgray")
    control_frame.grid(row=1, column=1, sticky="se", padx=15, pady=15)

    def toggle_mute():
        global previous_volume, tts_is_playing, tts_is_paused, resume_index, paused_by_mute
        is_currently_muted = tts_manager.volume <= 0.0
        try:
            if is_currently_muted:
                # Unmute: restore previous volume
                apply_tts_volume(previous_volume)
                if paused_by_mute:
                    paused_by_mute = False
                    toggle_play_pause()
            else:
                # Mute: save current volume and set to 0
                try:
                    current_vol = int(tts_manager.volume * 100)
                    if current_vol > 0:
                        previous_volume = current_vol
                except Exception:
                    pass
                if tts_manager.is_speaking():
                    resume_index = max(resume_index, get_current_resume_index())
                    tts_manager.pause()
                    tts_is_playing = False
                    tts_is_paused = True
                    paused_by_mute = True
                apply_tts_volume(0)
        except Exception as e:
            print(f"Mute error: {e}")
        update_mute_button_state()
        update_play_pause_button()

    global play_pause_btn
    play_pause_btn = tk.Button(control_frame, text="▶", command=toggle_play_pause,
                               font=("Arial", 14), bd=0, bg="lightgray",
                               relief="flat", cursor="hand2", width=3)
    play_pause_btn.pack(side="left", padx=5)
    
    mute_btn = tk.Button(control_frame, text="🔊",
                         command=toggle_mute, font=("Arial", 16), bd=0,
                         bg="lightgray", relief="flat", cursor="hand2", width=3)
    mute_btn.pack(side="left", padx=5)
    update_mute_button_state()
    
    # Bind spacebar for play/pause
    root.bind("<space>", lambda e: toggle_play_pause())
    update_content_font()

# ---------------- CLEAN EXIT ----------------
def on_closing():
    global app_closing, tts_is_playing, tts_sync_job
    app_closing = True
    try:
        if tts_sync_job is not None:
            root.after_cancel(tts_sync_job)
            tts_sync_job = None
        # Force stop any TTS that's running
        if tts_is_playing:
            tts_manager.stop()
        tts_is_playing = False
        tts_manager.set_enabled(False)
        tts_manager.stop()
    except Exception as e:
        print(f"Error during close: {e}")
    
    # Give it a moment to shut down gracefully
    root.after(200, lambda: root.destroy())

root.protocol("WM_DELETE_WINDOW", on_closing)

root.mainloop()
