# MAX86141 验证记录

## 最新状态：2026-10-26

本机 COM5/末尾C8：线束回环两次PASS，用户万用表报告 U12.1=5V、传感器1V8=1.8V、传感器U1.8到TXU1.5=0 ohm。新增有界 `rails` 和独立GPIO `idcheck`，后者两轮72次在MODE0/3、10/100us半周期下仍全部随弱拉为00/FF，未取得25。身份失败，FIFO/光学未执行；停机确认使能OFF，监视器关闭。Python24/24、native57/57、构建/烧录成功；详细证据、失败首轮的报告节奏修正和最终哈希见 [当日本机实测](HIL_RETEST_2026-10-26.md)。用户已取消跨电脑交接，焊接/连线复查按其要求暂后置。下方为历史记录。

## 最新定向诊断：2026-10-25

**已进一步确认 MISO 接收由 ESP 弱拉决定：上拉读 FF、下拉读 00，并非有效芯片响应。** 被动 CS 随 P03 从低变高，支持传感器 3V3 上拉路径已响应；5V/1V8 仍无直接电压反馈，故障点尚未唯一定位。已新增断使能阶段/逐路使能的原始寄存器记录、被动 CS/MISO 对照和 `cable` 弱拉回环命令。Python 24/24、native 39/39、构建/烧录成功。回环等待用户准备，尚无实物回环结果；启动不再自动 probe。详见 [U12/TXU 定向诊断](U12_POWER_TXU_DIAG_2026-10-25.md)。最终使能 OFF、监控关闭；下方为前序结果。

## 最新状态：2026-10-25

经用户确认，在 COM6、MAC `80:45:6B:2C:1B:80` 上重新构建、烧录并探测两次，**身份检查仍失败**：每次三读 ID=0x00，100kHz FF/80 读回也均为零。CS/SCLK/MOSI 主控端电平及 TCA 使能/FAULT 检查通过，MISO 双轨上电后仍随弱拉变化。未启动 LED/FIFO/光学测试；已 stop、确认使能 OFF/off_verified=yes，并关闭监控。见 [2026-10-25 报告](HIL_RETEST_2026-10-25.md)。本轮未修改源码，未重跑 Python/native；下方结果保留为历史记录。

## 最新状态：2026-10-24

**硬件复测未通过：** 接口反序修复后，CS/GPIO17 已能保持高，SCLK/MOSI 主控端翻转正常，TCA9555 使能读回及 FAULT 检查通过；但 MAX86141 三次 PART_ID 仍全为 0x00，100kHz 读回仍为 0。两轨开启后 MISO 仍随内部弱上/下拉变化，未观察到有效驱动。未启动 LED/FIFO/光学测试。已 stop，并确认两路使能 OFF、off_verified=yes；监控已关闭。以上数字读回不证明 TPS 输出和 MAX 1.8V 电压合规，也不能判定芯片损坏。

本轮构建/烧录成功，Python contract **20/20**；native suite 因迁移后无宿主 g++ 未重跑。已读取新的传感器网表 `Netlist_Schematic4_2026-10-24.enet`。完整数据、网表问题和当前固件哈希见 [2026-10-24 复测报告](HIL_RETEST_2026-10-24.md)。最新串口原始日志为 `logs/device-monitor-261024-180733.log`。

**以下内容为 2026-10-20 初始版本历史记录。** 其中旧 CS10/INT14 接线、无 USB 端口、未烧录、旧测试数量和固件哈希均不代表当前工程；当前接线和状态以本节、README 与上述复测报告为准。

## 历史记录：2026-10-20

记录时间：2026-10-20 15:24 起，Asia/Shanghai，UTC+08:00（Windows: China Standard Time）。
项目绝对路径：`C:\Users\Stark\Desktop\max86141`。

**AUTOMATED: PASS**，Python 15/15、native 32/32、ESP32-S3 Build 成功，均退出 0。

**HARDWARE-IN-LOOP: PENDING**，没有真实 USB ESP32 端口；未 Upload、未 Monitor、未测量板端电压、未获取 probe/FIFO/光学日志。本记录不能给出整板可用结论。

