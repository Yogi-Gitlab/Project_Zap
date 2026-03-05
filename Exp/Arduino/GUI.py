import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import threading
import matplotlib
matplotlib.use("TkAgg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import numpy as np
import pandas as pd
import os
from pathlib import Path

try:
    import serial
    import serial.tools.list_ports
    SERIAL_AVAILABLE = True
    SERIAL_IMPORT_ERROR = None
except Exception as exc:
    serial = None
    SERIAL_AVAILABLE = False
    SERIAL_IMPORT_ERROR = exc

# == Ensure all file operations occur relative to this script ('experiment_data.csv' always here) ==
BASE_DIR = Path(__file__).parent.resolve()
DATA_FILE = BASE_DIR / 'experiment_data.csv'

class PhysicsLabGUI:
    def __init__(self, root, standalone=True, on_back=None):
        self.root = root
        self.standalone = bool(standalone)
        self.on_back = on_back
        if self.standalone:
            top_level = self.root.winfo_toplevel()
            top_level.title("Physics Laboratory Data Acquisition System")
            top_level.geometry("1200x800")

        # Data management
        self.filename = str(DATA_FILE)
        self.serial_port = None
        self.is_logging = False
        self.data_df = None

        # Plot management
        self.num_plots = 1
        self.plot_configs = []
        self.live_plotting = False

        self.setup_ui()

    def setup_ui(self):
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        # Serial Port Control Section
        port_frame = ttk.LabelFrame(main_frame, text="Serial Port Configuration", padding="10")
        port_frame.grid(row=0, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=5)
        ttk.Label(port_frame, text="Select Port:").grid(row=0, column=0, padx=5)
        self.port_combo = ttk.Combobox(port_frame, values=self.get_serial_ports(),
                                       state="readonly", width=20)
        self.port_combo.grid(row=0, column=1, padx=5)
        self.refresh_btn = ttk.Button(port_frame, text="Refresh Ports", command=self.refresh_ports)
        self.refresh_btn.grid(row=0, column=2, padx=5)
        ttk.Label(port_frame, text="Baud Rate:").grid(row=0, column=3, padx=5)
        self.baud_combo = ttk.Combobox(port_frame, values=['9600', '115200'],
                                       state="readonly", width=10)
        self.baud_combo.set('9600')
        self.baud_combo.grid(row=0, column=4, padx=5)
        self.start_btn = ttk.Button(port_frame, text="Start Logging",
                                   command=self.start_logging)
        self.start_btn.grid(row=0, column=5, padx=5)
        self.stop_btn = ttk.Button(port_frame, text="Stop Logging",
                                  command=self.stop_logging, state=tk.DISABLED)
        self.stop_btn.grid(row=0, column=6, padx=5)
        if not SERIAL_AVAILABLE:
            self.port_combo.config(state=tk.DISABLED)
            self.baud_combo.config(state=tk.DISABLED)
            self.refresh_btn.config(state=tk.DISABLED)
            self.start_btn.config(state=tk.DISABLED)
            self.stop_btn.config(state=tk.DISABLED)
            ttk.Label(
                port_frame,
                text="pyserial missing. Install with: pip install pyserial",
                foreground="red"
            ).grid(row=1, column=0, columnspan=7, sticky=tk.W, padx=5, pady=(6, 0))

        # Data Table Section
        table_frame = ttk.LabelFrame(main_frame, text="Data Table", padding="10")
        table_frame.grid(row=1, column=0, columnspan=2, sticky=(tk.W, tk.E, tk.N, tk.S), pady=5)
        table_scroll_y = ttk.Scrollbar(table_frame, orient=tk.VERTICAL)
        table_scroll_x = ttk.Scrollbar(table_frame, orient=tk.HORIZONTAL)
        self.data_table = ttk.Treeview(table_frame,
                                       yscrollcommand=table_scroll_y.set,
                                       xscrollcommand=table_scroll_x.set,
                                       height=10)
        table_scroll_y.config(command=self.data_table.yview)
        table_scroll_x.config(command=self.data_table.xview)
        self.data_table.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        table_scroll_y.grid(row=0, column=1, sticky=(tk.N, tk.S))
        table_scroll_x.grid(row=1, column=0, sticky=(tk.W, tk.E))
        table_btn_frame = ttk.Frame(table_frame)
        table_btn_frame.grid(row=2, column=0, columnspan=2, pady=5)
        ttk.Button(table_btn_frame, text="Refresh Table",
                   command=self.load_data).pack(side=tk.LEFT, padx=5)
        ttk.Button(table_btn_frame, text="Export Table as Image",
                   command=self.export_table_image).pack(side=tk.LEFT, padx=5)
        ttk.Button(table_btn_frame, text="Clear Data",
                   command=self.clear_data).pack(side=tk.LEFT, padx=5)

        # Plot Config Section
        plot_config_frame = ttk.LabelFrame(main_frame, text="Plot Configuration", padding="10")
        plot_config_frame.grid(row=2, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=5)
        ttk.Label(plot_config_frame, text="Number of Plots:").grid(row=0, column=0, padx=5)
        self.num_plots_var = tk.IntVar(value=1)
        ttk.Spinbox(plot_config_frame, from_=1, to=4, textvariable=self.num_plots_var,
                    width=10, command=self.update_plot_config).grid(row=0, column=1, padx=5)
        ttk.Button(plot_config_frame, text="Configure Plots",
                   command=self.open_plot_config_window).grid(row=0, column=2, padx=5)
        ttk.Button(plot_config_frame, text="Generate Plots",
                   command=self.generate_plots).grid(row=0, column=3, padx=5)
        ttk.Button(plot_config_frame, text="Stop Live Plot",
                   command=self.stop_dynamic_plot).grid(row=0, column=4, padx=5)
        ttk.Button(plot_config_frame, text="Export All Plots",
                   command=self.export_all_plots).grid(row=0, column=5, padx=5)

        # Plot Display Section
        self.plot_frame = ttk.LabelFrame(main_frame, text="Plots", padding="10")
        self.plot_frame.grid(row=3, column=0, columnspan=2, sticky=(tk.W, tk.E, tk.N, tk.S), pady=5)

        # Grid weights for resizing
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(0, weight=1)
        main_frame.rowconfigure(3, weight=1)

        self.auto_refresh_active = False
        self.start_auto_refresh()

    def get_serial_ports(self):
        if not SERIAL_AVAILABLE:
            return []
        ports = serial.tools.list_ports.comports()
        return [port.device for port in ports]

    def refresh_ports(self):
        if not SERIAL_AVAILABLE:
            messagebox.showerror(
                "Missing Dependency",
                "pyserial is not installed. Run: pip install pyserial"
            )
            return
        self.port_combo['values'] = self.get_serial_ports()
        messagebox.showinfo("Info", "Ports refreshed!")

    def start_logging(self):
        if not SERIAL_AVAILABLE:
            messagebox.showerror(
                "Missing Dependency",
                f"pyserial is not installed. Run: pip install pyserial\n\nImport error: {SERIAL_IMPORT_ERROR}"
            )
            return
        port_name = self.port_combo.get()
        baud_rate = int(self.baud_combo.get())
        if not port_name:
            messagebox.showerror("Error", "Please select a serial port!")
            return
        # If the file doesn't exist, create it with header only (safety)
        if not os.path.exists(self.filename):
            with open(self.filename, "w") as f:
                f.write("")  # CSV header will be added by Arduino or soon by GUI
        try:
            self.serial_port = serial.Serial(port_name, baud_rate, timeout=1)
            self.is_logging = True
            self.read_thread = threading.Thread(target=self.read_serial_data, daemon=True)
            self.read_thread.start()
            self.start_btn.config(state=tk.DISABLED)
            self.stop_btn.config(state=tk.NORMAL)
            messagebox.showinfo("Success", f"Started logging on {port_name}")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to open port: {e}")

    def read_serial_data(self):
        # Open/create the file for writing and overwrite every logging session
        with open(self.filename, 'w') as f:
            while self.is_logging:
                if self.serial_port and self.serial_port.in_waiting > 0:
                    try:
                        line = self.serial_port.readline().decode('utf-8', errors='ignore').strip()
                        if line:
                            f.write(line + '\n')
                            f.flush()
                    except Exception as e:
                        print(f"Read error: {e}")

    def stop_logging(self):
        self.is_logging = False
        if self.serial_port:
            self.serial_port.close()
            self.serial_port = None
        self.start_btn.config(state=tk.NORMAL)
        self.stop_btn.config(state=tk.DISABLED)
        messagebox.showinfo("Info", "Logging stopped")

    def load_data(self):
        try:
            self.data_df = pd.read_csv(self.filename)
            self.data_table.delete(*self.data_table.get_children())
            self.data_table['columns'] = list(self.data_df.columns)
            self.data_table['show'] = 'headings'
            for col in self.data_df.columns:
                self.data_table.heading(col, text=col)
                self.data_table.column(col, width=100, anchor=tk.CENTER)
            for idx, row in self.data_df.iterrows():
                self.data_table.insert('', tk.END, values=list(row))
        except FileNotFoundError:
            messagebox.showwarning("Warning", "No data file found. Start logging first.")
        except pd.errors.EmptyDataError:
            # Created file but no data yet
            pass
        except Exception as e:
            messagebox.showerror("Error", f"Failed to load data: {e}")

    def start_auto_refresh(self):
        if not self.auto_refresh_active:
            self.auto_refresh_active = True
            self.auto_refresh()

    def auto_refresh(self):
        if self.is_logging:
            self.load_data()
        if self.auto_refresh_active:
            self.root.after(2000, self.auto_refresh)

    def update_plot_config(self):
        self.num_plots = self.num_plots_var.get()

    def open_plot_config_window(self):
        if self.data_df is None:
            messagebox.showwarning("Warning", "No data loaded. Please load or log data first.")
            return
        config_window = tk.Toplevel(self.root)
        config_window.title("Configure Plots")
        config_window.geometry("600x400")
        self.plot_configs = []
        columns = list(self.data_df.columns)
        for i in range(self.num_plots):
            frame = ttk.LabelFrame(config_window, text=f"Plot {i+1}", padding="10")
            frame.pack(fill=tk.X, padx=10, pady=5)
            ttk.Label(frame, text="X-axis:").grid(row=0, column=0, padx=5)
            x_combo = ttk.Combobox(frame, values=columns, state="readonly", width=15)
            x_combo.grid(row=0, column=1, padx=5)
            ttk.Label(frame, text="Y-axis:").grid(row=0, column=2, padx=5)
            y_combo = ttk.Combobox(frame, values=columns, state="readonly", width=15)
            y_combo.grid(row=0, column=3, padx=5)
            ttk.Label(frame, text="Title:").grid(row=1, column=0, padx=5)
            title_entry = ttk.Entry(frame, width=40)
            title_entry.grid(row=1, column=1, columnspan=3, padx=5, pady=5)
            fit_var = tk.BooleanVar(value=True)
            ttk.Checkbutton(frame, text="Add curve fit", variable=fit_var).grid(row=2, column=0, columnspan=2)
            self.plot_configs.append({
                'x_combo': x_combo,
                'y_combo': y_combo,
                'title_entry': title_entry,
                'fit_var': fit_var
            })
        ttk.Button(config_window, text="Done", command=config_window.destroy).pack(pady=10)

    def generate_plots(self):
        if self.data_df is None:
            messagebox.showwarning("Warning", "No data available to plot.")
            return
        if not self.plot_configs:
            messagebox.showwarning("Warning", "Please configure plots first.")
            return
        self.live_plotting = True
        self.dynamic_update_plots()

    def dynamic_update_plots(self):
        if self.data_df is None or not self.plot_configs or not self.live_plotting:
            return
        for widget in self.plot_frame.winfo_children():
            widget.destroy()
        num_plots = self.num_plots
        if num_plots == 1:
            rows, cols = 1, 1
        elif num_plots == 2:
            rows, cols = 1, 2
        elif num_plots <= 4:
            rows, cols = 2, 2
        else:
            rows, cols = 2, 3
        fig, axes = plt.subplots(rows, cols, figsize=(12, 6))
        if num_plots == 1:
            axes = [axes]
        else:
            axes = axes.flatten()
        for i, config in enumerate(self.plot_configs[:num_plots]):
            x_col = config['x_combo'].get()
            y_col = config['y_combo'].get()
            title = config['title_entry'].get() or f"Plot {i+1}"
            add_fit = config['fit_var'].get()
            if not x_col or not y_col or x_col not in self.data_df.columns or y_col not in self.data_df.columns:
                continue
            ax = axes[i]
            x_data = pd.to_numeric(self.data_df[x_col], errors='coerce')
            y_data = pd.to_numeric(self.data_df[y_col], errors='coerce')
            mask = ~(x_data.isna() | y_data.isna())
            x_clean = x_data[mask].values
            y_clean = y_data[mask].values
            ax.scatter(x_clean, y_clean, alpha=0.6, s=30, label='Data')
            if add_fit and len(x_clean) > 2:
                try:
                    coeffs_1 = np.polyfit(x_clean, y_clean, 1)
                    poly_1 = np.poly1d(coeffs_1)
                    ax.plot(x_clean, poly_1(x_clean), 'r--', linewidth=2,
                            label=f'Linear: y={coeffs_1[0]:.3f}x+{coeffs_1[1]:.3f}')
                    if len(x_clean) > 3:
                        coeffs_2 = np.polyfit(x_clean, y_clean, 2)
                        poly_2 = np.poly1d(coeffs_2)
                        x_smooth = np.linspace(x_clean.min(), x_clean.max(), 100)
                        ax.plot(x_smooth, poly_2(x_smooth), 'g-', linewidth=2,
                                label='Quadratic')
                except Exception as e:
                    print(f"Fit error: {e}")
            ax.set_xlabel(x_col, fontsize=10)
            ax.set_ylabel(y_col, fontsize=10)
            ax.set_title(title, fontsize=12, fontweight='bold')
            ax.legend(fontsize=8)
            ax.grid(True, alpha=0.3)
        for i in range(num_plots, len(axes)):
            axes[i].set_visible(False)
        plt.tight_layout()
        canvas = FigureCanvasTkAgg(fig, master=self.plot_frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        self.current_figure = fig
        if self.live_plotting:
            self.root.after(2000, self.dynamic_update_plots)

    def export_all_plots(self):
        if not hasattr(self, 'current_figure'):
            messagebox.showwarning("Warning", "No plots to export. Generate plots first.")
            return
        filename = filedialog.asksaveasfilename(
            defaultextension=".png",
            initialdir=str(BASE_DIR),
            filetypes=[("PNG files", "*.png"), ("All files", "*.*")]
        )
        if filename:
            self.current_figure.savefig(filename, dpi=300, bbox_inches='tight')
            messagebox.showinfo("Success", f"Plots saved as {filename}")

    def export_table_image(self):
        if self.data_df is None:
            messagebox.showwarning("Warning", "No data to export.")
            return
        filename = filedialog.asksaveasfilename(
            defaultextension=".png",
            initialdir=str(BASE_DIR),
            filetypes=[("PNG files", "*.png"), ("All files", "*.*")]
        )
        if filename:
            fig, ax = plt.subplots(figsize=(12, max(6, len(self.data_df) * 0.3)))
            ax.axis('tight')
            ax.axis('off')
            table = ax.table(cellText=self.data_df.values,
                            colLabels=self.data_df.columns,
                            cellLoc='center',
                            loc='center')
            table.auto_set_font_size(False)
            table.set_fontsize(9)
            table.scale(1, 1.5)
            plt.savefig(filename, dpi=300, bbox_inches='tight')
            plt.close(fig)
            messagebox.showinfo("Success", f"Table saved as {filename}")

    def clear_data(self):
        confirm = messagebox.askyesno("Confirm", "Clear all logged data? This cannot be undone.")
        if confirm:
            try:
                with open(self.filename, 'w') as f:
                    f.write('')
                self.data_table.delete(*self.data_table.get_children())
                self.data_df = None
                messagebox.showinfo("Info", "Data cleared")
            except Exception as e:
                messagebox.showerror("Error", f"Failed to clear data: {e}")

    def stop_dynamic_plot(self):
        self.live_plotting = False

if __name__ == "__main__":
    root = tk.Tk()
    app = PhysicsLabGUI(root)
    root.mainloop()
