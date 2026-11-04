"""Chinese controls for atomic, on-board acquisition settings."""

import re
import tkinter as tk
from tkinter import messagebox, ttk

from .parameter_dialog import ADC_LABELS, TINT_LABELS, Tooltip


RATE_MILLIHZ = (24995, 50027, 84021, 99902, 199805, 399610,
                24995, 50027, 84021, 99902, 8000, 16000, 32000, 64000,
                128000, 256000, 512000, 1024000, 2048000, 4096000)
SPS_LABELS = tuple(f"{hz} SPS / {'双脉冲' if 6 <= i <= 9 else '单脉冲'}" for i, hz in
                   enumerate((25,50,84,100,200,400,25,50,84,100,8,16,32,64,128,256,512,1024,2048,4096)))
SETTLE_LABELS = ("4 µs", "6 µs", "8 µs", "12 µs")
BIAS_CODES = (1, 5, 6, 7)
BIAS_LABELS = ("0–65 pF / 0x1", "65–130 pF / 0x5", "130–260 pF / 0x6", "260–520 pF / 0x7")
FILTER_LABELS = ("CDM", "FDM")
BOOL_KEYS = ('alc_disabled', 'add_offset', 'low_power', 'burst_enabled')
ENUMS = {'adc1': ADC_LABELS, 'adc2': ADC_LABELS, 'tint': TINT_LABELS,
         'sample_rate_code': SPS_LABELS, 'average_code': tuple(str(1 << i) for i in range(8)),
         'settle_code': SETTLE_LABELS, 'pd1_bias': BIAS_LABELS, 'pd2_bias': BIAS_LABELS,
         'filter_fdm': FILTER_LABELS, 'burst_rate_code': ('8 Hz', '32 Hz', '84 Hz', '256 Hz')}


def parameter_error(exc):
    text = str(exc)
    return {
        'Unsupported sample rate / exposure count / integration time': '采样率、曝光数量与积分时间组合超出芯片时序范围',
        'Low-power mode requires core sample rate <=128 SPS': '低功耗模式要求芯片采样率不超过128 SPS，请降档或关闭低功耗',
        'Unsupported burst rate / core sample rate / averaging combination': '突发输出率、芯片采样率与平均次数的组合不受支持',
        'USB text budget is 2048 rows/s; reduce output rate or increase averaging': '文本串口预算为2048行/秒，请降低输出率或增加平均次数',
        'Duration must be 1..60 seconds': '时长必须为1至60秒的整数',
        'Unknown capture mode': '请选择有效的采集模式',
    }.get(text, text)


def encode_inputs(params):
    values = {**{f'range{i+1}': str(v) for i, v in enumerate(params.led_ranges_ma)},
              **{f'pa{i+1}': str(v) for i, v in enumerate(params.pa)},
              **{key: getattr(params, key) for key in BOOL_KEYS}}
    for key, labels in ENUMS.items():
        value = getattr(params, key)
        index = BIAS_CODES.index(value) if key.startswith('pd') else int(value)
        values[key] = labels[index]
    return values


def decode_inputs(values):
    def number(key, allowed):
        value = values.get(key)
        if not isinstance(value, str) or len(value.strip()) > 3 or re.fullmatch(r'[0-9]+', value.strip()) is None:
            raise ValueError('电流档位和PA必须是十进制整数')
        result = int(value)
        if result not in allowed: raise ValueError('电流档位须为31/62/93/124 mA，PA须为0至255')
        return result
    result = dict(led_ranges_ma=tuple(number(f'range{i}', (31,62,93,124)) for i in (1,2,3)),
                  pa=tuple(number(f'pa{i}', range(256)) for i in (1,2,3)))
    for key in BOOL_KEYS:
        if type(values.get(key)) is not bool: raise ValueError('开关设置无效')
        result[key] = values[key]
    for key, labels in ENUMS.items():
        if values.get(key) not in labels: raise ValueError('请选择有效的采集参数')
        index = labels.index(values[key])
        result[key] = BIAS_CODES[index] if key.startswith('pd') else bool(index) if key == 'filter_fdm' else index
    return result


