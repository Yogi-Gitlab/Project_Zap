import csv
import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import matplotlib.pyplot as plt
import numpy as np
from scipy.signal import find_peaks

PROJECT_ROOT = Path(__file__).resolve().parents[3]
FILES_ROOT = PROJECT_ROOT / "Files"
INPUT_DIR = FILES_ROOT / "input"
OUTPUT_DIR = FILES_ROOT / "output"


class ResonanceApp:
    def __init__(self, root, standalone=True, on_back=None):
        self.root = root
        self.standalone = bool(standalone)
        self.on_back = on_back
        top_level = self.root.winfo_toplevel()
        if self.standalone:
            top_level.title("Resonance Peak Finder")

        # Control bar
        ctrl = tk.Frame(self.root)
        ctrl.pack(fill="x", padx=6, pady=6)
        tk.Button(ctrl, text="Open CSV", command=self.open_csv).pack(side="left")
        tk.Button(ctrl, text="Plot Spectrum", command=self.plot_spectrum).pack(side="left")
        close_label = "Quit" if self.standalone else "Close"
        tk.Button(ctrl, text=close_label, command=self.handle_close).pack(side="right")

        # Status bar
        self.status = tk.Label(self.root, text="Open a CSV file to begin", anchor="w")
        self.status.pack(fill="x", padx=6)

        # Results table
        cols = ("Harmonic", "Frequency (Hz)", "FFT(average)", "FFT(last run)")
        self.tree = ttk.Treeview(self.root, columns=cols, show="headings", height=8)
        for c in cols:
            self.tree.heading(c, text=c)
            width = 100 if c == "Harmonic" else 135
            self.tree.column(c, width=width, anchor="center")
        self.tree.pack(fill="both", expand=True, padx=6, pady=6)

        # Data storage
        self.freqs = None
        self.fft_avg = None
        self.fft_last = None
        self.peaks = None
        self.fundamental_freq = None
        self.run_id = None

    def handle_close(self):
        if callable(self.on_back):
            self.on_back()
            return
        top_level = self.root.winfo_toplevel()
        if self.standalone:
            top_level.quit()
        else:
            try:
                self.root.destroy()
            except Exception:
                pass

    def open_csv(self):
        self.ensure_storage_dirs()

        path = filedialog.askopenfilename(
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")]
        )
        if not path:
            return

        run_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        selected_path = Path(path)

        try:
            archived_input = self.archive_selected_input(selected_path, run_id)
        except Exception as e:
            messagebox.showerror("Error", f"Failed to archive selected file:\n{e}")
            return

        try:
            self.freqs, self.fft_avg, self.fft_last = self.load_csv(str(archived_input))
        except Exception as e:
            messagebox.showerror("Error", f"Failed to read CSV:\n{e}")
            return

        results = self.find_resonance_and_overtones()

        # Clear old results
        for iid in self.tree.get_children():
            self.tree.delete(iid)

        # Insert new results
        for harmonic, freq, avg, last, noise in results:
            self.tree.insert(
                "",
                "end",
                values=(harmonic, f"{freq:.2f}", f"{avg:.2f}", f"{last:.2f}"),
            )

        try:
            output_csv = self.export_results(run_id, selected_path, archived_input, results)
        except Exception as e:
            messagebox.showerror("Error", f"Failed to write output files:\n{e}")
            return
        self.run_id = run_id

        if self.fundamental_freq is None:
            self.status.config(
                text=f"No strong harmonic series found. Results exported to {output_csv.name}"
            )
        else:
            self.status.config(
                text=f"Fundamental ~ {self.fundamental_freq:.2f} Hz. Results exported to {output_csv.name}"
            )

    def load_csv(self, path):
        freqs, fft_avg, fft_last = [], [], []
        with open(path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                freqs.append(float(row["Frequency (Hz)"]))
                fft_avg.append(float(row["FFT(average)"]))
                fft_last.append(float(row["FFT(last run)"]))
        return np.array(freqs), np.array(fft_avg), np.array(fft_last)

    def find_resonance_and_overtones(self):
        baseline = np.median(self.fft_avg)
        mad = np.median(np.abs(self.fft_avg - baseline)) + 1e-9

        # Candidate maxima with dynamic prominence threshold.
        prominence = max(8.0, 4.0 * mad)
        min_spacing = max(3, int(0.003 * len(self.fft_avg)))
        peaks, _ = find_peaks(self.fft_avg, prominence=prominence, distance=min_spacing)

        if len(peaks) == 0:
            self.peaks = []
            self.fundamental_freq = None
            return []

        # Pick fundamental from strongest peaks, then take the lowest frequency among them.
        order = np.argsort(self.fft_avg[peaks])[::-1]
        top_k = peaks[order[: min(25, len(order))]]
        fundamental_idx = top_k[np.argmin(self.freqs[top_k])]

        # Average nearby split peaks to refine the fundamental estimate.
        f0_seed = self.freqs[fundamental_idx]
        near_bw = max(2.0, 0.01 * f0_seed)
        near_peaks = peaks[np.abs(self.freqs[peaks] - f0_seed) <= near_bw]
        near_weights = self.fft_avg[near_peaks]
        self.fundamental_freq = float(np.average(self.freqs[near_peaks], weights=near_weights))

        fundamental_amp = float(self.fft_avg[fundamental_idx])
        min_harmonic_amp = max(baseline + 2.5 * mad, 0.03 * fundamental_amp)

        harmonics = [(1, fundamental_idx)]
        # Keep the first few harmonics (fundamental + overtones) to avoid clutter.
        max_harmonic = min(3, int(self.freqs[-1] / self.fundamental_freq))
        for n in range(2, max_harmonic + 1):
            target = n * self.fundamental_freq
            tol_hz = max(2.0, 0.02 * target)
            near = peaks[np.abs(self.freqs[peaks] - target) <= tol_hz]
            if len(near) == 0:
                continue

            i = near[np.argmax(self.fft_avg[near])]
            if self.fft_avg[i] < min_harmonic_amp:
                continue
            harmonics.append((n, i))

        results = []
        self.peaks = [idx for _, idx in harmonics]
        for n, i in harmonics:
            avg = self.fft_avg[i]
            last = self.fft_last[i]
            noise = abs(last - avg) / avg * 100 if avg != 0 else 0
            label = "Fundamental" if n == 1 else f"{n}x"
            results.append((label, self.freqs[i], avg, last, noise))

        return results

    def plot_spectrum(self):
        if self.freqs is None:
            messagebox.showinfo("No Data", "Load a CSV file first")
            return

        self.ensure_storage_dirs()
        fig, ax = plt.subplots(figsize=(10,6))
        ax.plot(self.freqs, self.fft_avg, label="FFT(average)", color="blue")
        ax.plot(self.freqs, self.fft_last, label="FFT(last run)", color="orange", alpha=0.6)

        # Mark only fundamental/harmonics.
        if self.peaks is not None:
            ax.scatter(self.freqs[self.peaks], self.fft_avg[self.peaks],
                    color="green", label="Fundamental + Harmonics")

        if self.fundamental_freq is not None:
            ax.axvline(self.fundamental_freq, color="green", linestyle="--", alpha=0.3)

        ax.set_xlabel("Frequency (Hz)")
        ax.set_ylabel("FFT Amplitude")
        ax.set_title("Resonance Detection (Fundamental + Harmonics Only)")
        ax.legend()
        ax.grid(True)

        plot_run_id = self.run_id or datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        output_plot = OUTPUT_DIR / f"{plot_run_id}_resonance_spectrum.png"
        fig.savefig(output_plot, dpi=150, bbox_inches="tight")
        self.status.config(text=f"Spectrum plot saved to {output_plot.name}")

        plt.show()

    def ensure_storage_dirs(self):
        INPUT_DIR.mkdir(parents=True, exist_ok=True)
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    def archive_selected_input(self, selected_path: Path, run_id: str) -> Path:
        archived_name = f"{run_id}_{selected_path.name}"
        archived_path = INPUT_DIR / archived_name
        shutil.copy2(selected_path, archived_path)

        metadata = {
            "run_id": run_id,
            "experiment": "resonance",
            "record_type": "input",
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "source_file": str(selected_path),
            "archived_file": str(archived_path),
            "file_size_bytes": archived_path.stat().st_size,
            "sha256": self.file_sha256(archived_path),
        }
        metadata_path = INPUT_DIR / f"{archived_path.stem}.metadata.json"
        with metadata_path.open("w", encoding="utf-8") as f:
            json.dump(metadata, f, indent=2)
        return archived_path

    def export_results(
        self,
        run_id: str,
        selected_path: Path,
        archived_input: Path,
        results,
    ) -> Path:
        output_csv = OUTPUT_DIR / f"{run_id}_resonance_results.csv"
        with output_csv.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(
                ["Harmonic", "Frequency (Hz)", "FFT(average)", "FFT(last run)", "Noise (%)"]
            )
            for harmonic, freq, avg, last, noise in results:
                writer.writerow(
                    [harmonic, f"{freq:.6f}", f"{avg:.6f}", f"{last:.6f}", f"{noise:.6f}"]
                )

        output_metadata = {
            "run_id": run_id,
            "experiment": "resonance",
            "record_type": "output",
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "source_file": str(selected_path),
            "archived_input_file": str(archived_input),
            "result_file": str(output_csv),
            "result_rows": len(results),
            "fundamental_frequency_hz": self.fundamental_freq,
            "peak_count": 0 if self.peaks is None else len(self.peaks),
        }
        output_metadata_path = OUTPUT_DIR / f"{output_csv.stem}.metadata.json"
        with output_metadata_path.open("w", encoding="utf-8") as f:
            json.dump(output_metadata, f, indent=2)
        return output_csv

    def file_sha256(self, path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                digest.update(chunk)
        return digest.hexdigest()


if __name__ == "__main__":
    root = tk.Tk()
    app = ResonanceApp(root)
    root.mainloop()
