import tkinter as tk
from tkinter import ttk

class SettingsWindow(tk.Toplevel):
    def __init__(self, parent, tts_manager, font_callback, size_callback):
        super().__init__(parent)

        self.title("Settings")
        self.geometry("420x500")

        self.tts = tts_manager
        self.font_callback = font_callback
        self.size_callback = size_callback

        tk.Label(self, text="Text To Speech",
                 font=("Arial", 12, "bold")).pack(pady=10)

        self.enabled_var = tk.BooleanVar(value=self.tts.enabled)

        tk.Checkbutton(
            self,
            text="Enable TTS",
            variable=self.enabled_var,
            command=self.toggle_enabled
        ).pack(pady=5)

        tk.Label(self, text="Voice").pack()

        voices = self.tts.get_english_voices()
        self.voice_map = {v.name: v.id for v in voices}

        self.voice_combo = ttk.Combobox(
            self,
            values=list(self.voice_map.keys()),
            state="readonly"
        )
        self.voice_combo.pack(pady=5)
        self.voice_combo.bind("<<ComboboxSelected>>", self.change_voice)

        tk.Label(self, text="Speed").pack()
        tk.Scale(
            self, from_=100, to=250,
            orient="horizontal",
            command=lambda val: self.tts.set_rate(int(val))
        ).pack()

        tk.Label(self, text="Volume").pack()
        tk.Scale(
            self, from_=0, to=1,
            resolution=0.1,
            orient="horizontal",
            command=lambda val: self.tts.set_volume(float(val))
        ).pack()

        tk.Label(self, text="Font Size",
                 font=("Arial", 12, "bold")).pack(pady=15)

        tk.Button(self, text="Increase Font",
                  command=lambda: self.size_callback(2)).pack(pady=5)

        tk.Button(self, text="Decrease Font",
                  command=lambda: self.size_callback(-2)).pack(pady=5)

    def toggle_enabled(self):
        self.tts.set_enabled(self.enabled_var.get())

    def change_voice(self, event):
        selected = self.voice_combo.get()
        self.tts.set_voice(self.voice_map[selected])
