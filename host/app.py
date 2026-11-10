"""MAX86141 six-channel raw acquisition desktop application."""

import argparse
from collections import defaultdict, deque
import math
import os
from pathlib import Path
import queue
import subprocess
import sys
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .core import FullAcquisitionParameters, Settings
from .full_parameter_dialog import (FullParameterDialog, Tooltip, parameter_summary,
                                    needs_exposure_confirmation, parameter_error)
from .hdr import HdrParameters, HdrSettings, is_display_sample
from .hdr_parameter_dialog import HdrParameterDialog, parameter_summary as hdr_parameter_summary
from .worker import DemoWorker, SerialWorker
from .i18n import MODE_LABELS, VIEW_LABELS, mode_label, mode_value, power_label, state_label, view_value


COLORS = {0: "#626b75", 1: "#bd3e4a", 2: "#168575", 3: "#7957a4"}
LABELS = {0: "LED 关闭", 1: "660 nm", 2: "770 nm", 3: "850 nm"}
PLOT_WINDOW_SECONDS = 12
TEMPERATURE_STALE_SECONDS = 3
SAFETY = (
    "本软件仅用于实验性原始信号采集。本软件和板卡尚未通过医疗用途或人体接触安全资格验证。\n\n"
    "操作人员须独立确认绝缘外壳、电气隔离、光学与温升暴露限值，以及皮肤接触安全。"
    "软件无法验证这些条件。请勿直视 LED，请勿在破损皮肤上使用，请勿用于诊断。\n\n"
    "电流参数受限于芯片档位与组合校验，不代表已验证安全；数据窗口最长60秒。"
    "启动同步等待另计，最多约32.1秒，供电总时长会更长；不会自动续采。"
    "软件不计算血氧、HbO/HbR 或其他临床结果。"
    "是否继续原始信号采集？"
)


def history_capacity(output_rate_hz):
    return math.ceil(output_rate_hz * PLOT_WINDOW_SECONDS) + 2


def display_points(points, xmin, xmax, pixels):
    # Display only: preserve original points/extrema; never reduce worker or file data.
    pixels = max(1, int(pixels))
    if len(points) <= 2 * pixels + 2: return points
    buckets = {}
    scale = pixels / max(xmax - xmin, 1e-12)
    for index, (x, y) in enumerate(points):
        bucket = min(pixels - 1, max(0, int((x - xmin) * scale)))
        low, high = buckets.get(bucket, (index, index))
        if y < points[low][1]: low = index
        if y > points[high][1]: high = index
        buckets[bucket] = low, high
    selected = {0, len(points) - 1}
    for low, high in buckets.values(): selected.update((low, high))
    return [points[index] for index in sorted(selected)]