## 1. 实际命令与结果

以下命令在项目目录执行。完整输出保存在 `.superpowers/sdd/max86141-board-test-20261020/task-4-report.md`。

```powershell
python -m unittest discover -s tests -p "test_*.py" -v
```

退出 0，`Ran 15 tests in 7.795s`，`OK`，0 失败。

```powershell
# 仅该次 PowerShell 进程 PATH，未改用户/系统 PATH，不是固件运行依赖。
$env:PATH = 'C:\Users\Stark\Documents\4490\.tmp\piohome\packages\toolchain-gccmingw32\bin;' + $env:PATH
& 'C:\Users\Stark\.platformio\penv\Scripts\platformio.exe' test -e native
```

退出 0，1 个 test_logic suite、32/32 成功、0 失败，PlatformIO 时长 `00:00:00.755`。其他电脑仅在需要 native 测试时配置自己的宿主编译器，不复制此绝对路径。

```powershell
powershell -ExecutionPolicy Bypass -File .\tools\platformio.ps1 -Task Build
powershell -ExecutionPolicy Bypass -File .\tools\platformio.ps1 -Task Devices
```

分别退出 0。Build：1 个环境成功，PlatformIO 时长 `00:00:02.056`，RAM 20,712/327,680 bytes (6.3%)，flash 程序使用 285,829/6,553,600 bytes (4.4%)。分母为该分区/链接容量，不是整颗 flash 的可用空间证明。

## 2. 版本与产物

| 项目 | 本次观察值 |
| --- | --- |
| Python | 3.14.4 |
| PlatformIO Core | 6.1.19 (`platformio.exe --version`，退出 0) |
| Platform | platformio/espressif32 6.13.0 |
| Framework | framework-arduinoespressif32 3.20017.241212+sha.dcc1105b，Arduino-ESP32 2.0.17 |
| Xtensa ESP32-S3 / RISC-V | 均 8.4.0+2021r2-patch5 |
| esptool | tool-esptoolpy 2.41100.0 (4.11.0) |
| OpenOCD | tool-openocd-esp32 2.1100.20220706 (11.0) |
| native 宿主 GCC | MinGW-W64 i686-posix-dwarf-rev0 g++ 5.1.0，仅测试所用 |
| 本地 MAX86141 / SPI 库 | 1.0.0 / 2.0.0（构建依赖图） |

驱动依据 `SOURCE_VERSIONS.md`：仓库 https://github.com/thisisneymar123/MAX86141-Arduino，固定 commit `20dae5f36ca0be785b5f72fd16540e117f8d9378`；MIT 许可证保留于 `lib/MAX86141/LICENSE`。Task 4 未修改驱动。来源文件记录了下载时 Git blob SHA-1 检查；本记录不把该旧记录冒充本次重新联网验证。

`platformio.ini` 明确设置 N16R8：16 MB QIO flash/80 MHz、qio_opi/OPI PSRAM、default_16MB 分区及 USB 两个编译标志。构建标题仍打印基础板 N8/8 MB/No PSRAM，是元数据局限；不能据此或据覆盖项断言实物容量已验证。

| 文件 | 字节数 | 本次观察 LastWriteTime (UTC+08:00) | SHA-256 |
| --- | ---: | --- | --- |
| `.pio/build/max86141_test/firmware.bin` | 286192 | 2026-10-20T15:14:23+08:00 | `D3C81012BFE0C6E321CA9BD3772D06EBAB5AA993252FCFC998ECD5CC4D32EA34` |
| `BOM_max86141_Schematic2_2026-10-20.xlsx` | 7812 | 2026-10-20T11:53:19+08:00 | `A795140F74E25C0831D646B7CE99702319E131F6CFC8836122350C7DB6A753C3` |
| `max86140-max86141.pdf` | 1629348 | 2026-08-12T22:11:32+08:00 | `C7ACC8FEA1A7642BFE885E922AB1D816824CFFF51B3490196F22BAE1B0ACF886` |

