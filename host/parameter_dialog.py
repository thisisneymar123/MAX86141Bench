"""Bounded Chinese parameter controls; changes remain local until Start."""

import re
import tkinter as tk
from tkinter import messagebox, ttk


ADC_LABELS = ("4.096 µA", "8.192 µA", "16.384 µA", "32.768 µA")
TINT_LABELS = ("14.8 µs", "29.4 µs", "58.7 µs", "117.3 µs")


def encode_parameter_inputs(params):
    return {"led_range_ma": str(params.led_range_ma),
            **{f"pa{i+1}": str(value) for i, value in enumerate(params.pa)},
            "adc1": ADC_LABELS[params.adc1], "adc2": ADC_LABELS[params.adc2],
            "tint": TINT_LABELS[params.tint], "add_offset": params.add_offset}


def decode_parameter_inputs(values):
    def number(key, allowed):
        text = values.get(key, "")
        if not isinstance(text, str): raise ValueError("参数必须是整数")
        text = text.strip()
        if len(text) > 3 or re.fullmatch(r"[0-9]+", text) is None or int(text) not in allowed:
            raise ValueError("LED档位须为31或62，PA须为0至8的整数")
        return int(text)

    if (values.get("adc1") not in ADC_LABELS or values.get("adc2") not in ADC_LABELS or
            values.get("tint") not in TINT_LABELS or type(values.get("add_offset")) is not bool):
        raise ValueError("请选择有效的ADC量程、积分时间和偏置")
    return {"led_range_ma": number("led_range_ma", (31, 62)),
            "pa": tuple(number(f"pa{i}", range(9)) for i in range(1, 4)),
            "adc1": ADC_LABELS.index(values["adc1"]), "adc2": ADC_LABELS.index(values["adc2"]),
            "tint": TINT_LABELS.index(values["tint"]), "add_offset": values["add_offset"]}


def parameter_summary(params):
    currents = "/".join(f"{params.led_range_ma * pa / 255:.2f}" for pa in params.pa)
    return (f"{params.led_range_ma} mA档，名义峰值 {currents} mA；"
            f"PD {ADC_LABELS[params.adc1].split()[0]}/{ADC_LABELS[params.adc2]}；"
            f"积分 {TINT_LABELS[params.tint]}，偏置 {8192 if params.add_offset else 0}")


class Tooltip:
    def __init__(self, widget, text):
        self.widget, self.text, self.window, self.timer = widget, text, None, None
        widget.bind("<Enter>", self.schedule, add=True)
        widget.bind("<Leave>", self.hide, add=True)
        widget.bind("<ButtonPress>", self.hide, add=True)

    def schedule(self, _=None):
        self.hide()
        self.timer = self.widget.after(450, self.show)

    def show(self):
        self.timer = None
        if not self.widget.winfo_exists(): return
        self.window = tk.Toplevel(self.widget)
        self.window.overrideredirect(True)
        self.window.geometry(f"+{self.widget.winfo_rootx()}+{self.widget.winfo_rooty()+self.widget.winfo_height()+5}")
        ttk.Label(self.window, text=self.text, padding=5).pack()

    def hide(self, _=None):
        if self.timer is not None:
            self.widget.after_cancel(self.timer); self.timer = None
        if self.window is not None:
            self.window.destroy(); self.window = None