class TracePlot(tk.Canvas):
    def __init__(self, parent, channel):
        super().__init__(parent, background="#ffffff", highlightthickness=1,
                         highlightbackground="#d7dce0", height=205)
        self.channel = channel
        self.capture_mode = "wear"
        self.configure_history(25)
        self.view_led = None
        self.bind("<Configure>", lambda _: self.draw())

    def configure_history(self, output_rate_hz):
        capacity = history_capacity(output_rate_hz)
        self.data = defaultdict(lambda: deque(maxlen=capacity))

    def reset(self): self.data.clear(); self.draw()
    def add(self, sample): self.data[sample.led].append((sample.elapsed_ms / 1000, sample.value))

    def draw(self):
        self.delete("all")
        width, height = max(self.winfo_width(), 300), max(self.winfo_height(), 90)
        left, right, top, bottom = 74, width - 20, 34, height - 44
        selected = {led: values for led, values in self.data.items() if
                    values and (self.view_led is None or led == self.view_led)}
        title = (f"PD{self.channel} / {'低电流' if self.channel == 1 else '高电流'}"
                 if getattr(self, "capture_mode", "wear") == "hdr" else f"PPG{self.channel}")
        self.create_text(12, 15, anchor="w", text=title, fill="#222b33", font=("Segoe UI", 10, "bold"))
        self.create_text(right, 15, anchor="e", text="原始 ADC 码值", fill="#626b75", font=("Segoe UI", 9))
        if selected:
            xmax = max(points[-1][0] for points in selected.values())
            xmin = max(0, xmax - PLOT_WINDOW_SECONDS)
            visible = {led: [(x, y) for x, y in points if x >= xmin] for led, points in selected.items()}
            values = [y for points in visible.values() for _, y in points]
            low, high = min(values), max(values)
            padding = max(3, (high - low) * .12); low -= padding; high += padding
        else:
            xmin, xmax, low, high, visible = 0, PLOT_WINDOW_SECONDS, 0, 100, {}
        xmax = max(xmin + 1, xmax)
        y_intervals = 2 if height < 150 else 4
        for tick in range(y_intervals + 1):
            y = top + (bottom - top) * tick / y_intervals
            self.create_line(left, y, right, y, fill="#edf0f2")
            self.create_text(left - 8, y, anchor="e", text=f"{high-(high-low)*tick/y_intervals:.0f}", fill="#626b75", font=("Segoe UI", 8))
        for tick in range(5):
            x = left + (right - left) * tick / 4
            self.create_text(x, bottom + 13, text=f"{xmin+(xmax-xmin)*tick/4:.1f}", fill="#626b75", font=("Segoe UI", 8))
        self.create_text((left + right) / 2, height - 3, anchor="s", text="FIFO 读取时间（秒）", fill="#626b75", font=("Segoe UI", 8))
        for led, points in visible.items():
            coordinates = []
            for x, y in display_points(points, xmin, xmax, right - left):
                coordinates.extend((left + (x-xmin)/(xmax-xmin)*(right-left),
                                    bottom - (y-low)/(high-low)*(bottom-top)))
            if len(coordinates) >= 4: self.create_line(*coordinates, fill=COLORS[led], width=1.6)


