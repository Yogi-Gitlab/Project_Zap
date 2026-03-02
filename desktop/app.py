import tkinter as tk
from tkinter import ttk, filedialog
import threading
from core.tts.manager import TTSManager
from core.tts.settings_window import SettingsWindowContent

root = tk.Tk()
root.title("Python GUI Application")
root.geometry("900x600")

# ---------------- STATE ----------------
current_font_size = 14
current_font_family = "Arial"

tts_manager = TTSManager()
settings_window = None

# ---------------- ROOT GRID SETUP ----------------
root.columnconfigure(0, weight=1)
root.columnconfigure(1, weight=0)
root.rowconfigure(0, weight=0)
root.rowconfigure(1, weight=1)

# ---------------- TTS FUNCTION ----------------
def speak_text(text):
    threading.Thread(
        target=lambda: tts_manager.speak(text),
        daemon=True
    ).start()

def maybe_speak():
    if tts_manager.enabled:
        speak_text("Main interface loaded.")

# ---------------- FONT CONTROL ----------------
def update_content_font():
    pass  # We’ll apply fonts dynamically to new widgets later

def set_font_family(new_family):
    global current_font_family
    current_font_family = new_family
    maybe_speak()

def get_font_family():
    return current_font_family

# ---------------- SETTINGS DROPDOWN ----------------
settings_dropdown = None

def open_settings():
    global settings_dropdown

    # Toggle behavior
    if settings_dropdown is not None and settings_dropdown.winfo_exists():
        settings_dropdown.destroy()
        settings_dropdown = None
        return

    settings_dropdown = tk.Frame(root, bd=1, relief="solid")
    settings_dropdown.place(relx=1.0, x=-10, y=40, anchor="ne")

    def change_font_size(delta):
        global current_font_size
        current_font_size += delta
        maybe_speak()

    # Instead of Toplevel, we embed the same content
    SettingsWindowContent(
        settings_dropdown,
        tts_manager,
        get_font_family,
        set_font_family,
        change_font_size
    )

# ---------------- SETTINGS BUTTON ----------------
settings_btn = tk.Button(root, text="⚙ Settings", command=open_settings)
settings_btn.grid(row=0, column=1, sticky="ne", padx=10, pady=10)

# ================= LOADING SCREEN =================
loading_frame = tk.Frame(root)
loading_frame.grid(row=1, column=0, columnspan=2, sticky="nsew")

tk.Label(
    loading_frame,
    text="Initializing Experiments...",
    font=("Arial", 18)
).pack(pady=40)

progress = ttk.Progressbar(
    loading_frame,
    orient="horizontal",
    length=400,
    mode="determinate"
)
progress.pack(pady=20)

def start_loading():
    for i in range(101):
        progress["value"] = i
        root.update_idletasks()
        root.after(100)
    loading_frame.destroy()
    build_main_ui()

threading.Thread(target=start_loading, daemon=True).start()

# ================= MAIN UI AFTER LOAD =================
def build_main_ui():

    main_frame = tk.Frame(root)
    main_frame.grid(row=1, column=0, columnspan=2, sticky="nsew")

    main_frame.columnconfigure(0, weight=1)
    main_frame.columnconfigure(1, weight=1)

    # -------- LEFT PANEL --------
    left_panel = tk.Frame(main_frame)
    left_panel.grid(row=0, column=0, sticky="nsew", padx=40, pady=40)

    tk.Label(left_panel,
             text="Simple Experiments",
             font=(current_font_family, current_font_size + 2)
             ).pack(pady=10)

    simple_dropdown = ttk.Combobox(
        left_panel,
        values=[],   # Empty for now
        state="readonly"
    )
    simple_dropdown.pack(pady=5)

    tk.Label(left_panel,
             text="Complex Experiments",
             font=(current_font_family, current_font_size + 2)
             ).pack(pady=20)

    complex_dropdown = ttk.Combobox(
        left_panel,
        values=[],   # Empty for now
        state="readonly"
    )
    complex_dropdown.pack(pady=5)

    # -------- RIGHT PANEL --------
    right_panel = tk.Frame(main_frame)
    right_panel.grid(row=0, column=1, sticky="nsew", padx=40, pady=40)

    arduino_var = tk.BooleanVar()
    file_var = tk.BooleanVar()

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

    def upload_file():
        file_path = filedialog.askopenfilename()
        print("Selected file:", file_path)

    upload_btn = tk.Button(
        right_panel,
        text="Upload File",
        command=upload_file,
        state="disabled",
        font=(current_font_family, current_font_size)
    )
    upload_btn.pack(pady=20)

    def toggle_file_button(*args):
        if file_var.get():
            upload_btn.config(state="normal")
        else:
            upload_btn.config(state="disabled")

    file_var.trace_add("write", toggle_file_button)

    maybe_speak()

root.mainloop()