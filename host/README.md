# MAX86141 原始采集上位机

macOS Apple Silicon 独立应用：双击 `MAX86141 Raw Recorder.app`，无需安装 Python。
启动不会自动连接或采集；macOS 退出菜单和 Command-Q 也会等待现有的有序关闭流程。
构建方法和适用范围见 [macOS 说明](../packaging/MACOS.md)。

界面控件、状态、采集模式、图轴及安全提示均为中文。设备原始日志、串口命令、
CSV 列名和原始 ADC 数据保持原样，不翻译或修改证据。中文模式对应协议如下：
旧协议：三波长原始采集=`wear`；单波长=`stream 1/2/3`；LED 关闭暗基线=`dark`。
本地全参数版GUI默认62mA档/PA8，使用原子 `acq2` 命令，在CSV开始前逐项核对22项实际回读。
参数窗口开放四档电流、各灯PA0–255、ADC、积分/稳定时间、SPS/平均、输入电容档、ALC/滤波及突发模式。
详见[范围、组合限制和固定保护项](../docs/full-parameters-zh.md)。旧`acq`协议和旧有设置类保持兼容。
旧固件拒绝新命令时不回退；下方历史协议说明仍适用于未指定参数的旧命令路径。

Windows 启动命令（在仓库根目录执行）：

```powershell
python -m pip install -r host/requirements.txt
python -m host.app
```

Windows 管道/重定向中的中文帮助请使用 `python -X utf8 wear_host.py --help`。
非仓库目录导入测试显式使用 UTF-8 子进程及解码，不将默认 CP1252 管道兼容性写成已验证。

连接后选择模式和 1 至 60 秒时长，阅读实验用途安全须知后开始。只有新鲜供电状态
读回确认后，界面才显示“供电关闭已确认”；关闭串口不等于供电已确认关闭。
模拟界面始终标记“模拟数据 / 未连接设备”，不得作为实机或人体安全通过的证据。
支持温度遥测的固件会在采集状态行显示“芯片温度”，单位为摄氏度。读数为 MAX86141
芯片内部温度，不是皮肤或体温，也不能作为热安全判断。等待首条遥测或固件不支持时显示
`--`；采集期间温度无效或超过 3 秒未更新时显示“不可用”，结束时清空。

以下为完整的技术约束与数据格式说明。

Experimental on-body raw acquisition software. The board and software are not
qualified medical equipment and do not establish human-contact safety. No SpO2,
HbO/HbR or diagnostic result is produced. Before connecting a person, the operator
must independently establish electrical isolation, insulated enclosure, suitable
optical/thermal exposure and safe skin contact. Software cannot verify these.

## Run

From the repository root, with Python3 and Tk installed:

```powershell
python -m pip install -r host/requirements.txt
python -m host.app
```

Only the exact C8/MAX USB identity303A:1001 /80456B2C1BC8 can be opened. ECG is
excluded. Connect verifies OFF; every Start performs a fresh probe and powered
health check before a1..60s capture. Wear records three sequential LED exposures
and two PPG channels at nominal25frames/s. Single LED and dark are also available.
STOP and window-close request ordered shutdown and fresh OFF confirmation. If
OFF is unverified, remove MAX power rather than assuming the closed port is safe.
No automatic restart/current adjustment or firmware flashing occurs.

Modes require the corresponding firmware. Wear specifically requires protocol1
WEAR_CONFIG plus bounded WEAR_SYNC metadata; old firmware cannot pass wear data
validation. Physical currents and spectra are not measured by this application.

## Data

Each capture creates a unique prefix and four local files: `.raw.bin` (unaltered
serial bytes), `.device.log` (decoded device lines), `.csv` (original ADC values
with a derived frame index), and `.json` (settings, outcome and validation).
Dark CSV also keeps raw8192-biased values; metadata records offset_counts8192.
Wavelength mapping660/770/850nm is user supplied, not a spectral calibration.
Elapsed values are FIFO-read timestamps, not exact conversion times. Duplicate
elapsed values are retained. Complete wear frames have six ordered words; no
missing frame/tag repair, deduplication or interpolation is performed.

When the powered status advertises `CAPABILITIES die_temp=1`, the host requests
optional temperature telemetry with the `acq2 ... temp` suffix. The `DIE_TEMP`
records are kept in `.raw.bin` and `.device.log`, not written to the PPG CSV or
included in frame validation. Older firmware still receives the original command.

Completion requires formal device PASS, same-run diagnostics, exact raw/CSV/tx
count closure, no residual serial tail and final verified OFF. The nominal frame
count allows+/-1 endpoint frame; this is not a clock-accuracy certification.
The view wavelength selector changes the display only, not saved data.

## Offline Demo And Tests

```powershell
python -m host.app --demo --auto-start --seconds 5 --quit-after 7
python -m unittest discover -s host/tests -v
```

Demo never imports pyserial or opens any port. Its files are prefixed SIMULATED,
metadata never claims hardware completion/OFF verification, and its curves are
synthetic. `--screenshot path.png` is a demo-only QA option requiring Pillow; it
captures only this application window. No real on-body test has been performed
by adding or building this host.
