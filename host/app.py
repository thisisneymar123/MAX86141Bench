"""MAX86141 six-channel raw acquisition desktop application."""

import argparse
from collections import defaultdict, deque
import os
from pathlib import Path
import queue
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .core import Settings
from .worker import DemoWorker, SerialWorker


COLORS = {0: "#626b75", 1: "#bd3e4a", 2: "#168575", 3: "#7957a4"}
LABELS = {0: "LED-off", 1: "660 nm", 2: "770 nm", 3: "850 nm"}
SAFETY = (
    "Experimental raw acquisition only. This software and board have not been qualified "
    "for medical or human-contact safety.\n\n"
    "The operator is responsible for a suitable insulated enclosure, electrical isolation, "
    "optical/thermal exposure limits and safe skin contact. Software cannot verify these. "
    "Do not view LEDs directly or use on broken skin. Do not use for diagnosis.\n\n"
    "Current is fixed; one recording is limited to 60 seconds without automatic restart. "
    "No SpO2, HbO/HbR or clinical result is calculated. Proceed with raw acquisition?"
)


class TracePlot(tk.Canvas):
    def __init__(self, parent, channel):
        super().__init__(parent, background="#ffffff", highlightthickness=1,
                         highlightbackground="#d7dce0", height=205)
        self.channel = channel
        self.data = defaultdict(lambda: deque(maxlen=1500))
        self.view_led = None
        self.bind("<Configure>", lambda _: self.draw())

    def reset(self): self.data.clear(); self.draw()
    def add(self, sample): self.data[sample.led].append((sample.elapsed_ms / 1000, sample.value))

    def draw(self):
        self.delete("all")
        width, height = max(self.winfo_width(), 300), max(self.winfo_height(), 90)
        left, right, top, bottom = 74, width - 20, 34, height - 32
        selected = {led: values for led, values in self.data.items() if
                    values and (self.view_led is None or led == self.view_led)}
        self.create_text(12, 15, anchor="w", text=f"PPG{self.channel}", fill="#222b33", font=("Segoe UI", 10, "bold"))
        self.create_text(right, 15, anchor="e", text="Raw ADC counts", fill="#626b75", font=("Segoe UI", 9))
        if selected:
            xmax = max(points[-1][0] for points in selected.values())
            xmin = max(0, xmax - 12)
            visible = {led: [(x, y) for x, y in points if x >= xmin] for led, points in selected.items()}
            values = [y for points in visible.values() for _, y in points]
            low, high = min(values), max(values)
            padding = max(3, (high - low) * .12); low -= padding; high += padding
        else:
            xmin, xmax, low, high, visible = 0, 12, 0, 100, {}
        xmax = max(xmin + 1, xmax)
        for tick in range(5):
            y = top + (bottom - top) * tick / 4
            self.create_line(left, y, right, y, fill="#edf0f2")
            self.create_text(left - 8, y, anchor="e", text=f"{high-(high-low)*tick/4:.0f}", fill="#626b75", font=("Segoe UI", 8))
        for tick in range(5):
            x = left + (right - left) * tick / 4
            self.create_text(x, bottom + 13, text=f"{xmin+(xmax-xmin)*tick/4:.1f}", fill="#626b75", font=("Segoe UI", 8))
        self.create_text((left + right) / 2, height - 5, text="FIFO-read elapsed (s)", fill="#626b75", font=("Segoe UI", 8))
        for led, points in visible.items():
            coordinates = []
            for x, y in points:
                coordinates.extend((left + (x-xmin)/(xmax-xmin)*(right-left),
                                    bottom - (y-low)/(high-low)*(bottom-top)))
            if len(coordinates) >= 4: self.create_line(*coordinates, fill=COLORS[led], width=1.6)