Build 为增量构建，因此 firmware 时间早于本次验证时间；当前产物由本次成功 Build 检查，其 hash 与 Task 3 报告一致。BOM/PDF 当前均存在，Task agents 未有意修改，Task 4 内结束时重复检查其 hash/大小/时间与上述观察一致。**没有可信的任务开始前 hash 基线，不能据此证明这些原始文件在所有先前任务中逐字节未变。**

元数据命令（退出 0）：

```powershell
& 'C:\Users\Stark\.platformio\penv\Scripts\platformio.exe' --version
Get-Item -LiteralPath '.pio\build\max86141_test\firmware.bin','BOM_max86141_Schematic2_2026-10-20.xlsx','max86140-max86141.pdf' | Select-Object Name,Length,LastWriteTime | Format-List
Get-FileHash -Algorithm SHA256 -LiteralPath '.pio\build\max86141_test\firmware.bin','BOM_max86141_Schematic2_2026-10-20.xlsx','max86140-max86141.pdf' | Format-List
```

## 3. 实时端口与不上传的理由

helper Devices 在窄终端中长 HardwareId 会挤掉 Safety 列，因此又执行原始枚举，退出 0：

```powershell
& 'C:\Users\Stark\.platformio\penv\Scripts\platformio.exe' device list --json-output
```

| 端口 | 原始 description | 原始 hwid |
| --- | --- | --- |
| COM4 | 蓝牙链接上的标准串行 (COM4) | `BTHENUM\{00001101-0000-1000-8000-00805F9B34FB}_VID&000105D6_PID&000A\A&33AA5F9D&0&0B1F49FE05AA_C00000000` |
| COM3 | 蓝牙链接上的标准串行 (COM3) | `BTHENUM\{00001101-0000-1000-8000-00805F9B34FB}_LOCALMFG&0000\A&33AA5F9D&0&000000000000_00000000` |

两者均为 Bluetooth/BTHENUM，应为 unsafe，即使 COM4 同时含 VID 也不能当作 USB candidate。枚举中真实 USB ESP32 为 0，因此未调用 Upload 或 Monitor，HIL 保持 PENDING。安全过滤由本次 6 个 ToolSafetyContract 测试覆盖，但真实板的 USB 枚举/复位切换仍待实测。

## 4. 设计逐项审计

文件路径相对本项目。测试是逻辑执行或源文本 contract，不代替电气/光学测量。下表覆盖设计的目标、硬件、流程、结果、安全、交付和验证要求。

