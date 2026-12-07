# MAX86141 工程板上电与光学验证

**2026-12-07 联合采集源码预览（尚未实机验证）：** 为同一 ESP32-S3 上的
ADS1292R ECG + MAX86141 三波长双 PD 采集增加共享 SPI / 限量 FIFO API。
完整独立固件与记录工具在 [ECGLab 联合开发分支](https://github.com/thisisneymar123/ECGLab/tree/codex/ecg-ppg-joint-20261207)，
板型、引脚和驱动契约见[联合说明](docs/joint-acquisition.md)。
**12-07 新主板已改为 GPIO 供电控制并增加 U8 三态 MISO；本仓库默认旧 TCA9555 固件不能烧到新板。**
新增源码不代表已合并、发布固件或刷写设备；仅供无人体台架，不是精确同步或安全认证。

**2026-11-10 远近双电流版：20261110-v1。** 每周期三波长各有低/高两次曝光，
显示低电流PD1和高电流PD2，保存全部12个原始值。C8/MAX应用区已烧录并完整回读，
方法见[双电流说明](HDR_ZH.md)，实测范围及限制见[本轮记录](HIL_HDR_2026-11-10.md)。
下方是历史版本，不代表本轮人体采集或安全资格验证。

**2026-11-04 全参数采集与芯片温度：`20261104-v1`。** 中文 Windows 上位机在采集期间显示
MAX86141 芯片温度（不是皮温/体温）。保留桌面全参数版的采集设置；上位机和应用固件
一起发布，详见[版本说明](docs/releases/20261104-v1.md)和[参数说明](docs/full-parameters-zh.md)。

**2026-11-02 AFE台架版：`20261102-v1`。** 新增显式 `bench base|offset|pd2low [seconds]`，
62mA档/PA8（约1.95mA名义峰值，不是实际62mA），比较偏置和PD2量程；普通wear/dark/单灯
电流及原始协议保持兼容。补充模拟报警使能/读清锁存、实际寄存器快照及严格C8证据闭合。
用法见[台架说明](BENCH_ZH.md)，部署与实测以[本轮HIL](HIL_AFE_BENCH_2026-11-02.md)为准。
这不是人体安全或脉搏检测合格结论，不得把原始贴身数据或备份上传GitHub。

**Mac独立上位机：** arm64版0.3.1及打包源码见[Mac构建说明](packaging/MACOS.md)。
普通界面沿用31mA档；新的62mA档台架对照由专用CLI显式运行。

**人体佩戴原始采集预览：** 新增三波长顺序曝光的 `wear [seconds]` 及 Windows 图形上位机，
说明见 [中文使用说明](RECORDER_ZH.md) 与 [Raw Recorder](RAW_RECORDER.md)。仅记录原始双PD数据，不计算血氧或血红蛋白浓度。
本预览尚未完成新模式实机/人体测试，也不代表电气隔离、光学或接触安全已合格。
下方v1/v2为此前已完成的工程测试版本；新源码和构建产物不等于板内已更新。

**此前台架版本：`20261030-v2`，工程预发布。** 私有仓库为
[MAX86141Bench](https://github.com/thisisneymar123/MAX86141Bench)，
[版本说明](docs/releases/20261030-v2.md)、[版本管理](docs/VERSIONING.md)、
[10-29实机记录](HIL_RETEST_2026-10-29.md)。版本号采用北京时间日期加当日序号，
源码经分支/PR记录，编译固件随同名Release发布；不能把新源码等同于板内固件已更新。

**10-30固定暗箱LED对照：** v2只扩展宿主脚本及测试记录，固件与v1字节一致，
本轮未重新烧录。capture_led.py复用同一C8安全采集路径，单独标记LED/波长/偏置，
普通LED采集偏置0，不能像dark一样扣8192。结果及限制见
[固定暗箱对照](HIL_LED_ENCLOSURE_2026-10-30.md)，不冒充纯PD暗电流或整板验收。

**10-30 LED-off暗基线：** 新增独立 `dark [seconds]`，六路LED及pilot电流全部置零并验证，
双PD、25sps、ALC开启，ADD_OFFSET=8192码。dark CSV保留原始值、LED/波长均为0，
校正值使用有符号raw-8192，不截负值；这不是隔离的PD本体暗电流或整板验收。
仅更新C8应用区并完整回读校验，未操作另一块ECG板。结果与限制见
[LED-off实机记录](HIL_DARK_2026-10-30.md)。以下10-29段落是历史阶段，USB瞬时异常
及三轮60秒后续验证以[USB恢复记录](HIL_USB_RECOVERY_2026-10-30.md)为准。

**10-29最新实测：** 用户报告更换同型号MAX86141并修复短路后，通信已恢复。
本版修复重复probe在传感器1V8未建立时要求shutdown读回的问题，仅预供电阶段
采用明确标记未验证的原始请求，正常供电后的shutdown读回、FAULT、CS和关电保护不变。
C8应用区已烧录并回读校验；三轮probe/OFF均通过，每轮ID三次0x25，无FAULT。
LED1/2/3分别完成2秒短时FIFO检查，两路各50样本、issues=0x0000。
晚间已完成三波长D1/R/D2共9次独立stream窗口，六项双通道差异均达到同版本离线响应门槛；
这不是原生test SUMMARY PASS。用户随后确认D1/D2是衣物紧贴窗口，LED仍开启，
缺少LED-off对照，不能当作严格暗电流或仅凭差值分离LED激励贡献，PPG1暗基线漂移仍待解释。
非接触固定罩下两次850nm短重复均50/50、issues=0；追加60秒连续采集只收到658/658样本，
最后elapsed=26323ms，无capture完成行，主机超时后stop/status确认两路OFF并关闭串口。
下一步优先取得中止/USB/输出保护的触发原因，再复测连续采集，不据此直接返修MAX/TXU。
详见[10-29晚间光学及中断记录](OPTICAL_SESSION_2026-10-29.md)。本次未修改或烧录固件；
0.0000 C温度读数仍待专门验证，长期稳定性未通过验证，不能宣称整板合格。
LED/PD已由用户确认焊接完整；另一块80/ECG主板未操作。

后续历史段落保留原日期。涉及“当前/最新/未读到ID”等旧描述时，以本段和10-29记录为准。

**测量窗口修正（2026-10-27 19:56）：** 已捕获旧测量在5748ms因HWCDC连接状态false而提前关电；第8脚疑似0V不构成转换故障证据。新版仅对无SPI测量窗口确认持续USB丢失100ms，保留其他故障/stop/超时保护，记录关断原因并每5秒报告。自动HIL得到完整60000ms控制计时后timeout关电，主动stop和测量中status也通过；板端电压仍需用户复核。Python24/native77，最新固件SHA256 `9B46361961EE3DE8E8BFE7138D862C966ED14BB18EE793C9E182B4649327CFFE`，详见 [10-27记录](HIL_RETEST_2026-10-27.md)。

**补充实测（2026-10-27）：** 主控曾运行ECG_BENCH，经用户确认已切回并核实MAX固件。用户有效窗口实测C1=3.3V、C2=1.8V；随后一轮独立GPIO ID复测36次仍none/down=00、up=FF，未取得25。已确认使能OFF、监视器退出。下一步是TXU实际使能/转换功能，不再重复电源电容测量；详见 [10-27记录](HIL_RETEST_2026-10-27.md)。

**当前状态（2026-10-26，本机调试）：** COM5/末尾 `1B:C8` 的线束回环已连续两次通过。用户报告有效供电窗口内 U12.1=5V、传感器 ME1 OUT=1.8V，传感器 U1.8 到 TXU1.5 为0 ohm。按用户要求暂将焊接/连线复查放到最后。新增 `rails [seconds]` 与 `idcheck`，独立 GPIO 只读两轮72次仍为无偏置/下拉00、上拉FF，未读到25；两路使能已关、监控已退出，尚无整板 PASS。Python24/native57通过。完整记录见 [2026-10-26 实测](HIL_RETEST_2026-10-26.md)。**下方10-25及更早的“最新”描述均为历史，特别是无万用表、回环待测和 COM6 的状态已被本段更新。**

**最新诊断（2026-10-25）：** 当前目标是用户确认的主板 U12、USB COM6，序列号末尾 `1B:80`；用户确认没有其他共享 SPI 模块。最新日志 [device-monitor-261025-205058.log](logs/device-monitor-261025-205058.log) 显示 TCA 输入随两路使能依次为 `0xFF00 → 0xFF08 → 0xFF0C`，FAULT 未触发。CS 作为输入时，两路使能低、弱下拉保持 5 秒后释放读 0，P03 高后释放读 1；结合传感器 R1=100k 上拉，这支持 U12 的 3V3 通路有响应，但不是 3.3V 电压测量。PART_ID 仍全为 0x00；在 SPI 读事务中，MISO 弱上拉时读 `0xFF`、弱下拉时读 `0x00`，说明没有观察到有效数据驱动，不能把这些偏置读数当成芯片 ID。两路使能已 OFF，尚无整板 PASS；新的 `cable` 回环测试仍待用户完成物理准备后执行。先前记录见 [2026-10-25 实测记录](HIL_RETEST_2026-10-25.md)，下方 2026-10-24 内容为历史基线。

本项目用于 ESP32-S3-WROOM-1U-N16R8 主控板经现有 GH1.25 线缆连接 MAX86141 板的工程调试，不用于医疗诊断或人体生理测量结论。**编译成功不等于硬件可用。** 本机自动化结果见 [VALIDATION.md](VALIDATION.md)，实际可用性必须由现场供电测量、实时串口 probe/FIFO 和物理光学试验共同确认。

**历史基线（2026-10-24）：** 用户已修复此前确认的反序线束。本轮两次诊断均确认 TCA9555=0x20、使能读回/FAULT 正常，CS=HIGH，主控侧 SCLK/MOSI 均跟随 010 输出；原 CS 被拉低现象已消失。但三次 PART_ID 仍均为 0x00，100 kHz 的 FF/80 读命令也均为 0x00，未通过身份检查，未进行光学测试。MISO 在仅 3V3D 与两轨开启时均为弱上拉读 1、弱下拉读 0；这与主控侧 MISO 未被强驱动相容，但不能区分缺电、转换器未使能或通路断开，更不能证明模拟电压或芯片损坏。stop/status 确认两路使能 OFF、off_verified=yes、fault_latched=no，监视器已关闭。原始日志见 [历史串口日志](logs/device-monitor-261024-180733.log)；尚无整板 PASS 结论。

已收到并核对 `Netlist_Schematic4_2026-10-24.enet`：连接器与 SPI/TXU0304 方向匹配；ME1 从 VLED/5V 生成 1V8，P03 单独开启不等于 MAX 已供电；MAX INT# 与连接器 pin10 未连接，故 DRDY=0 不是故障证据。网表的 PD_GND 仅连接 MAX1.C5 和两颗 PD 阳极，未显示到 GND 的单点连接；[ADI Rev5 第49页](https://www.analog.com/media/en/technical-documentation/data-sheets/max86140-max86141.pdf)要求该单点接地，需确认 PCB 铜连接/net-tie，不能直接视为 ID 全零的原因。用户目前无万用表，已表示焊接正常，但尚无照片或电压测量证据；下一步先做下述断开传感器的 `cable` 回环以区分线束/主控与传感器侧问题，再检查实际 1V8、VLED、TXU 供电/OE。当前停机状态测得 0 V 不具有诊断意义。

## 1. 接线与上电前检查

断电插拔线缆；核对地线、连接器方向及用户已确认的供电接线，不要根据 GPIO 表猜测电源针脚。

| 信号 | ESP32-S3 GPIO | MAX86141 |
| --- | ---: | --- |
| NIRS_CS | 17 | CSB，当前被测器件片选 |
| SENSOR_MOSI | 11 | SDI |
| SENSOR_SCLK | 12 | SCLK |
| SENSOR_MISO | 13 | SDO |
| NIRS_DRDY | 18 | 主板预留；传感器 pin10/INT# 未连接 |

固件在 SPI 启动前将 PPG_CS=GPIO10、ECG_CS=GPIO15、NIRS_CS=GPIO17 拉高；PPG/ECG 保持取消选择，仅 NIRS_CS 在事务中拉低。NIRS_DRDY GPIO18 为普通 INPUT，不启用 ESP32 内部上拉，也不作为 PASS 条件；传感器网表中 INT# 未接出，不能用此读数判断 MAX 状态。GPIO14/PPG_INT 不用于本次 MAX86141 测试。固件检查 NIRS_CS 在 GPIO 输出配置后及 SPI 初始化后都能读回高电平，否则释放 CS 并停止，不继续 SPI。**GPIO42/LDO_EN 从不配置或驱动**；不要为了排错添加电平翻转。

电源由 TCA9555 和两颗 TPS2553DBVR-1 控制，不是 ESP32 GPIO 直接供电：

| 信号 | 连接与行为 |
| --- | --- |
| I2C SDA / SCL | GPIO8 / GPIO9 |
| TCA9555 地址 | 扫描 0x20-0x27，必须唯一且为 0x20；A0/A1/A2 接地 |
| NIRS_5V_EN | TCA9555 P02，控制 5 V TPS2553 |
| NIRS_3V3D_EN | TCA9555 P03，控制 3.3 V TPS2553 |
| NIRS_FAULT | TCA9555 P13，两颗 TPS2553 共用的低有效 FAULT 输入 |
| 3V3A_EXT | 传感器未使用，不控制、不依赖 |

主控板网表 U12 的电气针号为：1=NIRS_5V、2=3V3A_EXT、3=NIRS_3V3D、4/5=GND、6=SCLK、7=MOSI、8=MISO、9=NIRS_CS、10=NIRS_DRDY、11=SYNC_OUT、12未使用。必须按两块 PCB 的实际电气针号核对线束，不以插头外观判断顺序；本工程不驱动 SYNC_OUT。上电按 P03/3V3D -> CS/SPI 初始化并请求 MAX shutdown -> P02/5V；关电按 MAX shutdown -> P02/5V OFF -> 释放 SPI -> P03/3V3D OFF。任何使能读回或 FAULT 检查失败均停止，不将 TCA 输出高电平等同于传感器端电压正常。

传感器的 ME1 VIN/CE 均接 VLED，输出 1V8 接 MAX VDD_ANA/VDD_DIG 和 TXU VCCB；TXU VCCA/OE 接 3V3。因此 P02/5V 未开启时不能把前置 shutdown 请求当成已到达 MAX。MISO 弱拉诊断仅切换输入内部电阻并恢复无拉状态，不驱动 MISO；结果不替代 `0x25` 身份检查。关电后的电容余压也可能影响仅 3V3D 阶段读数。

两份网表没有将 U12 两路输出或 1V8 接入 MCU/ADC 的电压反馈节点。[TPS2553 的 FAULT](https://www.ti.com/lit/ds/symlink/tps2553-1.pdf)报告过流、过温或反向电压，并非 power-good；[TXU0304](https://www.ti.com/lit/ds/symlink/txu0304.pdf)在任一路供电缺失或 OE 低时可呈高阻。故当前只能缩小到 5V/1V8、转换器供电/OE、焊接或 MISO 连通性，不能由 EN=高或数字读回推算出实际电压。

LED1=660 nm，LED2=770 nm，LED3=850 nm。770/850 nm 不一定肉眼可见，不能用“看不亮”判定故障。

上电前先检查连接及短路风险，再在受控供电下、上传或发出任何 test/stream 命令前，用万用表在 **MAX86141 板端** 对地测量：

| 电源轨 | 允许范围 |
| --- | --- |
| VDD_ANA、VDD_DIG | 各 1.7-2.0 V |
| VLED | 3.1-5.5 V |

范围不符立即断电排查，不上传、不做光学测试。固件不能测量这些电源轨；串口打印的范围只是人工检查提示。不要把主控电源正常视为传感器板端电源正常。

## 2. 在另一台 Windows 电脑构建

准备可传数据的 USB 线、ESP32-S3 原生 USB Serial/JTAG 接口、PowerShell 和网络。原生 USB 使用 GPIO19/GPIO20。首次构建需下载平台/框架/工具链；MAX86141 驱动已本地固定，无需另找驱动源码。

任选一种安装路径：

- 安装 VS Code 与 PlatformIO IDE 扩展，等待扩展完成 PlatformIO Core 安装。helper 支持 PATH 上的 `pio`，也支持 `%USERPROFILE%\.platformio\penv\Scripts\pio.exe`。
- 已有 Python 3 与 `py` 的新电脑可在 PowerShell 建立独立 Core 环境，以下 PATH 仅影响当前窗口：

```powershell
py -m venv "$env:USERPROFILE\.venvs\platformio"
& "$env:USERPROFILE\.venvs\platformio\Scripts\python.exe" -m pip install platformio==6.1.19
$env:Path = "$env:USERPROFILE\.venvs\platformio\Scripts;" + $env:Path
pio --version
```

复制整个项目目录，包含 `src`、`include`、`lib`、`tools`、`platformio.ini`、文档和原始 BOM/PDF；`.pio`、Python 缓存及 `*.log` 是生成物，不需复制。`.gitignore` 不会自动从资源管理器复制或压缩包中排除文件，打包时应手动排除这些生成物。不需要在目标电脑保留开发机的绝对路径，也不要初始化 Git 才能构建。

在项目目录打开 PowerShell，先执行：

```powershell
powershell -ExecutionPolicy Bypass -File .\tools\platformio.ps1 -Task Build
powershell -ExecutionPolicy Bypass -File .\tools\platformio.ps1 -Task Devices
```

Build 必须退出 0。目标环境 `max86141_test` 固定 Espressif32 6.13.0、Arduino-ESP32 2.0.17，并覆盖为 16 MB QIO/80 MHz flash、8 MB OPI PSRAM；测试本身不依赖 PSRAM。PlatformIO 标题可能仍显示基础 N8 板，这是基础板元数据，不是本机测得的容量。版本及产物校验见 VALIDATION。

## 3. 选择真实 USB 端口、上传和监视

先通过插拔前后的 Devices 列表确认哪一个是真实 ESP32 USB 端口，并核查描述/硬件 ID。helper 拒绝含 Bluetooth/BTHENUM 的端口，也拒绝没有 USB/VID 证据的端口；USB candidate 仍需人工确认是这块板，不能随便选择其他 USB 串口。

下列命令通过输入获取**刚枚举到的精确端口名**，不预设 COM 编号：

```powershell
$boardPort = Read-Host '输入刚确认的 ESP32 USB COM 端口名'
powershell -ExecutionPolicy Bypass -File .\tools\platformio.ps1 -Task Upload -Port $boardPort
```

Upload 会先验证端口、Build，构建成功后再次验证端口，最后才上传。没有唯一的安全端口时会退出失败，不要绕过校验。COM3/COM4 曾被确认为蓝牙端口，ESP32 曾枚举为 USB COM5；这些均为历史记录，必须重新枚举，不固定沿用任何 COM 编号。

ESP32-S3 原生 USB 的 COM 号可能在首次上传或复位后变化。上传后重新枚举，再输入当前端口：

```powershell
powershell -ExecutionPolicy Bypass -File .\tools\platformio.ps1 -Task Devices
$boardPort = Read-Host '输入复位后当前的 ESP32 USB COM 端口名'
powershell -ExecutionPolicy Bypass -File .\tools\platformio.ps1 -Task Monitor -Port $boardPort
```

监视器固定 115200。退出通常使用 Ctrl+C；上传前关闭占用串口的监视器/其他终端。Devices 的长硬件 ID 可能挤掉表格末列，仍应检查完整 JSON：

```powershell
# 若使用 IDE 安装且 pio 不在 PATH，请改用其实际 pio.exe 路径执行同一命令。
pio device list --json-output
```

### 无端口或上传失败的恢复

先确认数据线、原生 USB 接口、供电及 Windows 设备管理器中的设备状态，关闭占用串口的软件。需要下载模式时，按住 BOOT，按一下 RESET/EN，松开 RESET 后再松开 BOOT，重新运行 Devices 并输入新端口后重试 Upload。完成后按 RESET 正常启动，再枚举并 Monitor。按钮名称/存在性以实际主控板为准；没有按钮时按板卡说明处理，勿短接未知引脚。两次上传失败后先停止盲目重试并保留错误输出。

不执行整片擦除、存储格式化、eFuse 修改、OTA 或其他破坏性“修复”。需要观察启动日志时先打开 Monitor 再 RESET；错过日志时直接发 `probe`，无需反复上传。

## 4. 启动行为与命令

启动仅释放 NIRS SPI 引脚、初始化 I2C/TCA9555 并将两路使能置于安全 OFF；**不自动 probe、不请求传感器上电，也不自动点亮 LED**。必须明确输入 `probe` 才开始正常诊断。SPI 为 mode 0、MSB first、1 MHz。probe 先核对 TCA 地址并确认安全 OFF，再用约 5 秒进行使能低状态的被动诊断，随后依次验证 P03/3V3D、CS 高电平和 P02/5V 的使能/FAULT 状态；日志包括原始 TCA 快照与偏置诊断。然后打印三次原始 PART_ID，要求均为 `0x25`，验证 20 ms 内软复位及相关复位寄存器，最后以 100 ms 超时读取芯片温度。温度转换会在已验证所有 LED 序列/电流为零后短暂唤醒，随后回 shutdown，不是光学采集。温度超出 -40..125 C 为 WARN。成功时打印 `PASS passive identity/reset/configuration`，供电仍保持 ON、MAX 保持 shutdown，以便后续 test/stream；失败时按顺序关电。约 5 秒被动阶段不是程序卡死，也不证明电容已完全放电。

在 Monitor 内输入 ASCII 命令并回车；不要输入 PowerShell 命令。

| 命令 | 行为 |
| --- | --- |
| `probe` | 安全关电并重新初始化电源控制，再进行身份/复位/配置/温度诊断；成功后才可 test/stream |
| `cable` | 仅在下述物理准备完成后运行；始终保持两路使能 OFF，使用 MOSI/MISO 输入弱拉做线束回环，不进行 SPI 或传感器测试 |
| `rails [seconds]` | 明确开启限时供电供万用表测量；默认30秒、范围1-60秒，不初始化SPI或配置LED；到时或stop依序关电，EN/FAULT不是电压反馈 |
| `idcheck` | 必须从传输/电源OFF开始；5秒窗口内用独立GPIO以MODE0/3和10/100us半周期只读ID，各偏置三读，结束关电；不代替完整probe |
| `test` | 开始 LED1、LED2、LED3 各 D1/R/D2 的交互测试 |
| `next` | 仅在当前放置完成后，触发当前阶段采集 |
| `stream <1|2|3> [seconds]` | 单灯 CSV 流；默认 10 s，整数 1-60 s，例如 `stream 2 10` |
| `stop` | 取消当前流程、请求 shutdown、依序关闭 5V/3V3D；之后需重新 probe |
| `status` | 当前状态、电源控制状态及分项结果，不等于重新测量 |
| `help` | 显示命令 |

test 每次等待 next 最多 30 s，等待期间 MAX shutdown、两路电源仍 ON，并持续轮询 FAULT。单次 next 是约 250 ms 稳定加 2 s 采集的有界同步操作，期间输入的 stop 要等该次操作返回后处理；不是即时硬件断电按钮。stream 为非阻塞轮询，持续检查命令及连接，指定秒数是稳定后的采集时间，LED 活动另含约 250 ms 稳定期。完整 test/stream 正常结束、超时、断连、命令错误、FIFO 错误、FAULT/I2C 错误和输出回压均进入 shutdown/依序关电清理；物理 shutdown 是否真正送达、板端电压是否下降仍需实机证据。若 5V OFF 无法确认，固件拒绝继续关闭 3V3D并报告断电要求。遇到 POWER OFF UNCONFIRMED、shutdown 验证失败或异常发热，立即断电检查。

### `cable` 线束回环，2026-10-26 已实测两次通过

这一步只验证主控与线束的 MOSI/MISO 信号连通，不能证明电源、TXU0304 或 MAX86141 正常。必须先让现场操作者完成并确认以下物理准备，Agent 不得直接在仍连接传感器的状态下运行：

1. 断开主控 USB 和其他外部电源；将 MAX 传感器板与线束完全分离。
2. 线束主控端仍接 U12；只在**线束自由端**桥接电气 pin7（MOSI）与 pin8（MISO）。不要在传感器板上桥接，也不要碰 pin1/2/3 电源针或其他针脚。不确定电气针号时先提供照片，不按插头朝向猜测。
3. 确认共享 SPI 的其他接口无模块，再连接 USB。新固件启动保持使能 OFF，没有自动 probe。
4. 在串口仅输入 `cable`。该命令先确认两路使能 OFF；MOSI 和 MISO 均为 INPUT，只用 MOSI 的弱上/下拉发送 `0x59`，MISO 每位先用相反弱拉预充，再释放读取，避免把电容串扰当成导通。结束后恢复无弱拉并再次关闭使能。
5. 预期行是 `CABLE expected=0x59 MOSI=0x59 MISO=0x59 PASS; signal_loopback_only`。其他结果需保留原始日志排查；这个 PASS 仅属于两条信号线回环，不升级为 HIL/整板 PASS。
6. 发 `stop` 并断开 USB，移除 pin7/8 桥接后才可重新连接传感器、上电并明确输入 `probe`。**桥接尚在时禁止 `probe`、`test`、`stream` 或 `next`。**

## 5. D1 / R / D2 操作步骤

测量通过后发 `probe` 并保存完整日志，再发 `test`。对屏幕当前提示的每一个波长严格执行以下步骤，共九次 next；不要一次粘贴多个 next。

1. LED1 660 nm 的 D1：用不透光物完整遮盖光学窗口，覆盖两路光电二极管，放稳后输入 `next`；保持不动直到本次采集完成。
2. R：移开遮盖，使用哑光白纸，距光学窗口 10 mm (+/-2 mm)，覆盖两路视场，固定距离/角度后输入 `next`；保持到采集完成。
3. D2：再次不透光遮盖，放稳后输入 `next`，等待该波长结果。
4. 跟随提示，对 LED2 770 nm 重复 D1、R、D2 三个放置/next 步骤。
5. 跟随提示，对 LED3 850 nm 重复 D1、R、D2 三个放置/next 步骤，等待最终 SUMMARY。
6. 保存从 probe 到最终 SUMMARY 的串口日志，记录板号、电压、距离、测试时间、端口及固件 SHA-256。770/850 nm 不可见不算失败。需要中断时发 `stop`；超时后重新 probe/test，不把未做完的阶段当成通过。

每次只启用一个 LED：31 mA 档、PA=`0x08`，约 0.97 mA（名义值，不是实测电流）；双 PPG、25 sps、117.3 us 积分、12 us LED settling，稳定 250 ms 后清 FIFO，10 ms 轮询、每阶段 2 s。不可自行套用 PA=`0xFF` 的高电流例程。

## 6. CSV 与判读

输出混合了提示、诊断、统计和 CSV，分析时只提取对应表头及六列数据行，不将 SUMMARY 等文本当作数据。重复表头是不同采集窗口的开始；利用紧邻的 LED/D1/R/D2 提示区分阶段。

```text
elapsed_ms,led,wavelength_nm,tag,ppg,value
```

`elapsed_ms` 是当前采集窗口开始后的毫秒数（读取时刻，不是逐样本硬件时间戳），`led` 为物理 LED 1/2/3，`wavelength_nm` 为 660/770/850，`tag` 为十六进制 FIFO 标签，`ppg` 为通道 1/2，`value` 为无单位的 19 位原始 ADC 值，范围 0..524287 (`0x7FFFF`)。三个物理 LED 均使用序列 slot 1，因此 PPG1 标签均为 `0x01`、PPG2 均为 `0x07`，不是按物理 LED 编号改变标签。

统计包含 `n/min/max/mean/span/sd/zero/full`；光学行包含平均暗值、反射均值、差值绝对值 delta、阈值、D1_D2 均值差及暗噪声。响应条件为反射均值与 (D1均值+D2均值)/2 的差值至少达到 `max(128, 5 * max(D1标准差,D2标准差))`。

| 结果 | 意义与限制 |
| --- | --- |
| PASS | 仅所标注的数字检查/数据检查成功；光学 PASS 必须双 PPG 均检测到响应，且所有阶段数据检查无 FAIL/WARN |
| WARN | 非致命异常，例如没有响应、温度异常或零/满量程占比过高；需要重测，不是整板合格证明 |
| FAIL | 身份错误、复位超时、配置读回失败、FIFO 溢出/标签错误、每路不足 25 样本或采集错误；停止并排查 |
| USER_CHECK | 还需人工物理检查/重复放置；NOT_PERFORMED 表示没完成，绝不等于 PASS |

反射窗口中零或满量程合计至少 95% 时 WARN；固件也对暗阶段报告 rail warning，因此全零暗阶段虽然可以是真实现象，仍可能使最终光学结果保持 WARN。无响应本身不能证明 PCB 坏了。最终 SUMMARY 分开报告 digital、reset_configuration、FIFO、三个波长；status 的结果是历史证据，不能替代新的完整测试。stream 仅检查有界 FIFO 数据，不能代替 D1/R/D2 光学试验。

## 7. 常见故障

| 现象 | 建议检查，不是确定根因 |
| --- | --- |
| `NIRS_CS GPIO17 cannot be driven HIGH` | 停止并断电，检查线束电气针序、CS 对地短路及电平转换；不要反复驱动被拉低的 GPIO。已知历史故障为线束全反序，修复后仍须复测 |
| TCA9555 扫描失败/多候选/非 0x20 | 核对 SDA8/SCL9、地址脚、供电和 I2C；不猜地址写寄存器 |
| NIRS_FAULT / power-state read failed / POWER OFF UNCONFIRMED | 停止并断电，核对 TPS2553、P02/P03/P13 与两路电源；FAULT clear 不证明传感器端电压合规 |
| 原始 PART_ID `0x00` / `0xFF` 或三次不一致 | 断电核对板端电源、共地、CS、MISO、线序/接触及电平转换；这些字节只提示可能的供电/通信故障 |
| `SPI_BIAS up_read=0xFF down_read=0x00` | 接收位跟随 MCU 弱拉，未观察到有效 MISO 数据驱动；这两项不是有效芯片 ID。先区分线束断路与传感器/TXU 供电或使能问题 |
| `0x24` | 固件识别为 MAX86140，而非要求的 MAX86141；核对实物丝印/BOM，不绕过身份检查 |
| reset timeout / reset register mismatch | 保存原始寄存器日志，核对电源稳定性、器件型号、接线及 SPI；不要靠调高电流解决 |
| configuration/readback 失败 | 保存错误并停止，核对电源/总线/型号；重新 probe 成功后再试 |
| FIFO overflow / unexpected tag/order | 排查终端读取、总线完整性、配置和采样；slot 1 必须 PPG1/PPG2 成对，不能忽略错误继续判 PASS |
| 每路不足 25 样本 | 检查实际 FIFO 采样/时序、通信及日志错误；不能降低门限掩盖问题 |
| 零值/饱和 WARN 或无响应 | 复核遮盖和白纸位置、两路视场、光照、电源、ADC 范围、LED/PD 焊接与路由；不直接判整板 FAIL，也不擅自增加 PA |
| 输出中止、backpressure、日志缺失 | 终端可能未及时读取；固件为安全会中止并请求 shutdown。恢复读取后输入 probe 再重新测试，保留失败日志 |
| shutdown request/readback 失败 | 立即断电检查；软件发送请求不等于已经确认 LED 关闭 |

## 8. 开发者可选测试与交接

普通固件 Build/Upload/Monitor 不需要本机 C++ 编译器。开发者运行 native 单元测试需额外安装可在 PATH 调用的宿主 C++11 编译器（如 MinGW GCC）；它不是 ESP32 交叉编译器。Python contract 测试需 Python 3，且会调用 PowerShell helper 的模拟端口流程：

```powershell
python -m unittest discover -s tests -p "test_*.py" -v
pio test -e native
```

驱动来源与许可证见 [SOURCE_VERSIONS.md](SOURCE_VERSIONS.md)。本机自动验证与待做的实机项分开列于 [VALIDATION.md](VALIDATION.md)。第二台电脑的最终可用结论需要实测供电正常、probe 成功、FIFO 成对有效、660/770/850 nm 双通道可重复响应，以及 stop/超时/断连后的安全行为证据。截至2026-10-29，身份检查和短时FIFO已通过，受条件限制的九窗离线对照已执行，但60秒连续采集未完成；最新实测与限制以本文顶部及[晚间记录](OPTICAL_SESSION_2026-10-29.md)为准，不能沿用历史ID00/回环待办作为当前状态，也不报告整板完全合格。