class Application:
    def __init__(self, root, args):
        self.root, self.args = root, args
        self.events = queue.Queue()
        self.worker = DemoWorker(self.events) if args.demo else SerialWorker(self.events)
        self.connected = False; self.busy = False; self.closing = False
        self.samples = defaultdict(lambda: deque(maxlen=1500))
        self.total_rows = 0
        self.mode = tk.StringVar(value="wear")
        self.seconds = tk.StringVar(value=str(args.seconds))
        self.view = tk.StringVar(value="All")
        self.output = tk.StringVar(value=str(Path.home() / "Documents" / "MAX86141 captures"))
        self.state = tk.StringVar(value="SIMULATED / disconnected" if args.demo else "DISCONNECTED")
        self.power = tk.StringVar(value="SIMULATED" if args.demo else "OFF UNVERIFIED")
        self.device = tk.StringVar(value="No serial port opened")
        self.count = tk.StringVar(value="0 rows")
        self.path = tk.StringVar(value="")
        self.ack = tk.BooleanVar(value=args.demo)
        root.title("MAX86141 Raw Acquisition" + (" - SIMULATED" if args.demo else ""))
        screen_w, screen_h = root.winfo_screenwidth(), root.winfo_screenheight()
        width, height = min(1100, screen_w - 80), min(825, screen_h - 100)
        root.geometry(f"{width}x{height}+{max(0,(screen_w-width)//2)}+{max(0,(screen_h-height)//2)}")
        root.minsize(min(850, width), min(700, height))
        root.configure(background="#f3f5f6")
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.build()
        self.worker.start_thread()
        root.after(50, self.poll)
        if args.auto_start:
            self.worker.submit("connect")
            root.after(350, lambda: self.start(safety_prompt=False))
        if args.screenshot:
            root.after(2200, self.screenshot)
        if args.quit_after:
            root.after(int(args.quit_after * 1000), self.close)

    def build(self):
        style = ttk.Style(); style.theme_use("clam")
        style.configure("TFrame", background="#f3f5f6")
        style.configure("TLabel", background="#f3f5f6", foreground="#24313a", font=("Segoe UI", 10))
        style.configure("TButton", padding=(11, 6), font=("Segoe UI", 9))
        outer = ttk.Frame(self.root, padding=14); outer.pack(fill="both", expand=True)
        header = ttk.Frame(outer); header.pack(fill="x")
        ttk.Label(header, text="MAX86141", font=("Segoe UI", 17, "bold")).pack(side="left")
        ttk.Label(header, text="RAW / EXPERIMENTAL" + (" / SIMULATED" if self.args.demo else ""),
                  foreground="#965711").pack(side="left", padx=16)
        self.connect_button = ttk.Button(header, text="Connect C8", command=self.connect)
        self.connect_button.pack(side="right")
        ttk.Label(outer, textvariable=self.device, foreground="#626b75").pack(anchor="w", pady=(5, 12))
        toolbar = ttk.Frame(outer); toolbar.pack(fill="x")
        ttk.Label(toolbar, text="Mode").pack(side="left")
        self.mode_box = ttk.Combobox(toolbar, textvariable=self.mode, values=("wear", "led1", "led2", "led3", "dark"),
                                     width=10, state="readonly")
        self.mode_box.pack(side="left", padx=(6, 18))
        ttk.Label(toolbar, text="Duration (s)").pack(side="left")
        self.duration = ttk.Spinbox(toolbar, from_=1, to=60, textvariable=self.seconds, width=5)
        self.duration.pack(side="left", padx=(6, 18))
        ttk.Label(toolbar, text="View").pack(side="left")
        view = ttk.Combobox(toolbar, textvariable=self.view, values=("All", "660 nm", "770 nm", "850 nm", "LED-off"),
                            width=10, state="readonly")
        view.pack(side="left", padx=6); view.bind("<<ComboboxSelected>>", lambda _: self.redraw())
        self.stop_button = ttk.Button(toolbar, text="Stop", command=self.worker.stop, state="disabled")
        self.stop_button.pack(side="right")
        self.start_button = ttk.Button(toolbar, text="Start", command=self.start, state="disabled")
        self.start_button.pack(side="right", padx=8)
        safety = ttk.Checkbutton(outer, text="I accept the experimental-use safety notice", variable=self.ack,
                                 command=self.buttons)
        safety.pack(anchor="w", pady=(10, 6))
        status = ttk.Frame(outer); status.pack(fill="x", pady=(0, 8))
        ttk.Label(status, textvariable=self.state, font=("Segoe UI", 10, "bold")).pack(side="left")
        ttk.Label(status, textvariable=self.count, foreground="#626b75").pack(side="left", padx=18)
        self.power_label = ttk.Label(status, textvariable=self.power, foreground="#a13232")
        self.power_label.pack(side="right")
        self.progress = ttk.Progressbar(outer, maximum=60)
        self.progress.pack(fill="x", pady=(0, 9))
        legend = ttk.Frame(outer); legend.pack(fill="x", pady=(0, 6))
        for led in (1, 2, 3): ttk.Label(legend, text="--- " + LABELS[led], foreground=COLORS[led]).pack(side="left", padx=(0, 20))
        footer = ttk.Frame(outer)
        footer.pack(side="bottom", fill="x")
        self.stats = ttk.Label(footer, text="PPG1: --       PPG2: --", foreground="#626b75")
        self.stats.pack(fill="x", pady=(0, 8))
        folder = ttk.Frame(footer); folder.pack(fill="x")
        ttk.Label(folder, text="Output").pack(side="left")
        ttk.Entry(folder, textvariable=self.output).pack(side="left", fill="x", expand=True, padx=8)
        ttk.Button(folder, text="Browse", command=self.browse).pack(side="left")
        ttk.Button(folder, text="Open Folder", command=self.open_folder).pack(side="left", padx=(6, 0))
        path_label = ttk.Label(footer, textvariable=self.path, foreground="#626b75", wraplength=1000)
        path_label.pack(anchor="w", pady=5)
        footer.bind("<Configure>", lambda event: path_label.configure(wraplength=max(300, event.width)))
        self.log = tk.Text(footer, height=4, background="#ffffff", foreground="#46525b", relief="solid",
                           borderwidth=1, font=("Consolas", 9), state="disabled")
        self.log.pack(fill="x")
        plot_area = ttk.Frame(outer)
        plot_area.pack(fill="both", expand=True, pady=(0, 8))
        plot_area.columnconfigure(0, weight=1)
        self.plots = [TracePlot(plot_area, channel) for channel in (1, 2)]
        for row, plot in enumerate(self.plots):
            plot_area.rowconfigure(row, weight=1, uniform="plots")
            plot.grid(row=row, column=0, sticky="nsew", pady=(0, 6) if row == 0 else 0)

    def buttons(self):
        self.start_button.configure(state="normal" if self.connected and not self.busy and self.ack.get() and not self.closing else "disabled")
        self.stop_button.configure(state="normal" if self.busy else "disabled")
        self.connect_button.configure(text="Disconnect" if self.connected else "Connect C8",
                                      state="disabled" if self.busy or self.closing else "normal")
        self.mode_box.configure(state="disabled" if self.busy else "readonly")
        self.duration.configure(state="disabled" if self.busy else "normal")

    def connect(self): self.worker.submit("disconnect" if self.connected else "connect")

    def start(self, safety_prompt=True):
        if not self.connected or self.busy or not self.ack.get(): return
        try: settings = Settings(self.mode.get(), int(self.seconds.get()))
        except ValueError as exc: messagebox.showerror("Capture settings", str(exc)); return
        if safety_prompt and not self.args.demo and not messagebox.askokcancel("Experimental-use safety", SAFETY): return
        for plot in self.plots: plot.reset()
        self.samples.clear(); self.total_rows = 0; self.count.set("0 rows"); self.path.set("")
        self.progress.configure(maximum=settings.seconds); self.progress["value"] = 0
        self.busy = True; self.state.set("STARTING"); self.buttons()
        self.worker.submit("capture", settings=settings, folder=Path(self.output.get()))

    def redraw(self):
        selected = {"All": None, "660 nm": 1, "770 nm": 2, "850 nm": 3, "LED-off": 0}[self.view.get()]
        summary = []
        for plot in self.plots:
            plot.view_led = selected; plot.draw()
            data = [v for (channel, led), values in self.samples.items() if channel == plot.channel and
                    (selected is None or selected == led) for v in values]
            summary.append(f"PPG{plot.channel}: mean {sum(data)/len(data):.2f}, range {min(data)}..{max(data)}" if data else f"PPG{plot.channel}: --")
        self.stats.configure(text="     |     ".join(summary))

    def poll(self):
        changed = False
        for _ in range(2000):
            try: kind, data = self.events.get_nowait()
            except queue.Empty: break
            if kind == "sample":
                self.plots[data.ppg-1].add(data); self.samples[(data.ppg, data.led)].append(data.value)
                self.total_rows += 1; self.count.set(f"{self.total_rows} rows")
                self.progress["value"] = data.elapsed_ms / 1000; changed = True
            elif kind == "connected": self.connected = True; self.device.set(data); self.state.set("SIMULATED READY" if self.args.demo else "CONNECTED / OFF")
            elif kind == "disconnected": self.connected = False; self.device.set("No serial port opened"); self.state.set("DISCONNECTED")
            elif kind == "off":
                self.power.set("SIMULATED" if self.args.demo else "OFF VERIFIED" if data else "OFF UNVERIFIED")
                self.power_label.configure(foreground="#626b75" if self.args.demo else "#18734b" if data else "#a13232")
            elif kind == "state": self.state.set(data)
            elif kind == "result":
                self.busy = False; self.path.set(data["prefix"])
                if data.get("error"): self.add_log("INCOMPLETE: " + data["error"])
            elif kind == "error": self.busy = False; self.state.set("ERROR"); self.add_log(data)
            elif kind == "log": self.add_log(data)
            elif kind == "closed":
                if not data and not self.args.demo:
                    messagebox.showwarning("OFF unverified", "Power-off could not be confirmed. Remove MAX power before handling the board.")
                self.root.destroy(); return
        if changed: self.redraw()
        self.buttons(); self.root.after(75, self.poll)

    def add_log(self, text):
        self.log.configure(state="normal"); self.log.insert("end", text + "\n")
        if int(self.log.index("end-1c").split(".")[0]) > 160: self.log.delete("1.0", "80.0")
        self.log.see("end"); self.log.configure(state="disabled")

    def browse(self):
        folder = filedialog.askdirectory(initialdir=self.output.get())
        if folder: self.output.set(folder)

    def open_folder(self):
        path = Path(self.output.get()); path.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32": os.startfile(path)
        else: subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])

    def close(self):
        if self.closing: return
        self.closing = True; self.state.set("STOPPING / WAITING FOR OFF")
        self.buttons(); self.worker.close()

    def screenshot(self):
        previous_topmost = self.root.attributes("-topmost")
        self.root.attributes("-topmost", True)
        self.root.lift()
        self.root.update_idletasks()
        self.root.after(500, lambda: self._capture_window(previous_topmost))

    def _capture_window(self, previous_topmost):
        try:
            from PIL import ImageGrab
            self.root.update_idletasks()
            x, y = self.root.winfo_rootx(), self.root.winfo_rooty()
            ImageGrab.grab(bbox=(x, y, x+self.root.winfo_width(), y+self.root.winfo_height())).save(self.args.screenshot)
        except Exception as exc: self.add_log("Screenshot: " + str(exc))
        finally: self.root.attributes("-topmost", previous_topmost)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--auto-start", action="store_true")
    parser.add_argument("--seconds", type=int, default=10, choices=range(1, 61))
    parser.add_argument("--screenshot", type=Path)
    parser.add_argument("--quit-after", type=float)
    args = parser.parse_args()
    if (args.auto_start or args.quit_after or args.screenshot) and not args.demo:
        parser.error("Automatic QA options require --demo and never open hardware")
    if sys.platform == "win32":
        import ctypes
        try: ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except (AttributeError, OSError): ctypes.windll.user32.SetProcessDPIAware()
    root = tk.Tk(); Application(root, args); root.mainloop()


if __name__ == "__main__": main()