| 设计要求 | 实现/测试证据 | 物理边界或待做 |
| --- | --- | --- |
| 独立可移植工程，非医疗工程调试 | README 1-3；platformio.ini；SOURCE_VERSIONS | 第二台电脑首次安装/构建待重现 |
| ESP32-S3 N16R8、16 MB QIO/80 MHz、8 MB OPI、无 PSRAM 测试依赖 | platformio.ini；ProjectContract.test_board_configuration；无 PSRAM 分配调用 | 实物型号/容量 PENDING |
| 固定 Espressif 平台与 vendored commit/MIT，无远程应用源码依赖 | platformio.ini、lib/MAX86141、SOURCE_VERSIONS；test_vendor_and_provenance | 平台包首次下载仍需网络 |
| 原始 BOM/PDF 保留 | 本记录的三项元数据/hash；文件仍存在 | 无 pre-task hash 基线，不作历史不变证明 |
| GPIO10/11/12/13/14 对应 CS/MOSI/SCLK/MISO/INT | include/board_pins.h、beginTransport；test_pin_contract | 线缆/电平转换/电气完整性 PENDING |
| ECG_CS15、NIRS_CS17、PPG_CS10 在 SPI 前 high | beginTransport 的 latch 后 pinMode；test_pin_contract | 引脚实测 PENDING |
| SPI mode0/MSB first/1 MHz、明确 FSPI 引脚 | Max86141Runner 构造/beginTransport、driver rawRead/rawWrite；contract | 示波器/实机 PENDING |
| GPIO14 普通 INPUT、无内部上拉、只诊断不判 PASS | beginTransport/probe；test_pin_contract | 外部上拉来源待实物核查 |
| 不控制 GPIO42/LDO_EN | board_pins/runner/main 无该引脚调用；contract 与扫描 | 不添加软件使能；板端电源需万用表 |
| LED1/2/3=660/770/850 nm | wavelength、README、CSV | 实物 LED 波长/路由 PENDING |
| 板端 VDD_ANA/DIG 1.7-2.0 V、VLED 3.1-5.5 V 人工测量 | README 1、setup 提示；无软件电压测量承诺 | 上电/上传前人工测量 PENDING |
| USB19/20 native Serial/JTAG、USB_MODE=1/CDC_ON_BOOT=1、115200 | platformio.ini、Serial.begin；test_board_configuration | 真实连接与 COM 变化 PENDING |
| 不硬编码端口、运行时枚举且拒绝蓝牙、上传前构建成功 | tools/platformio.ps1 Resolve-Pio/Get-Devices/Assert-SafePort/Upload；6 个 ToolSafetyContract | COM3/4 均拒绝，不执行上传 |
| 被动启动，不自动点 LED | setup -> beginTransport/probe；test_serial_workflow_is_bounded_and_passive | 上电 LED 电流/光输出 PENDING |
| PART_ID 原始读三次，要求 0x25，区分 0x24/00/FF | probe 与 contract；README 故障表 | 实物 ID/通信 PENDING |
| soft reset 20 ms 自清、测试相关复位寄存器核对 | probe resets 表/softReset；test_acquisition_constants_and_shutdown | 实际 reset/读回 PENDING |
| die temperature 100 ms、-40..125 C 外 WARN、不隐去身份证据 | probe、summary digital/reset_configuration 独立；contract | 实际温度/时序 PENDING |
| 温度转换唤醒前 LED 序列/电流为零，结束 shutdown | probe reset 表/finishShutdown；Task 3 控制流审计 | 实际无光/关断 PENDING |
| probe/test/next/stream/stop/status/help 精确命令、空白/大小写、错误拒绝 | command_parser.cpp、8 个 parser native 测试；README 4 | 串口输入/USB 真实行为 PENDING |
| 修改配置前 shutdown、单 LED/双 PPG、31 mA/PA08、25 sps/117.3 us/12 us | configureLed、LED_PA 常量；contract | 电流/时序 PENDING；禁止 PA FF |
| 配置掩码读回、FIFO flush 后开始采集 | configureLed -> driver configure(config,true)/flushFifo；contract | 寄存器读回/FIFO PENDING |
| 稳定 250 ms、清稳定期数据、2 s 窗口、10 ms FIFO poll | captureLed/SETTLE_MS/CAPTURE_MS/POLL_MS；contract | 实时采样与边界 PENDING |
| 每 PD >=25 有效样本，slot1 标签 PPG1=01/PPG2=07 成对 | readSamples/finishAcquisition、expectedTag、assessCapture；native 标签/少样本测试 | 实际 FIFO 成对/频率 PENDING |
| overflow/invalid tags/采集错误 FAIL | readSamples、assessCapture；native failure 测试 | 实际错误注入 PENDING |
| count/min/max/mean/span/stddev/zero/full，19-bit 数据 | SampleStats、printStats、PPG_FULL_SCALE；native 宽统计/方差测试 | 原始值可信度 PENDING |
| CSV 时间/物理 LED/波长/tag/PPG/value | printHeader/readSamples；contract；README 6 | 六列数据及无损日志 PENDING |
| 每次测试结束及切灯前 shutdown | finishAcquisition、prompt、nextStage、finishShutdown；Task 3 所有出口审计 | 软件请求非物理断电证明 |
| D1 遮盖/R 哑光白纸 10 mm +/-2/D2 遮盖，每次 next、等待 shutdown/30 s | prompt/nextStage、PROMPT_TIMEOUT_MS；contract；README 5 | 九阶段放置及 repeatability PENDING |
| 暗平均、D1-D2 差、暗噪声、阈值 max(128,5*max(sd)) | assessChannel、printChannel；native exact/noise/boundary 测试 | 每通道反射刺激 PENDING |
| 双 PPG 检出且无 capture WARN/FAIL 才光学 PASS | assessOptical；native one/both/no-response/warning/failure 测试 | 三波长双通道证据 PENDING |
| 无响应 WARN/USER_CHECK，不凭不可见 770/850 nm 判失败 | printChannel/nextStage；README 5-7；native | 人工观察 PENDING |
| stream 默认10/最大60 s、非阻塞、每轮 stop/serial 检查 | parseCommand、pollStream/loop；native duration 测试、contract | 1 s 及60 s窗口、stop 延迟 PENDING |
| 超时/断连/错误/正常完成都请求 shutdown | cancel、loop、fail、finishAcquisition、abortOutput；Task 3 exit 表 | stop/超时/断连/错误/背压物理关断 PENDING |
| 输出回压/短写不阻塞 active stream、静默 cleanup | CheckedSerialOutput/outputFailure/abortOutput；test_active_stream_help_status_use_checked_output_and_silent_abort | 非读取主机/短写注入 PENDING；源 contract 非运行模拟 |
| PASS/WARN/FAIL/USER_CHECK 明确，未做不算 PASS | resultName/summary/printChannel、assessCapture/assessOptical；native+contract；README 6 | 整板结论 PENDING |
| 零/满量程合计 >=95% WARN，19bit 0/7FFFF | railDominated、assessCapture/Optical；native 94/95%、混合轨测试 | 暗阶段也可 WARN，README 已说明 |
| summary 分 digital/reset/config/FIFO/各波长，未做 optical 保留 USER_CHECK | summary；test_prompt_aborts_if_shutdown_readback_fails_and_summary_is_separate | 完整实机 SUMMARY PENDING |
| 不整片擦除/格式化/eFuse/OTA、不擅调供电 | helper 仅四任务、runner/main 检视、README 恢复章节 | Upload 只在真实板及测量后进行 |
| README 可在另一 Windows 安装/Build/Devices/Upload/Monitor，BOOT/RESET恢复 | README 2-3；helper exact-port/check-build/recheck | 新电脑安装/USB 驱动状态 PENDING |
| native C++11 无 Arduino、测试先行，完整软件回归 | env:native source filter；native 32/32、Python15/15；Tasks1-3 RED/GREEN 报告 | 本次只重新执行 GREEN，不重演历史 RED |
| 产物 size/hash、版本、树与安全扫描，生成物排除 | 本记录及 task-4-report；.gitignore | `.gitignore` 非自动打包过滤器 |
| 最终可用性由第二电脑日志与反射测试决定 | README 8、本记录 HIL PENDING | 不以编译或本记录替代 HIL |

