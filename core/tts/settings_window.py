import tkinter as tk
from tkinter import ttk
import tkinter.font as tkfont


class SettingsWindowContent:
    def __init__(self, parent, tts_manager,
                 get_font_family,
                 set_font_family,
                 size_callback):

        self.frame = parent
        self.tts = tts_manager
        self.get_font_family = get_font_family
        self.set_font_family = set_font_family
        self.size_callback = size_callback

        container = tk.Frame(parent)
        container.pack(padx=15, pady=15)

        # -------- TTS --------
        tk.Label(container, text="Text To Speech",
                 font=("Arial", 12, "bold")).pack(pady=5)

        self.enabled_var = tk.BooleanVar(value=self.tts.enabled)

        tk.Checkbutton(
            container,
            text="Enable TTS",
            variable=self.enabled_var,
            command=self.toggle_enabled
        ).pack()

        tk.Label(container, text="Voice").pack()
        voices = self.tts.get_english_voices()
        self.voice_map = {v.name: v.id for v in voices}

        self.voice_combo = ttk.Combobox(
            container,
            values=list(self.voice_map.keys()),
            state="readonly",
            width=25
        )
        self.voice_combo.pack(pady=5)
        self.voice_combo.bind("<<ComboboxSelected>>", self.change_voice)

        tk.Label(container, text="Speed").pack()
        tk.Scale(
            container, from_=100, to=250,
            orient="horizontal",
            command=lambda val: self.tts.set_rate(int(val)),
            length=200
        ).pack()

        tk.Label(container, text="Volume").pack()
        tk.Scale(
            container, from_=0, to=1,
            resolution=0.1,
            orient="horizontal",
            command=lambda val: self.tts.set_volume(float(val)),
            length=200
        ).pack()

        # -------- FONT --------
        tk.Label(container, text="Font Settings",
                 font=("Arial", 12, "bold")).pack(pady=10)

        fonts = sorted(set(tkfont.families()))
        self.font_combo = ttk.Combobox(
            container,
            values=fonts,
            state="readonly",
            width=25
        )
        self.font_combo.set(self.get_font_family())
        self.font_combo.pack(pady=5)
        self.font_combo.bind("<<ComboboxSelected>>", self.change_font)

        tk.Button(container, text="Increase Font",
                  command=lambda: self.size_callback(2)).pack(pady=3)

        tk.Button(container, text="Decrease Font",
                  command=lambda: self.size_callback(-2)).pack(pady=3)

    def toggle_enabled(self):
        self.tts.set_enabled(self.enabled_var.get())

    def change_voice(self, event):
        selected = self.voice_combo.get()
        self.tts.set_voice(self.voice_map[selected])

    def change_font(self, event):
        selected_font = self.font_combo.get()
        self.set_font_family(selected_font)