# 另一台电脑 Agent 测试交接

## 2026-10-29晚间最新状态

先读[本日修复记录](HIL_RETEST_2026-10-29.md)和[晚间光学及中断记录](OPTICAL_SESSION_2026-10-29.md)。下方10-25及更早内容、端口和待办是历史上下文，不代表当前仍ID00或尚待线束回环；下方通用执行模板也不代表本轮已完成全部验证。

- 当前目标是正常接U12的C8/MAX主板，USB303A:1001、序列号`80:45:6B:2C:1B:C8`；本机当时COM5，新会话必须重新枚举。另一块末尾1B:80的ECG主板未操作。
- 板内修复版应用回读SHA256为`762291e9cefdeca387294d6c44bf4450a29dfc9ee3e5235f11f09ed1f0eef7bf`，对应已核对b283522源码。本日晚间没有修改/烧录固件，不要用旧本地9B46版本覆盖它，也不要把文档提交当作固件升级。
- 三波长D1/R/D2九窗均两路50/50、issues=0；六项离线响应条件满足，但不是原生test SUMMARY PASS或整板合格。遮挡是衣物紧贴、LED开启，不是严格暗电流；缺少LED-off对照，PPG1暗基线漂移仍待解释。
- 固定非接触罩下两次850nm短重复均成功；随后60秒连续采集只收到658/658，最后elapsed26323ms，无capture完成行。主机66秒等候超时后stop/status，22:12:10.684确认两路OFF、off_verified=yes、fault_latched=no，串口进程退出。
- 下一步优先补充中止路径的可追溯原因，区分USB状态、输出背压及其他失败，再重测连续采集。不能因无最终错误字样就判无溢出或60秒通过，也不能直接认定MAX/TXU损坏；不绕过断连、FAULT、关电或输出保护来取得PASS。
- 原始日志、完整flash/NVS及固件二进制不随此文档上传。报告保留本地日志文件名和SHA256；主机timeout/exit码与串口原文是不同证据域。当前无需重复万用表测量或旧ID00排查，后续动作以用户现场新反馈为准。

## 历史上下文

**2026-10-25 历史诊断：** 当时目标为用户确认的 U12、COM6、序列号 `80:45:6B:2C:1B:80`，没有其他共享 SPI 模块。日志 `logs/device-monitor-261025-205058.log` 中 TCA 输入为 `0xFF00 → 0xFF08 → 0xFF0C`，使能/FAULT 检查正常。两使能低时 CS 经 5 秒弱下拉再释放读 0，P03 高后释放读 1，支持经传感器 R1 的 3V3 通路有响应，但不是电压测量。PART_ID 当时仍全 0x00；SPI 事务中弱上拉使读数变成 0xFF、弱下拉使其变成 0x00，未观察到有效 MISO 驱动，不能称为有效芯片 ID。当时已停机，未进行光学测试，`cable` 回环尚待物理准备；后续进度已由本页顶部10-29记录更新。较早记录见 [本次记录](HIL_RETEST_2026-10-25.md)，端口仍须实时识别。

**启动行为已变更：** 当前固件启动仅释放 NIRS SPI 并将两路使能置 OFF，不再自动 probe 或请求传感器上电。正常测试必须明确发送 `probe`；该命令含约 5 秒的被动诊断。桥接线束 pin7/8 时只能执行下述 `cable` 测试，禁止 `probe`/LED 命令。

本文件提供随工程交付的执行上下文，不取代使用者在另一台电脑上给出的当次明确指令。开始前先阅读 `README.md` 和 `VALIDATION.md`，以实际枚举到的设备、串口输出和用户现场反馈为准，不把本文当作已经完成的硬件测试证据。

## 目标

在另一台 Windows 电脑上构建、上传并运行 MAX86141 工程板测试，收集完整串口日志，判断以下项目：

- ESP32-S3 与 MAX86141 的 SPI 通信、三次器件身份读取、软复位和配置读回是否正常。
- FIFO 是否无溢出、标签顺序正确、两路 PPG 均取得足够样本。
- LED1/LED2/LED3，即 660/770/850 nm，在 D1/R/D2 物理放置下，两路光电通道是否都有可重复响应。
- stop、超时、断连和输出回压后的 shutdown 行为是否符合预期。

**2026-10-24 历史基线：** 用户已修复 2026-10-20 确认的反序线束。在同一 ESP32 的 USB COM5 上，本轮两次诊断均确认 TCA9555=0x20、使能读回/FAULT 正常、CS=HIGH，主控侧 SCLK/MOSI 均跟随 010 输出。但三次 PART_ID 与 100 kHz FF/80 读数仍全为 0x00，身份检查失败，未进行光学测试。MISO 在仅 3V3D 和双轨开启时均随弱拉读 1/0，不能据此证明实际供电正常或芯片损坏。stop/status 确认两路使能 OFF、off_verified=yes、fault_latched=no，监视器已关闭；历史日志为 `logs/device-monitor-261024-180733.log`。当前无整板 PASS 结论，软件构建/接口修复均不等于板子可用。