def needs_exposure_confirmation(params, mode):
    if mode == 'dark': return False
    active = range(3) if mode == 'wear' else (int(mode[-1])-1,)
    tint = (14.8, 29.4, 58.7, 117.3)[params.tint]
    settle = (4, 6, 8, 12)[params.settle_code]
    rate = ((8,32,84,256)[params.burst_rate_code] * (1 << params.average_code)
            if params.burst_enabled else RATE_MILLIHZ[params.sample_rate_code] / 1000)
    pulses = 2 if 6 <= params.sample_rate_code <= 9 else 1
    baseline = (62 * 8 / 255) * (117.3 + 12) * 24.995
    for i in active:
        current = params.led_ranges_ma[i] * params.pa[i] / 255
        if current > 62 * 8 / 255 + 1e-9 or current * (tint+settle) * rate * pulses > baseline + 1e-6:
            return True
    return False


def parameter_summary(params):
    num, den = params.output_rate_ratio
    ranges = '/'.join(str(v) for v in params.led_ranges_ma)
    currents = '/'.join(f'{v:.2f}' for v in params.nominal_led_currents_ma)
    return (f'LED {ranges} mA档，名义峰值 {currents} mA；'
            f'{num/den:.6g} 帧/秒，平均 {1<<params.average_code}，偏置 {params.offset_counts}')