## 5. 待实机交接门槛

第二台电脑记录 Build 版本/hash、实际端口、板端两路 1.8 V 和 VLED、电缆/板号。先 probe，必须三次 0x25、reset/config 成功，再采集三波长九阶段完整 CSV/统计/summary，核查双路响应与重复性；有 WARN 保留原始证据并复测，不将其升级为 PASS。另验证 stream/stop、等待超时、USB 断连及恢复后的安全关断行为，必要时在受控条件下观察真实 LED 电流。未上传/未采集的本机无法完成这些步骤。

最终检查未发现需修改固件的具体 blocker。已有测试局限包括源文本 contract 不能代替 Print 拒绝/短写的行为测试、输出安全时序和实际电气关断；这些风险不会被自动化 PASS 消除。

结束复核：2026-10-20T15:31:12+08:00 再次读取 firmware/BOM/PDF，三者 hash、大小、最后写入时间与上表一致；完整目录树（仅排除 `.pio` 内容）见 task-4-report。文档和 `.gitignore` 变更后再次执行相同 Python contract 命令，退出 0，15/15，7.926 s，0 失败。源码/文档/配置/脚本安全扫描未发现未完成实现占位、凭据、运行时固定端口、GPIO42 控制或 PA=0xFF 的写入；匹配项为扫描说明、模拟端口、记录/告警、掩码及 SPI 读指令，逐项解释见报告。
