"""Compact independent controls for the opt-in dual-current mode."""

import re
import tkinter as tk
from tkinter import messagebox, ttk

from .hdr import HdrParameters
from .parameter_dialog import ADC_LABELS


def encode_inputs(params):
    return {"low_range_ma": str(params.low_range_ma), "high_range_ma": str(params.high_range_ma),
            **{f"{phase}_pa{i+1}": str(value) for phase in ("low", "high")
               for i, value in enumerate(getattr(params, phase + "_pa"))},
            "adc1": ADC_LABELS[params.adc1], "adc2": ADC_LABELS[params.adc2]}


def parameter_error(exc):
    return {"LED range must be 31/62/93/124 mA": "电流档位须为31/62/93/124 mA",
            "Three immutable PA integers from 0 to 255 are required for each phase": "每个相位的三个PA须为0至255整数",
            "ADC code must be an integer from 0 to 3": "请选择有效的PD量程",
            "Low nominal current must not exceed high current for any LED": "每个波长的低相位名义电流不得高于高相位"}.get(str(exc), str(exc))


def decode_inputs(values):
    def number(key):
        value = values.get(key)
        if not isinstance(value, str) or re.fullmatch(r"[0-9]{1,3}", value.strip()) is None:
            raise ValueError("电流档位和PA须为十进制整数")
        return int(value.strip())
    if any(values.get(key) not in ADC_LABELS for key in ("adc1", "adc2")):
        raise ValueError("请选择有效的PD量程")
    return HdrParameters(number("low_range_ma"), number("high_range_ma"),
                         tuple(number(f"low_pa{i}") for i in (1, 2, 3)),
                         tuple(number(f"high_pa{i}") for i in (1, 2, 3)),
                         ADC_LABELS.index(values["adc1"]), ADC_LABELS.index(values["adc2"]))


def parameter_summary(params):
    low, high = params.nominal_currents_ma["low"], params.nominal_currents_ma["high"]
    return (f"低 {params.low_range_ma} mA档 / {'/'.join(f'{v:.2f}' for v in low)} mA；"
            f"高 {params.high_range_ma} mA档 / {'/'.join(f'{v:.2f}' for v in high)} mA；"
            "25帧/秒，6曝光，离体工程模式")


class HdrParameterDialog(tk.Toplevel):
    def __init__(self, parent, params):
        super().__init__(parent)
        self.original, self.result = params, None
        self.title("远近双电流参数")
        self.transient(parent); self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.vars = {key: tk.StringVar(self, value=value) for key, value in encode_inputs(params).items()}
        frame = ttk.Frame(self, padding=16); frame.pack(fill="both", expand=True)
        ranges = ttk.Frame(frame); ranges.pack(fill="x", pady=(0, 12))
        for col, phase, title in ((0, "low", "低相位电流档（mA）"), (2, "high", "高相位电流档（mA）")):
            ttk.Label(ranges, text=title).grid(row=0, column=col, sticky="w", padx=(0, 8))
            ttk.Combobox(ranges, textvariable=self.vars[phase + "_range_ma"], values=("31", "62", "93", "124"),
                         state="readonly", width=7).grid(row=0, column=col + 1, padx=(0, 18))
        light = ttk.Frame(frame); light.pack(fill="x")
        for col, label in enumerate(("LED / 波长", "低PA", "低名义峰值", "高PA", "高名义峰值")):
            ttk.Label(light, text=label).grid(row=0, column=col, sticky="w", padx=(0, 14), pady=(0, 8))
        self.current_labels = []
        for row, nm in enumerate((660, 770, 850), 1):
            ttk.Label(light, text=f"LED{row} / {nm} nm").grid(row=row, column=0, sticky="w", padx=(0, 14), pady=8)
            labels = []
            for col, phase in ((1, "low"), (3, "high")):
                ttk.Spinbox(light, textvariable=self.vars[f"{phase}_pa{row}"], from_=0, to=255, width=6).grid(
                    row=row, column=col, padx=(0, 14))
                label = ttk.Label(light, width=12); label.grid(row=row, column=col + 1, sticky="w", padx=(0, 10))
                labels.append(label)
            self.current_labels.append(labels)
        receive = ttk.Frame(frame); receive.pack(fill="x", pady=(12, 6))
        for row, key, label in ((0, "adc1", "PD1 / 近端量程"), (1, "adc2", "PD2 / 远端量程")):
            ttk.Label(receive, text=label).grid(row=row, column=0, sticky="w", padx=(0, 16), pady=5)
            ttk.Combobox(receive, textvariable=self.vars[key], values=ADC_LABELS, state="readonly", width=23).grid(
                row=row, column=1, sticky="w")
        ttk.Label(frame, text="固定 25 SPS / 平均1 / 积分117.3 µs / 稳定12 µs / ALC开 / 偏置0",
                  foreground="#626b75").pack(anchor="w", pady=(8, 4))
        ttk.Label(frame, text="仅离体工程测试；实际LED电流、光功率及温升未测", foreground="#965711").pack(anchor="w", pady=4)
        self.error_text = ttk.Label(frame, wraplength=560, foreground="#a13232")
        self.error_text.pack(fill="x", pady=(5, 4))
        buttons = ttk.Frame(frame); buttons.pack(fill="x", pady=(8, 0))
        ttk.Button(buttons, text="恢复默认", command=self.reset).pack(side="left")
        ttk.Button(buttons, text="确定", command=self.confirm).pack(side="right")
        ttk.Button(buttons, text="取消", command=self.destroy).pack(side="right", padx=8)
        for var in self.vars.values(): var.trace_add("write", lambda *_: self.preview())
        self.bind("<Escape>", lambda _: self.destroy()); self.bind("<Return>", lambda _: self.confirm())
        self.preview(); self.update_idletasks()
        self.geometry(f"+{max(0,parent.winfo_rootx()+(parent.winfo_width()-self.winfo_reqwidth())//2)}"
                      f"+{max(0,parent.winfo_rooty()+(parent.winfo_height()-self.winfo_reqheight())//2)}")
        self.grab_set()

    def selected_parameters(self): return decode_inputs({key: var.get() for key, var in self.vars.items()})

    def preview(self):
        try:
            params = self.selected_parameters()
            for i, labels in enumerate(self.current_labels):
                for phase, label in zip(("low", "high"), labels):
                    label.configure(text=f"约 {params.nominal_currents_ma[phase][i]:.2f} mA")
            self.error_text.configure(text="")
        except ValueError as exc: self.error_text.configure(text=parameter_error(exc))

    def reset(self):
        for key, value in encode_inputs(HdrParameters()).items(): self.vars[key].set(value)

    def confirm(self):
        try: self.result = self.selected_parameters()
        except ValueError as exc:
            messagebox.showerror("双电流参数无效", parameter_error(exc), parent=self); return
        self.destroy()
