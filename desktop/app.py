import tkinter as tk
import threading
from core.tts.manager import TTSManager
from core.tts.settings_window import SettingsWindow

root = tk.Tk()
root.title("Python GUI Application")
root.geometry("800x500")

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


# --------- TTS FUNCTION ---------
def speak_text(text):
    threading.Thread(
        target=lambda: tts_manager.speak(text),
        daemon=True
    ).start()


# --------- MAIN CONTENT FRAME ---------
content_frame = tk.Frame(root)
content_frame.grid(row=1, column=0, columnspan=2, sticky="nsew")

content_frame.columnconfigure(0, weight=1)
content_frame.rowconfigure(0, weight=1)

content_label = tk.Label(
    content_frame,
    text="Welcome to the Accessible GUI Page!",
    font=(current_font_family, current_font_size)
)
content_label.grid(row=0, column=0)


def update_content_font():
    content_label.config(font=(current_font_family, current_font_size))


def maybe_speak():
    if tts_manager.enabled:
        speak_text(content_label.cget("text"))


# --------- SETTINGS WINDOW ---------
def open_settings():
    global settings_window

    if settings_window is not None and settings_window.winfo_exists():
        settings_window.lift()
        return

    def change_font_size(delta):
        global current_font_size
        current_font_size += delta
        update_content_font()
        maybe_speak()

    settings_window = SettingsWindow(
        root,
        tts_manager,
        update_content_font,
        change_font_size
    )


# --------- SETTINGS BUTTON ---------
settings_btn = tk.Button(root, text="⚙ Settings", command=open_settings)
settings_btn.grid(row=0, column=1, sticky="ne", padx=10, pady=10)

root.mainloop()