class FullParameterDialog(tk.Toplevel):
    def __init__(self, parent, params, mode):
        super().__init__(parent)
        self.original, self.mode, self.result = params, mode, None
        self.title('完整采集参数')
        self.transient(parent); self.resizable(False, False)
        self.protocol('WM_DELETE_WINDOW', self.destroy)
        self.vars = {key: (tk.BooleanVar(self, value=value) if type(value) is bool else tk.StringVar(self, value=value))
                     for key, value in encode_inputs(params).items()}
        frame = ttk.Frame(self, padding=16); frame.pack(fill='both', expand=True)
        self.tabs = ttk.Notebook(frame); self.tabs.pack(fill='both', expand=True)
        light, receive, timing = (ttk.Frame(self.tabs, padding=14) for _ in range(3))
        for page, name in ((light,'发光'),(receive,'接收'),(timing,'时序')): self.tabs.add(page, text=name)
        self.current_labels, self.controls = [], {}
        for col, text in enumerate(('LED / 波长', '电流档（mA）', 'PA码', '名义峰值')):
            ttk.Label(light, text=text).grid(row=0, column=col, sticky='w', padx=(0,12), pady=(0,10))
        for i, nm in enumerate((660,770,850)):
            active = mode == 'wear' or mode == f'led{i+1}'
            ttk.Label(light, text=f'LED{i+1} / {nm} nm').grid(row=i+1, column=0, sticky='w', padx=(0,16), pady=10)
            box = ttk.Combobox(light, textvariable=self.vars[f'range{i+1}'], values=('31','62','93','124'), width=10,
                               state='readonly' if active else 'disabled')
            box.grid(row=i+1, column=1, padx=(0,12)); self.controls[f'range{i+1}'] = box
            spin = ttk.Spinbox(light, textvariable=self.vars[f'pa{i+1}'], from_=0, to=255, width=7,
                               state='normal' if active else 'disabled')
            spin.grid(row=i+1, column=2, padx=(0,12)); self.controls[f'pa{i+1}'] = spin
            label = ttk.Label(light, width=17); label.grid(row=i+1, column=3, sticky='w'); self.current_labels.append(label)
        ttk.Label(light, text='实际LED电流、光功率及温升未测', foreground='#965711').grid(row=4, column=0, columnspan=4, sticky='w', pady=(18,8))
        for row, key, label in ((0,'adc1','PD1 / 近端量程'),(1,'adc2','PD2 / 远端量程'),
                                 (2,'pd1_bias','PD1 输入电容档'),(3,'pd2_bias','PD2 输入电容档'),
                                 (4,'filter_fdm','数字滤波')):
            self.combo(receive, row, key, label)
        self.offset = ttk.Checkbutton(receive, text='启用数字偏置（单脉冲8192 / 双脉冲4096码）', variable=self.vars['add_offset'])
        self.offset.grid(row=5, column=0, columnspan=2, sticky='w', pady=(12,7))
        ttk.Checkbutton(receive, text='关闭环境光抵消 ALC', variable=self.vars['alc_disabled']).grid(row=6,column=0,columnspan=2,sticky='w',pady=7)
        for row, key, label in ((0,'sample_rate_code','芯片采样率 / 脉冲'),(1,'average_code','片内平均次数'),
                                 (2,'tint','ADC积分时间'),(3,'settle_code','LED稳定时间'),(4,'burst_rate_code','突发输出率')):
            self.combo(timing, row, key, label)
        ttk.Checkbutton(timing, text='启用低功耗模式（芯片采样率不超过128）', variable=self.vars['low_power']).grid(row=5,column=0,columnspan=2,sticky='w',pady=(12,7))
        ttk.Checkbutton(timing, text='启用突发采集', variable=self.vars['burst_enabled']).grid(row=6,column=0,columnspan=2,sticky='w',pady=7)
        if mode == 'dark': self.vars['add_offset'].set(True); self.offset.configure(state='disabled')
        self.preview_text = ttk.Label(frame, wraplength=530, foreground='#626b75', justify='left')
        self.preview_text.pack(fill='x', pady=(12,4))
        self.error_text = ttk.Label(frame, wraplength=530, foreground='#a13232', justify='left')
        self.error_text.pack(fill='x', pady=(0,4))
        buttons = ttk.Frame(frame); buttons.pack(fill='x', pady=(8,0))
        ttk.Button(buttons, text='恢复默认', command=self.reset).pack(side='left')
        ttk.Button(buttons, text='确定', command=self.confirm).pack(side='right')
        ttk.Button(buttons, text='取消', command=self.destroy).pack(side='right', padx=8)
        for var in self.vars.values(): var.trace_add('write', lambda *_: self.preview())
        self.bind('<Escape>', lambda _: self.destroy())
        self.bind('<Return>', lambda _: self.confirm())
        self.preview(); self.update_idletasks()
        self.geometry(f'+{max(0,parent.winfo_rootx()+(parent.winfo_width()-self.winfo_reqwidth())//2)}'
                      f'+{max(0,parent.winfo_rooty()+(parent.winfo_height()-self.winfo_reqheight())//2)}')
        self.grab_set()

    def combo(self, page, row, key, label):
        ttk.Label(page, text=label).grid(row=row,column=0,sticky='w',padx=(0,18),pady=7)
        box = ttk.Combobox(page, textvariable=self.vars[key], values=ENUMS[key], state='readonly', width=28)
        box.grid(row=row,column=1,sticky='w',pady=7); self.controls[key] = box

    def values(self): return {key: var.get() for key, var in self.vars.items()}

    def selected_parameters(self):
        from .core import FullAcquisitionParameters
        return FullAcquisitionParameters(**decode_inputs(self.values()))

    def preview(self):
        from .core import Settings
        try:
            params = self.selected_parameters()
            for i, label in enumerate(self.current_labels):
                active = self.mode == 'wear' or self.mode == f'led{i+1}'
                current = params.nominal_led_currents_ma[i] if active else 0
                label.configure(text=f'约 {current:.2f} mA' if active else 'LED关闭')
            self.preview_text.configure(text=parameter_summary(params))
            settings = Settings(self.mode, 1, parameters=params)
            hz = params.output_rate_ratio[0]/params.output_rate_ratio[1]
            rows = hz * (6 if self.mode == 'wear' else 2)
            extra = '；高于原默认暴露，启动前须确认离体配置' if needs_exposure_confirmation(params, self.mode) else ''
            self.error_text.configure(text=f'{rows:.4g} 行/秒；启动同步上限 {settings.sync_timeout_ms/1000:.4g} 秒{extra}',
                                      foreground='#965711' if extra else '#18734b')
        except ValueError as exc:
            self.error_text.configure(text=parameter_error(exc), foreground='#a13232')

    def reset(self):
        for key, value in encode_inputs(type(self.original)()).items(): self.vars[key].set(value)
        if self.mode == 'dark': self.vars['add_offset'].set(True)

    def confirm(self):
        from .core import Settings
        try:
            params = self.selected_parameters()
            Settings(self.mode, 1, parameters=params)
            if self.mode == 'dark':
                from dataclasses import replace
                params = replace(params, add_offset=self.original.add_offset)
            self.result = params
        except ValueError as exc:
            messagebox.showerror('参数无效', parameter_error(exc), parent=self); return
        self.destroy()
