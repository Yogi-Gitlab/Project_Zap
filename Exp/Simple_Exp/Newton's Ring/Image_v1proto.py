import math
import csv
import hashlib
import json
import shutil
from datetime import datetime
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog
from tkinter import ttk
import os
import sys
import ctypes
from pathlib import Path
from PIL import Image, ImageTk, ImageOps


def resource_path(relative_path):
    # Works for both normal execution and PyInstaller onefile bundles.
    base_path = getattr(sys, "_MEIPASS", os.path.abspath("."))
    return os.path.join(base_path, relative_path)


def set_windows_app_id(app_id="ImageMeasureApp.Loges.1"):
    # Ensures taskbar groups this process as the app (not generic python).
    if os.name != "nt":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except Exception:
        pass

PROJECT_ROOT = Path(__file__).resolve().parents[3]
FILES_ROOT = PROJECT_ROOT / "Files"
INPUT_DIR = FILES_ROOT / "input"
OUTPUT_DIR = FILES_ROOT / "output"

class ImageMeasureApp:
    def __init__(self, root, standalone=True, on_back=None):
        self.root = root
        self.standalone = bool(standalone)
        self.on_back = on_back
        top_level = self.root.winfo_toplevel()
        if self.standalone:
            top_level.title("Image Distance Measure")
        self.apply_app_icon(top_level)
        self.img = None
        self.tkimg = None
        self.img_id = None
        self.overlays = []
        self.grid_ids = []
        self.temp_overlays = []
        self.points = []
        self.results = []  # list of (measure_id, seg_idx, x1,y1,x2,y2,distance)
        self.measurement_id = 0
        self.grid_size = 32
        self.show_grid = True

        # anchor mode state
        self.anchor_marker_id = None
        self.run_id = None
        self.source_file_path = None
        self.archived_input_path = None


        ctrl = tk.Frame(self.root)
        ctrl.pack(fill="x", padx=6, pady=6)
        tk.Button(ctrl, text="Open Image", command=self.open_image).pack(side="left")
        tk.Button(ctrl, text="Reset Points", command=self.reset_points).pack(side="left")
        tk.Button(ctrl, text="Gray+Contrast", command=self.apply_grayscale_contrast).pack(side="left")
        tk.Button(ctrl, text="Newton Calc", command=self.newton_calc).pack(side="left")
        self.vline_enabled = tk.BooleanVar(value=False)
        self.hline_enabled = tk.BooleanVar(value=False)
        tk.Checkbutton(ctrl, text="V Ref Line", variable=self.vline_enabled, command=self.toggle_vline).pack(side="left")
        tk.Checkbutton(ctrl, text="H Ref Line", variable=self.hline_enabled, command=self.toggle_hline).pack(side="left")
        # anchor toggle - fixes one line endpoint at reference point intersection
        self.anchor_enabled = tk.BooleanVar(value=False)
        tk.Checkbutton(ctrl, text="Anchor to ref point", variable=self.anchor_enabled, command=self.on_anchor_toggle).pack(side="left")
        tk.Button(ctrl, text="Set Scale", command=self.start_set_scale).pack(side="left")
        tk.Button(ctrl, text=("Quit" if self.standalone else "Close"), command=self.handle_close).pack(side="right")

        self.status = tk.Label(self.root, text="Open an image to begin", anchor="w")
        self.status.pack(fill="x", padx=6)

        self.canvas = tk.Canvas(self.root, cursor="cross")
        self.canvas.pack(expand=True, fill="both")
        self.canvas.bind("<Button-1>", self.on_click)
        self.canvas.bind("<Motion>", self.on_motion)
        # use right-click to set/move reference lines or scale points
        self.canvas.bind("<Button-3>", self.on_right_click)
        self.canvas.bind("<B3-Motion>", self.on_right_drag)
        # left-drag for ref-line moving (only when clicking near a line)
        self.canvas.bind("<B1-Motion>", self.on_left_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_left_release)

        # reference line state
        self.vline_id = None
        self.hline_id = None
        self.vline_x = None
        self.hline_y = None
        self.scale_mode = False
        self.scale_points = []
        self.px_per_cm = None
        self.dragging_vline = False
        self.dragging_hline = False
        self.drag_tolerance = 6

        # Results table below the canvas
        results_frame = tk.Frame(self.root)
        results_frame.pack(fill="x", padx=6, pady=6)
        cols = ("measure","segment","x1","y1","x2","y2","distance_px","distance_cm")
        self.tree = ttk.Treeview(results_frame, columns=cols, show="headings", height=6)
        for c in cols:
            self.tree.heading(c, text=c)
            self.tree.column(c, width=70, anchor="center")
        self.tree.pack(side="left", fill="x", expand=True)
        scrollbar = ttk.Scrollbar(results_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscroll=scrollbar.set)
        scrollbar.pack(side="right", fill="y")

        # Export and clear buttons
        btn_frame = tk.Frame(self.root)
        btn_frame.pack(fill="x", padx=6, pady=(0,6))
        tk.Button(btn_frame, text="Export All CSV", command=self.export_all_csv).pack(side="left")
        tk.Button(btn_frame, text="Clear Results", command=self.clear_results).pack(side="left")

    def handle_close(self):
        if callable(self.on_back):
            self.on_back()
            return
        if self.standalone:
            self.root.winfo_toplevel().quit()
        else:
            try:
                self.root.destroy()
            except Exception:
                pass

    def apply_grayscale_contrast(self):
        # convert current image to high-contrast grayscale for easier measurement
        if not self.img:
            self.status.config(text="Load an image first")
            return
        # convert to L mode then apply autocontrast
        gray = self.img.convert("L")
        gray = ImageOps.autocontrast(gray, cutoff=2)
        # keep RGBA for canvas compatibility
        self.img = gray.convert("RGBA")
        self.tkimg = ImageTk.PhotoImage(self.img)
        if self.img_id:
            self.canvas.itemconfig(self.img_id, image=self.tkimg)
        self.redraw_grid()
        self.status.config(text="Image converted to grayscale with enhanced contrast")

    def newton_calc(self):
        """Open a dialog to compute wavelength using Newton's rings formula:
        lambda = (D_{m+p}^2 - D_m^2) / (4 * p * R)

        All diameters and radius are expected in millimetres (mm). Result shown in mm and nm.
        """
        dlg = tk.Toplevel(self.root)
        dlg.title("Newton's Rings Calculator")
        dlg.transient(self.root)
        dlg.grab_set()

        frm = ttk.Frame(dlg, padding=12)
        frm.pack(fill="both", expand=True)

        ttk.Label(frm, text="D_m (mm):").grid(row=0, column=0, sticky="e", pady=4)
        ent_dm = ttk.Entry(frm)
        ent_dm.grid(row=0, column=1, pady=4)

        ttk.Label(frm, text="D_{m+p} (mm):").grid(row=1, column=0, sticky="e", pady=4)
        ent_dmp = ttk.Entry(frm)
        ent_dmp.grid(row=1, column=1, pady=4)

        ttk.Label(frm, text="R (mm):").grid(row=2, column=0, sticky="e", pady=4)
        ent_r = ttk.Entry(frm)
        ent_r.grid(row=2, column=1, pady=4)

        ttk.Label(frm, text="p (integer):").grid(row=3, column=0, sticky="e", pady=4)
        ent_p = ttk.Entry(frm)
        ent_p.grid(row=3, column=1, pady=4)
        ent_p.insert(0, "1")

        res_var = tk.StringVar(value="")
        ttk.Label(frm, textvariable=res_var, foreground="blue").grid(row=5, column=0, columnspan=2, pady=(8,0))

        def on_ok():
            try:
                Dm = float(ent_dm.get())
                Dmp = float(ent_dmp.get())
                R = float(ent_r.get())
                p = int(float(ent_p.get()))
            except Exception:
                messagebox.showerror("Input Error", "Please enter numeric values for diameters and radius, integer for p.")
                return
            if p <= 0 or R <= 0:
                messagebox.showerror("Input Error", "R and p must be positive.")
                return
            if Dmp <= Dm:
                messagebox.showerror("Input Error", "D_{m+p} must be larger than D_m.")
                return

            # formula: lambda = (D_{m+p}^2 - D_m^2) / (4 * p * R)
            # inputs in mm => lambda in mm; convert to nm for convenience
            lambda_mm = (Dmp * Dmp - Dm * Dm) / (4.0 * p * R)
            lambda_m = lambda_mm * 1e-3
            lambda_nm = lambda_m * 1e9

            res_text = f"λ = {lambda_mm:.6e} mm = {lambda_nm:.3f} nm"
            res_var.set(res_text)
            self.status.config(text=f"Newton calc done: {lambda_nm:.3f} nm")
            # also show a message box with results
            messagebox.showinfo("Result", f"Wavelength:\n{res_text}")

        def on_cancel():
            dlg.destroy()

        btns = ttk.Frame(frm)
        btns.grid(row=4, column=0, columnspan=2, pady=8)
        ttk.Button(btns, text="OK", command=on_ok).pack(side="left", padx=6)
        ttk.Button(btns, text="Cancel", command=on_cancel).pack(side="left", padx=6)

        dlg.wait_window()

    def open_image(self):
        self.ensure_storage_dirs()
        path = filedialog.askopenfilename(filetypes=[("Image files", "*.png;*.jpg;*.jpeg;*.bmp;*.gif"), ("All files", "*.*")])
        if not path:
            return
        try:
            img = Image.open(path)
        except Exception as e:
            messagebox.showerror("Error", f"Cannot open image:\n{e}")
            return
        # If image is a high-bit (32-bit integer/float) mode, convert to 8-bit grayscale
        # 'I' and 'F' are 32-bit integer and float modes in Pillow.
        if img.mode in ("I", "F") or (hasattr(img, "mode") and str(img.mode).startswith("I;")):
            img = img.convert("L")
        else:
            img = img.convert("RGBA")
        self.img = img
        self.tkimg = ImageTk.PhotoImage(self.img)
        self.canvas.config(width=self.tkimg.width(), height=self.tkimg.height())
        self.canvas.delete("all")
        self.img_id = self.canvas.create_image(0, 0, anchor="nw", image=self.tkimg)
        self.results.clear()
        self.measurement_id = 0
        for iid in self.tree.get_children():
            self.tree.delete(iid)
        self.overlays.clear()
        self.points.clear()
        # reset reference lines and scale points when loading a new image
        self.vline_id = None
        self.hline_id = None
        self.vline_x = None
        self.hline_y = None
        self.scale_mode = False
        self.scale_points = []
        # remove any existing anchor marker as references have been cleared
        self.update_anchor_marker()
        # draw grid overlay (persistent until next image)
        # draw grid overlay (persistent until next image)
        self.redraw_grid()
        # draw reference lines if positions exist
        if self.vline_x is not None:
            if self.vline_id:
                self.canvas.coords(self.vline_id, self.vline_x, 0, self.vline_x, self.tkimg.height())
            else:
                self.vline_id = self.canvas.create_line(self.vline_x, 0, self.vline_x, self.tkimg.height(), fill="cyan", width=2)
        if self.hline_y is not None:
            if self.hline_id:
                self.canvas.coords(self.hline_id, 0, self.hline_y, self.tkimg.width(), self.hline_y)
            else:
                self.hline_id = self.canvas.create_line(0, self.hline_y, self.tkimg.width(), self.hline_y, fill="cyan", width=2)
        run_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        source_path = Path(path)
        try:
            self.archived_input_path = self.archive_selected_input(source_path, run_id)
        except Exception as e:
            messagebox.showerror("Error", f"Failed to archive selected image:\n{e}")
            return
        self.run_id = run_id
        self.source_file_path = source_path
        self.persist_output_artifacts(reason="image_loaded")
        self.status.config(text=f"Opened: {path}  —  Click two points to measure distance")

    def reset_points(self):
        for oid in self.overlays:
            self.canvas.delete(oid)
        self.overlays.clear()
        for tid in self.temp_overlays:
            self.canvas.delete(tid)
        self.temp_overlays.clear()
        self.points.clear()
        self.status.config(text="Points reset. Click two points to measure distance")

    def redraw_grid(self):
        # remove old grid lines and redraw according to current grid_size
        for gid in self.grid_ids:
            try:
                self.canvas.delete(gid)
            except Exception:
                pass
        self.grid_ids.clear()
        if not self.show_grid or self.grid_size <= 1 or not self.tkimg:
            return
        w, h = self.tkimg.width(), self.tkimg.height()
        # horizontal grid: align so that self.vline_x (if set) falls on a grid line
        if self.vline_x is None:
            start_x = 0
        else:
            # find a start <= 0 such that adding multiples of grid_size will include vline_x
            start_x = self.vline_x
            while start_x > 0:
                start_x -= self.grid_size
        x = start_x
        while x < w:
            if x >= 0:
                gid = self.canvas.create_line(int(x), 0, int(x), h, fill="#444444", dash=(2,))
                self.grid_ids.append(gid)
            x += self.grid_size

        # vertical grid: align so that self.hline_y (if set) falls on a grid line
        if self.hline_y is None:
            start_y = 0
        else:
            start_y = self.hline_y
            while start_y > 0:
                start_y -= self.grid_size
        y = start_y
        while y < h:
            if y >= 0:
                gid = self.canvas.create_line(0, int(y), w, int(y), fill="#444444", dash=(2,))
                self.grid_ids.append(gid)
            y += self.grid_size

    def on_right_click(self, event):
        # Right-click behavior: set/move reference lines or select scale points
        x, y = event.x, event.y
        if self.scale_mode:
            # collect two points for scale
            self.scale_points.append((x, y))
            if len(self.scale_points) == 2:
                (x1, y1), (x2, y2) = self.scale_points
                pix_dist = math.hypot(x2 - x1, y2 - y1)
                # ask user for real distance in cm
                cm = simpledialog.askfloat("Scale", "Enter real distance between selected points (cm):", minvalue=0.0001)
                if cm and pix_dist > 0:
                    self.px_per_cm = pix_dist / cm
                    # set grid to 1 cm spacing in pixels
                    self.grid_size = max(1, int(round(self.px_per_cm)))
                    self.redraw_grid()
                    self.status.config(text=f"Scale set: {self.px_per_cm:.3f} px/cm — grid updated")
                else:
                    self.status.config(text="Scale setting cancelled or invalid")
                self.scale_mode = False
                self.scale_points = []
            else:
                self.status.config(text="Scale point 1 set — select second point (right-click)")
            return

        # place or move vertical/horizontal reference lines if enabled
        if self.vline_enabled.get():
            self.vline_x = max(0, min(x, self.tkimg.width() - 1))
            if self.vline_id:
                self.canvas.coords(self.vline_id, self.vline_x, 0, self.vline_x, self.tkimg.height())
            else:
                self.vline_id = self.canvas.create_line(self.vline_x, 0, self.vline_x, self.tkimg.height(), fill="cyan", width=2)
            self.status.config(text=f"Vertical ref line set at x={self.vline_x}")
        if self.hline_enabled.get():
            self.hline_y = max(0, min(y, self.tkimg.height() - 1))
            if self.hline_id:
                self.canvas.coords(self.hline_id, 0, self.hline_y, self.tkimg.width(), self.hline_y)
            else:
                self.hline_id = self.canvas.create_line(0, self.hline_y, self.tkimg.width(), self.hline_y, fill="cyan", width=2)
            self.status.config(text=f"Horizontal ref line set at y={self.hline_y}")
        # if either reference moved, refresh anchor marker
        self.update_anchor_marker()

    def on_right_drag(self, event):
        x, y = event.x, event.y
        if self.vline_enabled.get() and self.vline_id:
            self.vline_x = max(0, min(x, self.tkimg.width() - 1))
            self.canvas.coords(self.vline_id, self.vline_x, 0, self.vline_x, self.tkimg.height())
        if self.hline_enabled.get() and self.hline_id:
            self.hline_y = max(0, min(y, self.tkimg.height() - 1))
            self.canvas.coords(self.hline_id, 0, self.hline_y, self.tkimg.width(), self.hline_y)
        # update anchor marker after dragging reference lines
        self.update_anchor_marker()

    def on_left_drag(self, event):
        # Move reference line while dragging (initiated by on_click)
        x, y = event.x, event.y
        if self.dragging_vline and self.vline_id:
            self.vline_x = max(0, min(x, self.tkimg.width() - 1))
            self.canvas.coords(self.vline_id, self.vline_x, 0, self.vline_x, self.tkimg.height())
            self.status.config(text=f"Dragging vertical ref line (x={self.vline_x})")
        if self.dragging_hline and self.hline_id:
            self.hline_y = max(0, min(y, self.tkimg.height() - 1))
            self.canvas.coords(self.hline_id, 0, self.hline_y, self.tkimg.width(), self.hline_y)
            self.status.config(text=f"Dragging horizontal ref line (y={self.hline_y})")

    def on_left_release(self, event):
        # Finish dragging
        if self.dragging_vline:
            self.dragging_vline = False
            self.status.config(text=f"Vertical ref line set at x={self.vline_x}")
        if self.dragging_hline:
            self.dragging_hline = False
            self.status.config(text=f"Horizontal ref line set at y={self.hline_y}")

    def toggle_vline(self):
        self._toggle_line(is_v=True)

    def toggle_hline(self):
        self._toggle_line(is_v=False)

    def _toggle_line(self, is_v=True):
        if not self.img:
            (self.vline_enabled if is_v else self.hline_enabled).set(False)
            self.status.config(text="Open an image first to set reference lines")
            return
        var = self.vline_enabled if is_v else self.hline_enabled
        pos_name = 'vline_x' if is_v else 'hline_y'
        id_name = 'vline_id' if is_v else 'hline_id'
        setattr(self, pos_name, getattr(self, pos_name) or ((self.tkimg.width() if is_v else self.tkimg.height())//2))
        if var.get():
            if getattr(self, id_name):
                self.canvas.coords(getattr(self, id_name), *((getattr(self, pos_name),0,getattr(self, pos_name),self.tkimg.height()) if is_v else (0,getattr(self, pos_name),self.tkimg.width(),getattr(self, pos_name))))
            else:
                if is_v:
                    setattr(self, id_name, self.canvas.create_line(self.vline_x,0,self.vline_x,self.tkimg.height(),fill='cyan',width=2))
                else:
                    setattr(self, id_name, self.canvas.create_line(0,self.hline_y,self.tkimg.width(),self.hline_y,fill='cyan',width=2))
            self.status.config(text=(f"Vertical ref line enabled at x={self.vline_x}" if is_v else f"Horizontal ref line enabled at y={self.hline_y}"))
        else:
            if getattr(self, id_name):
                self.canvas.delete(getattr(self, id_name)); setattr(self, id_name, None)
            setattr(self, pos_name, None)
            self.status.config(text=("Vertical ref line disabled" if is_v else "Horizontal ref line disabled"))
        # update anchor marker whenever a reference line is toggled
        self.update_anchor_marker()

    def on_anchor_toggle(self):
        # called when user toggles anchor checkbox
        if self.anchor_enabled.get():
            self.status.config(text="Anchor mode enabled")
        else:
            self.status.config(text="Anchor mode disabled")
        self.update_anchor_marker()

    def update_anchor_marker(self):
        # draw or remove visual marker at intersection of ref lines when anchor mode active
        # keep separate from overlays so reset_points won't clear it
        if self.anchor_marker_id:
            try:
                self.canvas.delete(self.anchor_marker_id)
            except Exception:
                pass
            self.anchor_marker_id = None
        if self.anchor_enabled.get() and self.vline_x is not None and self.hline_y is not None:
            r = 4
            self.anchor_marker_id = self.canvas.create_oval(
                self.vline_x - r, self.hline_y - r,
                self.vline_x + r, self.hline_y + r,
                outline="blue", width=2
            )

    def start_set_scale(self):
        if not self.img:
            self.status.config(text="Open an image first to set scale")
            return
        self.scale_mode = True
        self.scale_points = []
        self.status.config(text="Scale mode: right-click two points corresponding to a known distance")

    def on_click(self, event):
        if not self.img:
            self.status.config(text="Open an image first")
            return
        x, y = event.x, event.y
        # if click is near a reference line and that ref-line is enabled, start dragging instead of placing a measurement point
        if self.vline_enabled.get() and self.vline_x is not None and abs(x - self.vline_x) <= self.drag_tolerance:
            self.dragging_vline = True
            self.status.config(text=f"Dragging vertical ref line (x={self.vline_x})")
            return
        if self.hline_enabled.get() and self.hline_y is not None and abs(y - self.hline_y) <= self.drag_tolerance:
            self.dragging_hline = True
            self.status.config(text=f"Dragging horizontal ref line (y={self.hline_y})")
            return
        # anchor mode: first endpoint locked to ref intersection
        if self.anchor_enabled.get():
            if self.vline_x is None or self.hline_y is None:
                self.status.config(text="Anchor mode requires both reference lines set")
                return
            ref_pt = (self.vline_x, self.hline_y)
            if not self.points:
                # start measurement with fixed point
                self.points.append(ref_pt)
                self.status.config(text=f"Anchor fixed at ({ref_pt[0]},{ref_pt[1]}); click to place second point")
                return
            # otherwise let the click fall through to treat as second point
        # Keep clicks inside the image bounds
        if x < 0 or y < 0 or x >= self.tkimg.width() or y >= self.tkimg.height():
            return
        # Draw point marker for the clicked point
        r = max(2, int(min(self.tkimg.width(), self.tkimg.height()) * 0.006))
        pid = self.canvas.create_oval(x - r, y - r, x + r, y + r, fill="red", outline="black")
        self.overlays.append(pid)
        self.points.append((x, y))
        # If first point placed, keep motion preview; if second, finalize and clear temp overlays
        if len(self.points) == 1:
            px, py = self.points[0]
            self.status.config(text=f"Point1: ({px},{py})  Move mouse to preview, click second point")
        if len(self.points) == 2:
            # remove any temp preview overlays
            for tid in self.temp_overlays:
                self.canvas.delete(tid)
            self.temp_overlays.clear()
            (x1, y1), (x2, y2) = self.points
            # draw final line
            line_id = self.canvas.create_line(x1, y1, x2, y2, fill="lime", width=2)
            self.overlays.append(line_id)
            # sample dark representative points along the finalized line
            reps = self.sample_dark_points_along_line(x1, y1, x2, y2, threshold=80)
            # compute distances between consecutive representative dark fringes
            distances = []
            for i in range(len(reps) - 1):
                (ax, ay), (bx, by) = reps[i], reps[i + 1]
                d = math.hypot(bx - ax, by - ay)
                distances.append((i, ax, ay, bx, by, d))
            # fallback: if no representative dark fringes found, store single distance between endpoints
            if not distances:
                d = math.hypot(x2 - x1, y2 - y1)
                distances = [(0, x1, y1, x2, y2, d)]
            # append to results table (allow multiple measurements)
            self.measurement_id += 1
            for row in distances:
                seg_idx, ax, ay, bx, by, d = row
                d_cm = d / self.px_per_cm if self.px_per_cm else 0
                self.results.append((self.measurement_id, seg_idx, ax, ay, bx, by, d, d_cm))
                self.tree.insert("", "end", values=(self.measurement_id, seg_idx, ax, ay, bx, by, f"{d:.6f}", f"{d_cm:.6f}"))
            total = sum(row[5] for row in distances)
            self.status.config(text=f"Measurement {self.measurement_id}: {len(distances)} segments — Total: {total:.2f} px")
            # allow further measurements without manual reset
            # draw persistent markers and labels for representative dark points and segment distances
            if reps:
                # markers for representative points
                for (px, py) in reps:
                    mid = self.canvas.create_oval(px - 3, py - 3, px + 3, py + 3, fill="#0000FF", outline="white")
                    self.overlays.append(mid)
                # labels for per-segment distances
                for i in range(len(reps) - 1):
                    (ax, ay), (bx, by) = reps[i], reps[i + 1]
                    d = math.hypot(bx - ax, by - ay)
                    mx, my = (ax + bx) / 2, (ay + by) / 2
                    tid = self.canvas.create_text(mx + 6, my - 6, text=f"{d:.2f}", fill="yellow", anchor="nw", font=("Arial", 10, "bold"))
                    self.overlays.append(tid)
            else:
                # if no reps, show endpoints marker and distance label
                a_mark = self.canvas.create_oval(x1 - 3, y1 - 3, x1 + 3, y1 + 3, fill="#0000FF", outline="white")
                b_mark = self.canvas.create_oval(x2 - 3, y2 - 3, x2 + 3, y2 + 3, fill="#0000FF", outline="white")
                self.overlays.extend([a_mark, b_mark])
                mx, my = (x1 + x2) / 2, (y1 + y2) / 2
                tid = self.canvas.create_text(mx + 6, my - 6, text=f"{total:.2f}", fill="yellow", anchor="nw", font=("Arial", 12, "bold"))
                self.overlays.append(tid)
            self.points = []
            self.persist_output_artifacts(reason="measurement_updated")
        elif len(self.points) == 1:
            pass
        else:
            self.status.config(text="")

    def on_motion(self, event):
        # live preview when exactly one point is placed
        if not self.img:
            return
        if len(self.points) != 1:
            return
        x, y = event.x, event.y
        if x < 0 or y < 0 or x >= self.tkimg.width() or y >= self.tkimg.height():
            return
        # clear previous temp overlays
        for tid in self.temp_overlays:
            self.canvas.delete(tid)
        self.temp_overlays.clear()
        x1, y1 = self.points[0]
        # preview line
        line_id = self.canvas.create_line(x1, y1, x, y, fill="#00FF88", width=1, dash=(4,2))
        self.temp_overlays.append(line_id)

        # sample dark points along the line and mark representative points
        reps = self.sample_dark_points_along_line(x1, y1, x, y, threshold=80)
        # draw markers for representative dark segments
        for (px, py) in reps:
            mark = self.canvas.create_oval(px - 3, py - 3, px + 3, py + 3, fill="#0000FF", outline="white")
            self.temp_overlays.append(mark)

        # compute distances between consecutive representative points
        distances = []
        for i in range(len(reps) - 1):
            (ax, ay), (bx, by) = reps[i], reps[i + 1]
            d = math.hypot(bx - ax, by - ay)
            distances.append(d)
            mx, my = (ax + bx) / 2, (ay + by) / 2
            tid = self.canvas.create_text(mx + 6, my - 6, text=f"{d:.2f}", fill="yellow", anchor="nw", font=("Arial", 10, "bold"))
            self.temp_overlays.append(tid)

        dist_total = sum(distances) if distances else math.hypot(x - x1, y - y1)
        if self.anchor_enabled.get():
            self.status.config(text=f"Anchor@({x1},{y1})  Preview: ({x},{y})  Segments: {len(reps)}  Total: {dist_total:.2f} px")
        else:
            self.status.config(text=f"Point1: ({x1},{y1})  Preview: ({x},{y})  Segments: {len(reps)}  Total: {dist_total:.2f} px")

    def sample_dark_points_along_line(self, x1, y1, x2, y2, threshold=80):
        # Return representative points for contiguous dark pixel runs along the line.
        img = self.img
        if img is None:
            return []
        # Ensure coordinates are integers and within bounds
        w, h = img.size
        dx = x2 - x1
        dy = y2 - y1
        length = int(max(1, math.hypot(dx, dy)))
        visited = set()
        dark_runs = []
        run = []
        for i in range(length + 1):
            t = i / max(1, length)
            xi = int(round(x1 + dx * t))
            yi = int(round(y1 + dy * t))
            if xi < 0 or yi < 0 or xi >= w or yi >= h:
                continue
            if (xi, yi) in visited:
                continue
            visited.add((xi, yi))
            # get intensity (grayscale)
            try:
                px = img.getpixel((xi, yi))
            except Exception:
                continue
            if isinstance(px, tuple):
                # RGB or RGBA
                r, g, b = px[0], px[1], px[2]
                intensity = 0.299 * r + 0.587 * g + 0.114 * b
            else:
                intensity = float(px)
            if intensity <= threshold:
                run.append((xi, yi))
            else:
                if run:
                    # finalize run: use centroid as representative
                    sx = sum(p[0] for p in run) / len(run)
                    sy = sum(p[1] for p in run) / len(run)
                    dark_runs.append((int(round(sx)), int(round(sy))))
                    run = []
        if run:
            sx = sum(p[0] for p in run) / len(run)
            sy = sum(p[1] for p in run) / len(run)
            dark_runs.append((int(round(sx)), int(round(sy))))
        return dark_runs

    def save_distances_csv(self, reps, distances, path=None):
        # distances: list of tuples (index, x1, y1, x2, y2, distance)
        if path is None:
            path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV files","*.csv"), ("All files","*.*")], title="Save distances as CSV")
            if not path:
                return
        try:
            with open(path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(["index", "x1", "y1", "x2", "y2", "distance_px", "distance_cm"])
                for row in distances:
                    writer.writerow([row[0], row[1], row[2], row[3], row[4], f"{row[5]:.6f}", f"{row[6]:.6f}"])
        except Exception as e:
            messagebox.showerror("Error", f"Failed to save CSV:\n{e}")
            return
        messagebox.showinfo("Saved", f"Distances saved to:\n{path}")

    def export_all_csv(self, path=None):
        if not self.results:
            messagebox.showinfo("No Data", "No measurement results to export")
            return
        if path is None:
            path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV files","*.csv"), ("All files","*.*")], title="Export all results as CSV")
            if not path:
                return
        try:
            with open(path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(["measurement_id","segment_index","x1","y1","x2","y2","distance_px","distance_cm"])
                for row in self.results:
                    writer.writerow([row[0], row[1], row[2], row[3], row[4], row[5], f"{row[6]:.6f}", f"{row[7]:.6f}"])
        except Exception as e:
            messagebox.showerror("Error", f"Failed to export CSV:\n{e}")
            return
        self.persist_output_artifacts(reason="manual_export", extra={"user_export_path": str(path)})
        messagebox.showinfo("Exported", f"All results exported to:\n{path}")

    def clear_results(self):
        self.results.clear()
        try:
            for iid in self.tree.get_children():
                self.tree.delete(iid)
        except Exception:
            pass
        self.persist_output_artifacts(reason="results_cleared")
        self.status.config(text="Results cleared")

    def ensure_storage_dirs(self):
        INPUT_DIR.mkdir(parents=True, exist_ok=True)
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    def file_sha256(self, path):
        digest = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def archive_selected_input(self, selected_path, run_id):
        self.ensure_storage_dirs()
        archived_name = f"{run_id}_{selected_path.name}"
        archived_path = INPUT_DIR / archived_name
        shutil.copy2(selected_path, archived_path)

        metadata = {
            "run_id": run_id,
            "experiment": "newtons_ring",
            "record_type": "input",
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "source_file": str(selected_path),
            "archived_file": str(archived_path),
            "file_size_bytes": archived_path.stat().st_size,
            "sha256": self.file_sha256(archived_path),
        }
        metadata_path = INPUT_DIR / f"{archived_path.stem}.metadata.json"
        with open(metadata_path, "w", encoding="utf-8") as f:
            json.dump(metadata, f, indent=2)
        return archived_path

    def persist_output_artifacts(self, reason="updated", extra=None):
        if not self.run_id:
            return
        self.ensure_storage_dirs()

        output_csv = OUTPUT_DIR / f"{self.run_id}_newtons_ring_results.csv"
        with open(output_csv, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["measurement_id", "segment_index", "x1", "y1", "x2", "y2", "distance_px", "distance_cm"])
            for row in self.results:
                writer.writerow([
                    row[0], row[1], row[2], row[3], row[4], row[5],
                    f"{row[6]:.6f}", f"{row[7]:.6f}"
                ])

        output_metadata = {
            "run_id": self.run_id,
            "experiment": "newtons_ring",
            "record_type": "output",
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "reason": reason,
            "source_file": None if self.source_file_path is None else str(self.source_file_path),
            "archived_input_file": None if self.archived_input_path is None else str(self.archived_input_path),
            "result_file": str(output_csv),
            "result_rows": len(self.results),
        }
        if extra:
            output_metadata.update(extra)

        output_metadata_path = OUTPUT_DIR / f"{output_csv.stem}.metadata.json"
        with open(output_metadata_path, "w", encoding="utf-8") as f:
            json.dump(output_metadata, f, indent=2)

    def apply_app_icon(self, root):
        # Prefer ICO for Windows titlebar/taskbar. Fallback to image files.
        for fname in ("ico.ico", "app.ico", "icon.png", "icon.gif"):
            icon_path = resource_path(fname)
            if not os.path.exists(icon_path):
                continue
            try:
                if fname.lower().endswith(".ico"):
                    root.iconbitmap(icon_path)
                else:
                    root.iconphoto(True, tk.PhotoImage(file=icon_path))
                return
            except Exception:
                continue


if __name__ == "__main__":
    set_windows_app_id()
    root = tk.Tk()
    app = ImageMeasureApp(root)
    root.mainloop()
