# core/tts/manager.py

import pyttsx3

class TTSManager:
    def __init__(self):
        self.engine = pyttsx3.init()
        self.enabled = False

        self.rate = self.engine.getProperty("rate")
        self.volume = self.engine.getProperty("volume")
        self.voice_id = self.engine.getProperty("voice")

    def speak(self, text):
        if not self.enabled:
            return
        self.engine.say(text)
        self.engine.runAndWait()

    def set_enabled(self, state: bool):
        self.enabled = state

    def set_rate(self, value):
        self.rate = value
        self.engine.setProperty("rate", value)

    def set_volume(self, value):
        self.volume = value
        self.engine.setProperty("volume", value)

    def get_english_voices(self):
        voices = self.engine.getProperty("voices")
        english = []
        for v in voices:
            if "en" in v.id.lower() or "english" in v.name.lower():
                english.append(v)
        return english

    def set_voice(self, voice_id):
        self.voice_id = voice_id
        self.engine.setProperty("voice", voice_id)