已收到 `Netlist_Schematic4_2026-10-24.enet`，连接器与 SPI/TXU 方向匹配。网表缺少 PD_GND 到 GND 的单点连接，需要 PCB 铜连接/net-tie 证据确认；这影响光学参考，不是已证实的 ID 全零根因。用户无万用表，表示焊接正常，但尚无照片或模拟电压证据。下一步先按下述步骤做断开传感器的线束回环；具备仪表后再受控测量 1V8、VLED、TXU VCCA/VCCB/OE。两份网表均无这些电源轨的 ADC 反馈，不能拿 EN/FAULT 代替实际电压，也不能拿停机时 0 V 判故障。

## 已确认硬件约定

- SPI：NIRS_CS=GPIO17、MOSI=11、SCLK=12、MISO=13；NIRS_DRDY=GPIO18 为无内部上拉的普通输入，不参与 PASS。传感器 MAX INT# 和连接器 pin10 均未连接，DRDY=0 不是故障证据。GPIO14/PPG_INT 不用于本次测试。
- 共享总线的 PPG_CS=GPIO10、ECG_CS=GPIO15 保持高电平取消选择；GPIO17 是当前被测器件片选，只在 SPI 事务中拉低。初始化 SPI 前后均验证 NIRS_CS 能读回高电平，失败则释放 CS 并中止。
- I2C：SDA=GPIO8、SCL=GPIO9。TCA9555 的 A0/A1/A2 接地；仅扫描 0x20-0x27，必须唯一且为 0x20 才继续。
- TCA9555 P03=NIRS_3V3D_EN、P02=NIRS_5V_EN，分别控制两颗 TPS2553DBVR-1；P13=NIRS_FAULT，为两颗 TPS2553 共用的低有效故障输入。对 TCA 寄存器做读改写，保留其他引脚。
- 上电顺序为 P03/3V3D -> CS/SPI 初始化并请求 MAX shutdown -> P02/5V；关电为 MAX shutdown -> P02/5V OFF -> 释放 SPI -> P03/3V3D OFF。使能引脚有实际输入读回及 FAULT 检查，但不等于测量板端电压。
- ME1 VIN/CE=VLED，OUT=1V8，给 MAX VDD_ANA/VDD_DIG 和 TXU VCCB 供电；TXU VCCA/OE=3V3。P03 单独开启不代表 MAX 已供电，前置 shutdown 也不保证抵达 MAX。MISO 诊断仅用输入弱上/下拉并恢复 FLOATING，从不驱动输出；偏置结果仅为高阻/驱动状态推断，不是模拟电压证明，关电余压也会干扰判断。
- 3V3A_EXT 在传感器上未使用，不控制、不依赖；本工程不驱动 SYNC_OUT。线束必须按两板电气针号核对，不能仅看插头外观。
- LED1=660 nm、LED2=770 nm、LED3=850 nm。
- 固件不配置或驱动 GPIO42/LDO_EN。
- 光学测试只启用一个 LED，使用 31 mA 档、PA=`0x08`，不得改成 `0xFF`。

在上传或运行 `test`/`stream` 前，仍应由现场操作者在 MAX86141 板端确认 VDD_ANA/VDD_DIG 为 1.7-2.0 V、VLED 为 3.1-5.5 V。若电压不符、异常发热或出现 shutdown readback 失败，立即停止并断电排查。

## 建议执行顺序

1. 解压后进入包含 `platformio.ini` 的 `max86141` 目录。
2. 按 `README.md` 安装 PlatformIO Core 或 VS Code PlatformIO。不要复制开发机绝对路径。
3. 运行构建和端口枚举：

```powershell
powershell -ExecutionPolicy Bypass -File .\tools\platformio.ps1 -Task Build
powershell -ExecutionPolicy Bypass -File .\tools\platformio.ps1 -Task Devices
```

4. 通过插拔前后列表和硬件 ID 确认真实 ESP32 USB 端口。不要沿用开发机 COM 编号，不要选择 Bluetooth/BTHENUM 或缺乏 USB/VID 证据的端口。
5. 使用刚确认的精确端口上传。helper 会重新构建并在上传前再次验证端口：

```powershell
$boardPort = Read-Host '输入刚确认的 ESP32 USB COM 端口名'
powershell -ExecutionPolicy Bypass -File .\tools\platformio.ps1 -Task Upload -Port $boardPort
```

6. 复位后重新运行 Devices，因为原生 USB COM 号可能变化。然后打开监视器：

```powershell
powershell -ExecutionPolicy Bypass -File .\tools\platformio.ps1 -Task Devices
$boardPort = Read-Host '输入复位后的 ESP32 USB COM 端口名'
powershell -ExecutionPolicy Bypass -File .\tools\platformio.ps1 -Task Monitor -Port $boardPort
```

