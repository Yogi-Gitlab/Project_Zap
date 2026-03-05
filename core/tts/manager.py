import re
import shutil
import subprocess
import threading
import time
from typing import Optional


class TTSManager:
    BASE_RATE = 200
    CHUNK_WORDS = 3

    def __init__(self, default_volume: float = 1.0, default_rate: int = BASE_RATE):
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._active_proc: Optional[subprocess.Popen] = None
        self._stop_event = threading.Event()

        self._is_paused = False
        self._char_index = 0
        self._current_text = ""

        self.enabled = True
        self.voice = "male1"
        self._spd_bin = shutil.which("spd-say")

        try:
            v = float(default_volume)
        except Exception:
            v = 1.0
        if v > 1.0:
            v = v / 100.0
        self.volume = max(0.0, min(1.0, v))

        try:
            if isinstance(default_rate, float) and 0.1 <= default_rate <= 5.0:
                self.rate = int(self.BASE_RATE * default_rate)
            else:
                self.rate = int(default_rate)
        except Exception:
            self.rate = self.BASE_RATE

    def _iter_chunks(self, text: str):
        tokens = list(re.finditer(r"\S+\s*", text or ""))
        if not tokens:
            if text and text.strip():
                yield 0, text
            return
        n = len(tokens)
        for i in range(0, n, self.CHUNK_WORDS):
            start = tokens[i].start()
            end = tokens[min(i + self.CHUNK_WORDS - 1, n - 1)].end()
            chunk = text[start:end]
            if chunk and chunk.strip():
                yield start, chunk

    def _rate_to_spd(self) -> int:
        mult = float(self.rate) / float(self.BASE_RATE)
        val = int(round((mult - 1.0) * 100.0))
        return max(-100, min(100, val))

    def _volume_to_spd(self) -> int:
        # spd-say intensity is [-100, 100], where 0 is default level.
        val = int(round((self.volume * 200.0) - 100.0))
        return max(-100, min(100, val))

    def _voice_to_spd(self) -> str:
        val = str(self.voice or "").strip().lower()
        if not val:
            return "male1"
        if val in ("male", "m"):
            return "male1"
        if val in ("female", "f"):
            return "female1"
        return val

    def _start_chunk_process(self, chunk: str) -> Optional[subprocess.Popen]:
        if not self._spd_bin:
            return None
        cmd = [
            self._spd_bin,
            "-w",
            "-r",
            str(self._rate_to_spd()),
            "-i",
            str(self._volume_to_spd()),
            "-t",
            self._voice_to_spd(),
            chunk,
        ]
        try:
            return subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            return None

    def _send_stop_commands(self):
        if not self._spd_bin:
            return
        for flag in ("-S", "-C"):
            try:
                subprocess.run(
                    [self._spd_bin, flag],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                    timeout=0.25,
                )
            except Exception:
                pass

    def _stop_active_process(self):
        proc = None
        with self._lock:
            proc = self._active_proc
        if proc is None:
            return
        try:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=0.2)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        finally:
            with self._lock:
                if self._active_proc is proc:
                    self._active_proc = None

    def _speak_worker(self, text: str):
        if not self.enabled:
            return

        self._is_paused = False
        self._current_text = text or ""
        self._char_index = 0

        try:
            for start_idx, chunk in self._iter_chunks(self._current_text):
                if self._stop_event.is_set() or not self.enabled:
                    break

                self._char_index = max(0, int(start_idx))
                proc = self._start_chunk_process(chunk)
                if proc is None:
                    break

                with self._lock:
                    self._active_proc = proc

                while proc.poll() is None:
                    if self._stop_event.is_set() or not self.enabled:
                        self._stop_active_process()
                        break
                    time.sleep(0.02)

                with self._lock:
                    if self._active_proc is proc:
                        self._active_proc = None

                if self._stop_event.is_set() or not self.enabled:
                    break

                self._char_index = max(0, int(start_idx + len(chunk)))
        finally:
            with self._lock:
                self._thread = None
                self._active_proc = None
            self._stop_event.clear()

    def speak(self, text: str):
        self.stop(wait=True)
        self._stop_event.clear()
        if not self.enabled:
            return
        self._is_paused = False
        t = threading.Thread(target=self._speak_worker, args=(text,), daemon=True)
        with self._lock:
            self._thread = t
        t.start()

    def stop(self, wait: bool = False):
        self._stop_event.set()
        self._send_stop_commands()
        self._stop_active_process()
        thr = self._thread
        if wait and thr is not None and thr.is_alive():
            try:
                thr.join(timeout=0.8)
            except Exception:
                pass
        if thr is None or not thr.is_alive():
            with self._lock:
                self._thread = None
                self._active_proc = None
            self._stop_event.clear()

    def pause(self):
        self._is_paused = True
        self.stop(wait=False)

    def set_enabled(self, flag: bool):
        self.enabled = bool(flag)
        if not self.enabled:
            self.stop(wait=False)

    def set_volume(self, value):
        try:
            v = float(value)
        except Exception:
            return
        if v > 1.0:
            v = v / 100.0
        self.volume = max(0.0, min(1.0, v))

    def set_rate(self, value):
        try:
            if isinstance(value, float) and 0.1 <= value <= 5.0:
                r = int(self.BASE_RATE * value)
            else:
                r = int(value)
        except Exception:
            return
        self.rate = max(80, min(450, r))

    def set_voice(self, voice_id):
        val = str(voice_id or "").strip()
        if not val:
            return
        low = val.lower()
        if low in ("female", "f"):
            self.voice = "female1"
        elif low in ("male", "m"):
            self.voice = "male1"
        else:
            self.voice = val

    def is_speaking(self) -> bool:
        thr = self._thread
        return thr is not None and thr.is_alive()

    def is_paused(self) -> bool:
        return self._is_paused

    def get_progress_index(self) -> int:
        return max(0, int(self._char_index))

    def get_current_text(self) -> str:
        return self._current_text

    def set_file_backend(self, enabled: bool):
        _ = enabled
