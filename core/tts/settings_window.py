import tkinter as tk
from tkinter import ttk
from core.utilities.fonts import get_available_fonts
from core.utilities.voices import get_available_voices

class ModernSlider(tk.Canvas):
    """Custom modern slider with line and circular thumb"""
    def __init__(self, parent, from_=0, to=100, command=None, **kwargs):
        # Set default width if not provided
        if 'width' not in kwargs:
            kwargs['width'] = 200
        if 'bg' not in kwargs:
            try:
                kwargs['bg'] = parent.cget("bg")
            except Exception:
                kwargs['bg'] = "#f0f0f0"
        super().__init__(parent, height=30, highlightthickness=0, **kwargs)
        self.from_ = from_
        self.to = to
        self.command = command
        self.value = from_
        self.drag = False
        
        self.bind("<Button-1>", self._on_click)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)
        
        self.draw()
    
    def set(self, value):
        self.value = max(self.from_, min(self.to, value))
        self.draw()
    
    def get(self):
        return self.value
    
    def _on_click(self, event):
        self.drag = True
        self._update_from_position(event.x)
    
    def _on_drag(self, event):
        if self.drag:
            self._update_from_position(event.x)
    
    def _on_release(self, event):
        self.drag = False
    
    def _update_from_position(self, x):
        width = self.winfo_width()
        if width <= 20:
            try:
                width = int(self.cget("width"))
            except:
                width = 200
        x_normalized = max(0, min(x, width - 20))
        ratio = x_normalized / (width - 20) if width > 20 else 0
        self.value = self.from_ + ratio * (self.to - self.from_)
        if self.command:
            self.command(str(self.value))
        self.draw()
    
    def draw(self):
        self.delete("all")
        width = self.winfo_width()
        if width <= 20:
            try:
                width = int(self.cget("width"))
            except:
                width = 200
        height = self.winfo_height()
        if height <= 20:
            height = 30
        
        # Draw line
        line_y = height // 2
        self.create_line(10, line_y, width - 10, line_y, fill="#9a9a9a", width=4)
        
        # Draw progress line
        ratio = (self.value - self.from_) / (self.to - self.from_) if self.to != self.from_ else 0
        progress_x = 10 + ratio * (width - 20)
        self.create_line(10, line_y, progress_x, line_y, fill="#6f6f6f", width=4)
        
        # Draw circle thumb
        thumb_radius = 8
        self.create_oval(
            progress_x - thumb_radius, line_y - thumb_radius,
            progress_x + thumb_radius, line_y + thumb_radius,
            fill="#111111", outline="#000000", width=2
        )

class SettingsWindowContent:
    def __init__(self, parent, tts_manager,
                 get_font_family,
                 set_font_family,
                 size_callback,
                 on_volume_change=None,
                 on_rate_change=None):

        self.frame = parent
        self.tts = tts_manager
        self.get_font_family = get_font_family
        self.set_font_family = set_font_family
        self.size_callback = size_callback
        self.on_volume_change = on_volume_change
        self.on_rate_change = on_rate_change

        container = tk.Frame(parent)
        container.pack(padx=12, pady=12, fill="both", expand=False)

        tk.Label(container, text="Text To Speech",
                 font=("Arial", 12, "bold")).pack(pady=(0,6))

        self.enabled_var = tk.BooleanVar(value=self.tts.enabled)
        tk.Checkbutton(container, text="Enable TTS", variable=self.enabled_var,
                       command=self.toggle_enabled).pack(anchor="w")

        tk.Label(container, text="Voice").pack(pady=(8,0))
        voices = get_available_voices()
        self.voice_map = {v["name"]: v["id"] for v in voices}
        self.voice_combo = ttk.Combobox(container, values=list(self.voice_map.keys()),
                                        state="readonly", width=28)
        # try set current voice label
        current_name = None
        for name, vid in self.voice_map.items():
            if vid == getattr(self.tts, "voice", None):
                current_name = name
                break
        if current_name:
            self.voice_combo.set(current_name)
        elif voices:
            self.voice_combo.current(0)
        self.voice_combo.pack(pady=4)
        self.voice_combo.bind("<<ComboboxSelected>>", self.change_voice)

        # Speed
        tk.Label(container, text="Speed", font=("Arial", 10)).pack(pady=(8,0))
        speed_frame = tk.Frame(container)
        speed_frame.pack(pady=4, fill="x")
        self.speed_label = tk.Label(speed_frame, text="1.0x", width=6)
        self.speed_label.pack(side="right", padx=6)
        current_mult = 1.0
        try:
            current_mult = float(getattr(self.tts, "rate", 200)) / 200.0
        except Exception:
            current_mult = 1.0
        self.speed_scale = ModernSlider(speed_frame, from_=0.5, to=2.0, command=self.update_speed, width=200)
        self.speed_scale.pack(side="left", fill="x", expand=True, padx=5)
        self.speed_scale.after(100, lambda: self.speed_scale.set(current_mult))

        # Volume
        tk.Label(container, text="Volume", font=("Arial", 10)).pack(pady=(8,0))
        volume_frame = tk.Frame(container)
        volume_frame.pack(pady=4, fill="x")
        vol_display = int(getattr(self.tts, "volume", 1.0) * 100)
        self.volume_label = tk.Label(volume_frame, text=str(vol_display), width=6)
        self.volume_label.pack(side="right", padx=6)
        self.volume_scale = ModernSlider(volume_frame, from_=0, to=200, command=self.update_volume, width=200)
        self.volume_scale.pack(side="left", fill="x", expand=True, padx=5)
        self.volume_scale.after(100, lambda: self.volume_scale.set(vol_display))

        # Font settings
        tk.Label(container, text="Font Settings",
                 font=("Arial", 12, "bold")).pack(pady=(10,4))

        fonts = get_available_fonts()
        self.font_combo = ttk.Combobox(container, values=fonts, state="readonly", width=28)
        try:
            self.font_combo.set(self.get_font_family())
        except Exception:
            if fonts:
                self.font_combo.current(0)
        if (not self.font_combo.get()) and fonts:
            self.font_combo.current(0)
        self.font_combo.pack(pady=4)
        self.font_combo.bind("<<ComboboxSelected>>", self.change_font)

        tk.Button(container, text="Increase Font", command=lambda: self.size_callback(2)).pack(pady=(6,2))
        tk.Button(container, text="Decrease Font", command=lambda: self.size_callback(-2)).pack(pady=(0,6))

    def toggle_enabled(self):
        self.tts.set_enabled(self.enabled_var.get())

    def change_voice(self, event):
        selected = self.voice_combo.get()
        vid = self.voice_map.get(selected)
        if vid is not None:
            self.tts.set_voice(vid)

    def update_speed(self, val):
        try:
            speed = float(val)
        except Exception:
            return
        self.speed_label.config(text=f"{speed:.1f}x")
        if self.on_rate_change:
            self.on_rate_change(speed)
        else:
            self.tts.set_rate(speed)

    def update_volume(self, val):
        try:
            volume = int(float(val))
        except Exception:
            return
        self.volume_label.config(text=str(volume))
        if self.on_volume_change:
            self.on_volume_change(volume)
        else:
            self.tts.set_volume(volume)

    def change_font(self, event):
        selected_font = self.font_combo.get()
        self.set_font_family(selected_font)