class Application:
    def __init__(self, root, args):
        self.root, self.args = root, args
        self.events = queue.Queue()
        self.worker = DemoWorker(self.events) if args.demo else SerialWorker(self.events)
        self.connected = False; self.busy = False; self.closing = False
        self.samples = defaultdict(lambda: deque(maxlen=history_capacity(25)))
        self.total_rows = 0
        self.parameters = FullAcquisitionParameters()
        self.hdr_parameters = HdrParameters()
        self.mode = tk.StringVar(value=mode_label(getattr(args, "mode", None) or "wear"))
        self.seconds = tk.StringVar(value=str(args.seconds))
        self.view = tk.StringVar(value=VIEW_LABELS[0])
        self.output = tk.StringVar(value=str(Path.home() / "Documents" / "MAX86141 captures"))
        self.state = tk.StringVar(value=state_label("SIMULATED / disconnected" if args.demo else "DISCONNECTED"))
        self.power = tk.StringVar(value=power_label(False, simulated=args.demo))
        self.device = tk.StringVar(value="未打开串口")
        self.count = tk.StringVar(value="0 行")
        self.temperature = tk.StringVar(value="--")
        self.temperature_deadline = None
        self.path = tk.StringVar(value="")
        self.ack = tk.BooleanVar(value=args.demo)
        root.title("MAX86141 原始信号采集" + (" - 模拟数据" if args.demo else ""))
        screen_w, screen_h = root.winfo_screenwidth(), root.winfo_screenheight()
        width, height = min(1100, screen_w - 80), min(825, screen_h - 100)
        root.geometry(f"{width}x{height}+{max(0,(screen_w-width)//2)}+{max(0,(screen_h-height)//2)}")
        root.minsize(min(850, width), min(700, height))
        root.configure(background="#f3f5f6")
        root.protocol("WM_DELETE_WINDOW", self.close)
        if sys.platform == "darwin":
            root.createcommand("tk::mac::Quit", self.close)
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
        outer = ttk.Frame(self.root, padding=12); outer.pack(fill="both", expand=True)
        header = ttk.Frame(outer); header.pack(fill="x")
        ttk.Label(header, text="MAX86141", font=("Segoe UI", 17, "bold")).pack(side="left")
        ttk.Label(header, text="原始数据 / 实验用途" + (" / 模拟数据" if self.args.demo else ""),
                  foreground="#965711").pack(side="left", padx=16)
        self.connect_button = ttk.Button(header, text="连接 C8", width=9, command=self.connect)
        self.connect_button.pack(side="right")
        ttk.Label(outer, textvariable=self.device, foreground="#626b75").pack(anchor="w", pady=(4, 4))
        toolbar = ttk.Frame(outer); toolbar.pack(fill="x")
        ttk.Label(toolbar, text="采集模式").pack(side="left")
        self.mode_box = ttk.Combobox(toolbar, textvariable=self.mode, values=MODE_LABELS,
                                     width=17, state="readonly")
        self.mode_box.pack(side="left", padx=(6, 12))
        self.mode_box.bind("<<ComboboxSelected>>", lambda _: self.update_parameter_summary())
        ttk.Label(toolbar, text="时长（秒）").pack(side="left")
        self.duration = ttk.Spinbox(toolbar, from_=1, to=60, textvariable=self.seconds, width=4)
        self.duration.pack(side="left", padx=(6, 12))
        self.parameter_button = ttk.Button(toolbar, text="\u2699", width=3, command=self.edit_parameters)
        self.parameter_button.pack(side="left", padx=(0, 10))
        Tooltip(self.parameter_button, "采集参数")
        ttk.Label(toolbar, text="显示波长").pack(side="left")
        view = ttk.Combobox(toolbar, textvariable=self.view, values=VIEW_LABELS,
                            width=9, state="readonly")
        view.pack(side="left", padx=6); view.bind("<<ComboboxSelected>>", lambda _: self.redraw())
        self.stop_button = ttk.Button(toolbar, text="停止", width=6, command=self.worker.stop, state="disabled")
        self.stop_button.pack(side="right")
        self.start_button = ttk.Button(toolbar, text="开始", width=6, command=self.start, state="disabled")
        self.start_button.pack(side="right", padx=8)
        self.parameter_text = ttk.Label(outer, text="", foreground="#626b75", wraplength=1000)
        self.parameter_text.pack(anchor="w", pady=(7, 0))
        self.parameter_text.bind("<Configure>", lambda event: self.parameter_text.configure(
            wraplength=max(300, outer.winfo_width()-8)))
        self.update_parameter_summary()
        safety = ttk.Checkbutton(outer, text="我已阅读并接受实验用途安全须知", variable=self.ack,
                                 command=self.buttons)
        safety.pack(anchor="w", pady=(6, 4))
        status = ttk.Frame(outer); status.pack(fill="x", pady=(0, 4))
        ttk.Label(status, textvariable=self.state, font=("Segoe UI", 10, "bold")).pack(side="left")
        ttk.Label(status, textvariable=self.count, foreground="#626b75").pack(side="left", padx=18)
        ttk.Label(status, text="芯片温度").pack(side="left")
        ttk.Label(status, textvariable=self.temperature, width=20).pack(side="left", padx=(6, 0))
        self.power_label = ttk.Label(status, textvariable=self.power, foreground="#a13232")
        self.power_label.pack(side="right")
        self.progress = ttk.Progressbar(outer, maximum=60)
        self.progress.pack(fill="x", pady=(0, 6))
        legend = ttk.Frame(outer); legend.pack(fill="x", pady=(0, 4))
        for led in (1, 2, 3): ttk.Label(legend, text="--- " + LABELS[led], foreground=COLORS[led]).pack(side="left", padx=(0, 20))
        footer = ttk.Frame(outer)
        footer.pack(side="bottom", fill="x")
        self.stats = ttk.Label(footer, text="PPG1: --       PPG2: --", foreground="#626b75")
        self.stats.pack(fill="x", pady=(0, 8))
        folder = ttk.Frame(footer); folder.pack(fill="x")
        ttk.Label(folder, text="输出目录").pack(side="left")
        ttk.Entry(folder, textvariable=self.output).pack(side="left", fill="x", expand=True, padx=8)
        ttk.Button(folder, text="选择目录", command=self.browse).pack(side="left")
        ttk.Button(folder, text="打开目录", command=self.open_folder).pack(side="left", padx=(6, 0))
        path_label = ttk.Label(footer, textvariable=self.path, foreground="#626b75", wraplength=1000)
        path_label.pack(anchor="w", pady=5)
        footer.bind("<Configure>", lambda event: path_label.configure(wraplength=max(300, event.width)))
        self.log_button = ttk.Button(footer, text="原始日志", command=self.show_device_log)
        self.log_button.pack(anchor="w", pady=(0, 3))
        self.log = tk.Text(footer, height=3, background="#ffffff", foreground="#46525b", relief="solid",
                           borderwidth=1, font=("Consolas", 9), state="disabled")
        self.log_window = self.log_view = None
        plot_area = ttk.Frame(outer)
        plot_area.pack(fill="both", expand=True, pady=(0, 8))
        plot_area.columnconfigure(0, weight=1)
        self.plots = [TracePlot(plot_area, channel) for channel in (1, 2)]
        for row, plot in enumerate(self.plots):
            plot_area.rowconfigure(row, weight=1, uniform="plots")
            plot.grid(row=row, column=0, sticky="nsew", pady=(0, 6) if row == 0 else 0)
            Tooltip(plot, "显示最近12秒；高采样率按屏幕像素保留极值绘图，原始数据文件不变。")

    def buttons(self):
        self.start_button.configure(state="normal" if self.connected and not self.busy and self.ack.get() and not self.closing else "disabled")
        self.stop_button.configure(state="normal" if self.busy else "disabled")
        self.connect_button.configure(text="断开连接" if self.connected else "连接 C8",
                                      state="disabled" if self.busy or self.closing else "normal")
        self.mode_box.configure(state="disabled" if self.busy or self.closing else "readonly")
        self.duration.configure(state="disabled" if self.busy or self.closing else "normal")
        self.parameter_button.configure(state="disabled" if self.busy or self.closing else "normal")

    def update_parameter_summary(self):
        try:
            settings = self.build_settings(1)
            text = (hdr_parameter_summary(settings.parameters) if isinstance(settings, HdrSettings) else
                    parameter_summary(settings.applied_parameters))
        except ValueError as exc:
            text = '参数组合无效：' + parameter_error(exc)
        self.parameter_text.configure(text=text)

    def edit_parameters(self):
        if self.busy or self.closing: return
        hdr = mode_value(self.mode.get()) == "hdr"
        dialog = (HdrParameterDialog(self.root, self.hdr_parameters) if hdr else
                  FullParameterDialog(self.root, self.parameters, mode_value(self.mode.get())))
        self.root.wait_window(dialog)
        if dialog.result is not None:
            if hdr: self.hdr_parameters = dialog.result
            else: self.parameters = dialog.result
            self.update_parameter_summary()

    def build_settings(self, seconds):
        mode = mode_value(self.mode.get())
        return (HdrSettings(seconds, self.hdr_parameters) if mode == "hdr" else
                Settings(mode, seconds, parameters=self.parameters))

    def connect(self): self.worker.submit("disconnect" if self.connected else "connect")

    def start(self, safety_prompt=True):
        if not self.connected or self.busy or not self.ack.get(): return
        try: settings = self.build_settings(int(self.seconds.get()))
        except ValueError as exc:
            messagebox.showerror("采集设置错误", parameter_error(exc))
            return
        if safety_prompt and not self.args.demo and not messagebox.askokcancel("实验用途安全须知", SAFETY): return
        if not self.args.demo and isinstance(settings, HdrSettings):
            if not messagebox.askokcancel("远近双电流：仅离体工程测试", "该模式包含低、高电流各三次曝光，两路PD均采集。\n\n"
                    "请确认传感器已离开人体，并独立核对LED额定值、供电、光学与温升限制。"
                    "实际电流、光功率和温升未验证，不会自动调整电流。\n\n确认当前为离体工程配置并继续？"): return
        elif not self.args.demo and needs_exposure_confirmation(settings.applied_parameters, settings.mode):
            if not messagebox.askokcancel("高暴露工程配置", "当前名义峰值电流或脉冲暴露高于原默认配置。\n\n"
                    "请确认传感器已离开人体，仅在离体工程测试中使用，并独立核对LED额定值、供电、光学与温升限制。"
                    "软件未验证实际电流、光功率或温度。\n\n确认当前为离体工程配置并继续？"): return
        capacity = history_capacity(settings.output_rate_hz)
        self.samples = defaultdict(lambda: deque(maxlen=capacity))
        for plot in self.plots:
            plot.capture_mode = settings.mode
            plot.configure_history(settings.output_rate_hz)
            plot.reset()
        self.samples.clear(); self.total_rows = 0; self.count.set("0 行"); self.path.set("")
        self.reset_temperature()
        self.progress.configure(maximum=settings.seconds); self.progress["value"] = 0
        self.busy = True; self.state.set(state_label("STARTING")); self.buttons()
        self.worker.submit("capture", settings=settings, folder=Path(self.output.get()))

    def redraw(self):
        selected = view_value(self.view.get())
        summary = []
        for plot in self.plots:
            plot.view_led = selected; plot.draw()
            data = [v for (channel, led), values in self.samples.items() if channel == plot.channel and
                    (selected is None or selected == led) for v in values]
            title = (f"PD{plot.channel} {'低' if plot.channel == 1 else '高'}电流"
                     if getattr(plot, "capture_mode", "wear") == "hdr" else f"PPG{plot.channel}")
            summary.append(f"{title}：均值 {sum(data)/len(data):.2f}，范围 {min(data)}..{max(data)}" if data else f"{title}：--")
        self.stats.configure(text="     |     ".join(summary))

    def reset_temperature(self):
        self.temperature.set("--")
        self.temperature_deadline = None

    def poll(self):
        changed = False
        for _ in range(2000):
            try: kind, data = self.events.get_nowait()
            except queue.Empty: break
            if kind == "sample":
                if is_display_sample(data):
                    self.plots[data.ppg-1].add(data); self.samples[(data.ppg, data.led)].append(data.value)
                self.total_rows += 1; self.count.set(f"{self.total_rows} 行")
                self.progress["value"] = data.elapsed_ms / 1000; changed = True
            elif kind == "connected":
                self.connected = True
                self.device.set("模拟数据 / 未连接设备" if self.args.demo else data)
                self.state.set(state_label("SIMULATED READY" if self.args.demo else "CONNECTED / OFF"))
            elif kind == "disconnected":
                self.connected = False; self.device.set("未打开串口")
                self.state.set(state_label("DISCONNECTED"))
                self.reset_temperature()
            elif kind == "off":
                self.power.set(power_label(data, simulated=self.args.demo))
                self.power_label.configure(foreground="#626b75" if self.args.demo else "#18734b" if data else "#a13232")
            elif kind == "temperature_monitoring":
                self.temperature_deadline = time.monotonic() + TEMPERATURE_STALE_SECONDS
            elif kind == "temperature":
                suffix = "（模拟）" if self.args.demo else ""
                self.temperature.set("不可用" if data is None else f"{data / 16:.2f} \u00b0C{suffix}")
                self.temperature_deadline = None if data is None else time.monotonic() + TEMPERATURE_STALE_SECONDS
            elif kind == "state":
                self.state.set(state_label(data))
                if data not in ("ACQUIRING", "SIMULATED ACQUIRING"): self.reset_temperature()
            elif kind == "result":
                self.busy = False; self.path.set(data["prefix"])
                self.reset_temperature()
                if data.get("error"): self.add_log("采集未完成：" + data["error"])
            elif kind == "error":
                self.busy = False; self.state.set(state_label("ERROR")); self.add_log(data)
                self.reset_temperature()
            elif kind == "log": self.add_log(data)
            elif kind == "closed":
                if not data and not self.args.demo:
                    messagebox.showwarning("供电关闭未确认", "无法确认 MAX 供电已关闭。请先断开 MAX 供电，再接触或操作板卡。")
                self.root.destroy(); return
        if self.temperature_deadline is not None and time.monotonic() >= self.temperature_deadline:
            self.temperature.set("不可用")
            self.temperature_deadline = None
        if changed: self.redraw()
        self.buttons(); self.root.after(75, self.poll)

    def add_log(self, text):
        for widget in (self.log, self.log_view):
            if widget is None: continue
            widget.configure(state="normal"); widget.insert("end", text + "\n")
            if int(widget.index("end-1c").split(".")[0]) > 160: widget.delete("1.0", "80.0")
            widget.see("end"); widget.configure(state="disabled")

    def show_device_log(self):
        if self.log_window is not None:
            self.log_window.lift(); return
        window = tk.Toplevel(self.root); self.log_window = window
        window.title("设备原始日志"); window.geometry("850x320")
        window.rowconfigure(0, weight=1); window.columnconfigure(0, weight=1)
        self.log_view = tk.Text(window, wrap="none", font=("Consolas", 9), state="normal")
        self.log_view.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(window, command=self.log_view.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        horizontal = ttk.Scrollbar(window, orient="horizontal", command=self.log_view.xview)
        horizontal.grid(row=1, column=0, sticky="ew")
        self.log_view.configure(yscrollcommand=scroll.set, xscrollcommand=horizontal.set)
        self.log_view.insert("end", self.log.get("1.0", "end-1c")); self.log_view.configure(state="disabled")
        def close_log():
            self.log_window = self.log_view = None
            window.destroy()
        window.protocol("WM_DELETE_WINDOW", close_log)

    def browse(self):
        folder = filedialog.askdirectory(title="选择采集数据输出目录", initialdir=self.output.get())
        if folder: self.output.set(folder)

    def open_folder(self):
        path = Path(self.output.get()); path.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32": os.startfile(path)
        else: subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])

    def close(self):
        if self.closing: return
        self.closing = True; self.state.set(state_label("STOPPING / WAITING FOR OFF"))
        self.reset_temperature()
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
        except Exception as exc: self.add_log("窗口截图失败：" + str(exc))
        finally: self.root.attributes("-topmost", previous_topmost)


def main():
    parser = argparse.ArgumentParser(description="MAX86141 实验性原始信号采集上位机")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--mode", choices=("wear", "dark", "led1", "led2", "led3", "hdr"))
    parser.add_argument("--auto-start", action="store_true")
    parser.add_argument("--seconds", type=int, default=10, choices=range(1, 61))
    parser.add_argument("--screenshot", type=Path)
    parser.add_argument("--quit-after", type=float)
    args = parser.parse_args()
    if (args.auto_start or args.quit_after or args.screenshot or args.mode is not None) and not args.demo:
        parser.error("自动化界面测试参数必须与 --demo 一起使用，不会打开真实设备")
    if sys.platform == "win32":
        import ctypes
        try: ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except (AttributeError, OSError): ctypes.windll.user32.SetProcessDPIAware()
    root = tk.Tk(); Application(root, args); root.mainloop()


if __name__ == "__main__": main()