class ParameterDialog(tk.Toplevel):
    def __init__(self, parent, params, mode):
        super().__init__(parent)
        self.original, self.mode, self.result = params, mode, None
        self.title("采集参数")
        self.transient(parent)
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.vars = {key: (tk.BooleanVar(self, value=value) if isinstance(value, bool) else
                           tk.StringVar(self, value=value))
                     for key, value in encode_parameter_inputs(params).items()}
        frame = ttk.Frame(self, padding=18); frame.grid(sticky="nsew")
        frame.columnconfigure(1, weight=1)
        ttk.Label(frame, text="LED电流档位").grid(row=0, column=0, sticky="w", pady=7)
        self.range_box = ttk.Combobox(frame, textvariable=self.vars["led_range_ma"], values=("31", "62"),
                                      width=13, state="disabled" if mode == "dark" else "readonly")
        self.range_box.grid(row=0, column=1, sticky="w")
        ttk.Label(frame, text="mA档").grid(row=0, column=2, sticky="w", padx=(12, 0))
        self.current_labels = []
        for i, nm in enumerate((660, 770, 850)):
            ttk.Label(frame, text=f"LED{i+1} / {nm} nm PA").grid(row=i+1, column=0, sticky="w", padx=(0, 20), pady=7)
            active = mode == "wear" or mode == f"led{i+1}"
            ttk.Spinbox(frame, from_=0, to=8, textvariable=self.vars[f"pa{i+1}"], width=13,
                        state="normal" if active else "disabled").grid(row=i+1, column=1, sticky="w")
            label = ttk.Label(frame, text="", foreground="#626b75")
            label.grid(row=i+1, column=2, sticky="w", padx=(12, 0)); self.current_labels.append(label)
        ttk.Separator(frame).grid(row=4, column=0, columnspan=3, sticky="ew", pady=12)
        for row, key, label in ((5, "adc1", "PD1 / 近端量程"), (6, "adc2", "PD2 / 远端量程"),
                                (7, "tint", "ADC积分时间")):
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", pady=7)
            ttk.Combobox(frame, textvariable=self.vars[key], values=TINT_LABELS if key == "tint" else ADC_LABELS,
                         state="readonly", width=13).grid(row=row, column=1, sticky="w")
        self.offset = ttk.Checkbutton(frame, text="数字偏置 +8192码", variable=self.vars["add_offset"])
        self.offset.grid(row=8, column=0, columnspan=3, sticky="w", pady=(8, 12))
        if mode == "dark":
            self.vars["add_offset"].set(True); self.offset.configure(state="disabled")
        ttk.Label(frame, text="25帧/秒   平均1   ALC开", foreground="#626b75").grid(row=9, column=0, columnspan=3, sticky="w")
        ttk.Label(frame, text="名义峰值上限约1.95 mA，实际电流未测", foreground="#965711").grid(row=10, column=0, columnspan=3, sticky="w", pady=(6, 10))
        buttons = ttk.Frame(frame); buttons.grid(row=11, column=0, columnspan=3, sticky="ew", pady=(8, 0))
        ttk.Button(buttons, text="恢复默认", command=self.reset).pack(side="left")
        ttk.Button(buttons, text="确定", command=self.confirm).pack(side="right")
        ttk.Button(buttons, text="取消", command=self.destroy).pack(side="right", padx=8)
        for value in self.vars.values(): value.trace_add("write", lambda *_: self.preview())
        self.bind("<Escape>", lambda _: self.destroy())
        self.bind("<Return>", lambda _: self.confirm())
        self.preview()
        self.update_idletasks()
        x = max(0, parent.winfo_rootx() + (parent.winfo_width()-self.winfo_reqwidth())//2)
        y = max(0, parent.winfo_rooty() + (parent.winfo_height()-self.winfo_reqheight())//2)
        self.geometry(f"+{x}+{y}")
        self.grab_set()

    def values(self): return {key: value.get() for key, value in self.vars.items()}

    def preview(self):
        try:
            values = decode_parameter_inputs(self.values())
            for i, label in enumerate(self.current_labels):
                active = self.mode == "wear" or self.mode == f"led{i+1}"
                current = values["led_range_ma"] * values["pa"][i] / 255 if active else 0
                label.configure(text=f"约 {current:.2f} mA 名义峰值" if active else "LED关闭")
        except ValueError:
            for label in self.current_labels: label.configure(text="参数无效")

    def reset(self):
        for key, value in encode_parameter_inputs(type(self.original)()).items(): self.vars[key].set(value)
        if self.mode == "dark": self.vars["add_offset"].set(True)

    def confirm(self):
        try:
            values = decode_parameter_inputs(self.values())
            if self.mode == "dark": values["add_offset"] = self.original.add_offset
            self.result = type(self.original)(**values)
        except ValueError as exc:
            messagebox.showerror("参数无效", str(exc), parent=self); return
        self.destroy()