7. 保存启动日志；启动不自动 probe、不请求传感器上电。确认无回环桥接、传感器已按正常线序连接后，明确发送 `probe`，等待约 5 秒被动阶段完成。先要求 TCA 唯一候选 0x20、安全 OFF、3V3D/5V 使能读回和 FAULT clear，且 NIRS_CS 在输出配置、SPI 初始化后均为高；再要求三次 `PART_ID=0x25`、身份和复位/配置检查通过，最终出现 `PASS passive identity/reset/configuration`。温度超范围只是 WARN；CS 无法拉高、FAULT/I2C 错误、`0x24`、`0x00`、`0xFF`、三次不一致、复位超时或寄存器不匹配均需停止排查。probe 成功后电源保持 ON、MAX 保持 shutdown，不自动采集。
8. 先让用户准备好遮光物和白纸，再发送 `test`；每个提示只有 30 秒。每次只在用户确认物理放置完成后发送一个 `next`：
   - D1：不透光物完整遮盖两个光电通道。
   - R：哑光白纸距窗口 10 mm，允许误差 +/-2 mm。
   - D2：再次完整遮光。
   - 对 660、770、850 nm 依次重复，共九次 `next`。770/850 nm 肉眼不可见不算失败。
9. 保存从 `probe` 到最终 `SUMMARY` 的完整原始日志，不只摘录 PASS 行。
10. 如需单灯观察，可使用 `stream <1|2|3> [seconds]`，默认 10 秒、最大 60 秒；它不能代替 D1/R/D2 光学验证。
11. 测试结束或需要等待较久时发送 `stop`，确认无关电错误后关闭监视器。stop、完整 test/stream 结束、等待超时、USB 断连或故障均执行依序关电；交互提示等待期间只 shutdown MAX，仍保持两路电源 ON 并监视 FAULT。关闭电源后必须重新 `probe` 才可继续 test/stream。若 5V OFF 无法确认，固件不会贸然关闭 3V3D，应由操作者立即断电。

## 判定与回报

### 无万用表时的 `cable` 回环

以下是2026-10-25时的回环待办和通用安全步骤，不代表当前仍没有回环实测或本轮必须重复执行；最新进度以本文顶部为准。只有当次确需回环时，先要求现场操作者断开 USB/其他电源并将传感器板完全拔下；线束主控端仍在 U12，仅在线束自由端桥接电气 pin7/MOSI 与 pin8/MISO。不要桥接传感器板、任何电源针或其他针；不确定针号时先核实照片。确认没有其他共享 SPI 模块后重接 USB，固件启动保持两路使能 OFF。

用户确认准备完成后仅发送 `cable`：两路使能全过程 OFF，MOSI/MISO 始终 INPUT，通过 MOSI 弱拉发送 0x59；每位将 MISO 反向弱拉预充后释放读取。预期 MOSI/MISO 均为 0x59；PASS 仅证明这两条信号路径回环，不证明电源、TXU 或 MAX 正常，不升级为整板 PASS。测试后发送 `stop`，断开 USB、移除桥接，再接回传感器，之后才可明确 `probe`。桥接存在时禁止 `probe`、`test`、`stream`、`next`。详细步骤见 README 第4节。

只有在以下证据齐全时，才可报告该板完成本次可用性验证：

- TCA9555 地址、使能读回、FAULT 和 CS 高电平检查正常，digital 和 reset/configuration 通过。
- FIFO 无溢出、无非法/乱序标签，并且每个采集窗口两路 PPG 均不少于 25 个有效样本。
- 660/770/850 nm 各自的两路 PPG 都得到 `RESPONSE_DETECTED`，并完成最终 SUMMARY。
- 现场确认供电、距离和遮盖方法正确，日志中没有未解释的 FAIL。

`WARN` 或 `USER_CHECK` 不是整板损坏结论。应保留原始数据，检查放置、供电、LED/PD 路由与焊接后复测。未执行的阶段必须报告为 `NOT_PERFORMED`，不能写成 PASS。

最终回报至少包含：电脑/端口、构建结果、固件 SHA-256、板端电压、完整 probe 结果、每个波长两路 PPG 的统计和结论、FIFO 错误计数、stop/超时/断连观察、原始日志保存位置，以及明确的 `PASS`、`WARN/需复测` 或 `FAIL` 结论。

## 禁止事项

- 不向 Bluetooth/BTHENUM 端口上传或监视。
- 不绕过身份、复位、配置读回或 FIFO 错误继续判 PASS。
- 不绕过 CS 高电平、TCA 地址、FAULT 或电源读回检查；不要反复向疑似短路的 CS 输出高电平。断电核对并修复线束后再复测。
- 不提高 PA，不使用高电流示例值，不驱动 GPIO42/LDO_EN。
- `cable` 前必须断电并完全断开传感器，只桥接自由线束 pin7/8；桥接未拆除前不运行 probe 或任何 LED 命令，不将回环 PASS 当成传感器 PASS。
- 不执行整片擦除、存储格式化、eFuse、OTA 或其他破坏性恢复操作。
- 串口发生 POWER OFF UNCONFIRMED、shutdown 验证失败、异常发热或供电异常时，不依赖软件继续试验，应立即断电。
