# MAX86141 + ADS1292R 联合采集：驱动接口与主板版本边界

完整应用入口在 [ECGLab 联合开发分支](https://github.com/thisisneymar123/ECGLab/tree/codex/ecg-ppg-joint-20261207)：
选择独立 `ecg_ppg_bench` target，按其[联合操作说明](https://github.com/thisisneymar123/ECGLab/blob/codex/ecg-ppg-joint-20261207/docs/joint-acquisition.md)
使用专用 CLI，不使用两个仓库的旧桌面 GUI。本页记录驱动扩展和电路前提；新增源码尚无实机验证，不是烧录或人体使用许可。

## 先确认主板，不能直接烧旧固件

**本仓库默认 `max86141_test` 仍是旧版 TCA9555 主板固件，不是 2026-12-07 新主板的联合固件。不要把它烧到新板。**
新增低层 API 不会改变默认固件的板型、电源控制或串口协议。联合应用应使用独立、显式选择板型的 firmware target；不能把两个旧 `setup()/loop()` 或两个私有 SPI runner 拼在一起。

依据是用户提供的 2026-12-07 主板网表，以及仓库已有的 [MAX 传感器网表](<../Netlist_Schematic4_2026-10-24.enet>)。用户新网表不随此仓库复制或分发；网表连接也不是实板版本、焊接或安全认证的证明。

旧 [引脚定义](<../include/board_pins.h>) 把 GPIO15 命名为 `ECG_CS`；旧 [runner](<../src/max86141_runner.cpp>) 会把它拉高并在退出时结束共享 SPI。**在新板上 GPIO15 已是 NIRS_3V3D_EN，这个旧行为实际会请求传感器上电。** 旧 [NirsPower](<../src/nirs_power.cpp>) 通过 TCA9555 控电，也不能当作新板电源后端。

### 12-07 主板实际映射

下表的 ECG 指已另行核对接在 U11 的 ADS1292R，不按 `PPG_*` 文字标签猜器件。

| 功能 | GPIO / 电气连接 |
| --- | --- |
| 共享 MOSI / SCLK / MISO | 11 / 12 / 13 |
| ECG U11 CS / DRDY | 10 (`PPG_CS`) / 14 (`PPG_INT`) |
| MAX U12 CS / 预留 DRDY | 17 (`NIRS_CS`) / 18 (`NIRS_DRDY`) |
| U11 5V / 3V3D 使能 | 4 / 5，分别控制 PPG_5V / PPG_3V3D |
| U12 5V / 3V3D 使能 | 7 / 15，分别控制 NIRS_5V / NIRS_3V3D |
| U11 FAULT# / U12 FAULT# | 1 / 2，低有效，有板上 10kΩ 上拉 |
| SYNC_OUT | 47，共同引出到 U11.11、U12.11、FPC1.1 |

四路相关电源 EN 有板上 4.7kΩ 下拉；CS10/17 各有 10kΩ 上拉。新板没有旧 TCA9555 电源控制路径。GPIO4/5/7/15 不能再分配作 SPI 或其他信号；GPIO6 接板载 LED，GPIO16/21 分别为 AUX_5V_EN / AUX_FAULT，也不是空闲 SPI 候选。原线共 SPI 不需要随意挑新 GPIO 飞线。

**GPIO47 只在已经确认 U11.11 是 ADS RESET、U12.11 在现有 MAX 板上悬空时，才可按 ADS RESET 使用。** 它不是两个 AFE 的通用采样触发；不要接其他 AUX/FPC 同步设备，也不要为制造“同步”而周期翻转 RESET。

### U8 是允许共 MISO 的必要硬件前提

新主板 U8 为 SN74LVC125A：

- U11.8 `PPG_MISO_RAW` → U8.2/1A → U8.3/1Y `SENSOR_MISO`，U8.1/1OE 接 CS10。
- U12.8 `NIRS_MISO_RAW` → U8.5/2A → U8.6/2Y `SENSOR_MISO`，U8.4/2OE 接 CS17。
- U8 接 3V3_D。两个 `/OE` 低有效，所以 CS 高时对应返回输出为高阻。

[TI SN74LVC125A 数据手册](https://www.ti.com/lit/ds/symlink/sn74lvc125a.pdf) 的功能表明确 `/OE=H → Y=Z`。因此 **U8 正确安装、没有旁路且 CS10/17 严格互斥** 时，新板可原线共享 SPI。

这不能倒推旧板安全：[MAX 传感器网表](<../Netlist_Schematic4_2026-10-24.enet>) 的 TXU0304 将 `MISO_MAX` 从 B4 传到 A4Y，OE 固定接 3V3。
[TI TXU0304 数据手册](https://www.ti.com/lit/ds/symlink/txu0304.pdf) 说明 OE 高时主动传输，OE 低或满足电源隔离条件才高阻。MAX 自身 CS 高/SDO 释放，不代表 TXU 主板侧输出释放；ADS 板隔离器返回通道也不能凭 ADC CS 高就假设高阻。**无 U8 的旧板不能仅靠软件互斥直接并接这些返回输出。**

首次上电前应核对 PCB/装配版本和 U8 连通性；再用逻辑分析仪确认两 CS 从不同时低、设备返回不争用。若实物不符，先停止，补可验证的三态门控或另行改线，不以反复重试 SPI 代替电气排查。

## 已实现的向后兼容低层 API

声明和实现在 [MAX86141.h](<../lib/MAX86141/src/MAX86141.h>) / [MAX86141.cpp](<../lib/MAX86141/src/MAX86141.cpp>)；本地改动记录见 [PATCHES](<../lib/MAX86141/PATCHES.md>)，MIT [许可证](<../lib/MAX86141/LICENSE>) 保持不变。

### `Status beginOnSharedBus(bool resetDevice = true)`

此入口执行 SPI 时钟合法性检查、MAX86141 ID 检查（`0x25`）和可选软复位；默认复位超时仍为原驱动的 10ms。需要另一超时的应用可先传 `false`，再显式检查 `softReset(timeoutMs)`。

它**不调用 `SPI.begin()`、`SPI.end()` 或 `pinMode()`**，不改变其他器件 CS、电源或引脚复用。调用者必须先完成：

1. 确认电源状态与 MAX 实际供电允许通信；这不是该 API 的职责。
2. CS10/17 均配置为 OUTPUT/HIGH；MAX 对象使用正确的 CS17。
3. 由同一个 owner 初始化 `SPIClass`，指定 SCLK12、MISO13、MOSI11。
4. 对整个 API 调用和后续 SPI 操作串行化，所有其他 CS 保持高；不要从 DRDY ISR 里调用。

API 只在 MAX 事务内拉低自己的 CS，并以 MODE0、MSB first、构造函数指定的频率传输。共享 API 的失败重探测会撤销先前的 `initialized()` 成功状态，防止身份错误后继续读写。

原 `begin(bool)` 保持原行为：配置本器件 CS、调用无参数 `SPI.begin()`，再执行原有 ID/可选复位流程；现有单器件固件不用改调用点。

### `Status readFIFOLimited(FifoItem *items, size_t capacity, FifoReadResult &result)`

这是**一次有界服务**，不是自动清空所有 backlog：

- 前提是驱动已经初始化；否则返回 `NotInitialized`。
- `items` 必须非空，`capacity` 必须为 **1..128 个 FIFO 词**，即使 FIFO 为空也一样。非法参数返回 `InvalidArgument`，不访问 SPI。
- 读取一次 overflow/count，然后只读 `min(available, capacity)` 词，至多一个 FIFO burst；剩余数据留在芯片 FIFO。
- `result.available` 是本次计数快照；`result.read` 是实际读取词数；`result.overflowCount` 是低7位溢出计数。三个字段在每次调用入口清零。
- snapshot 为空时，`Ok`、`available=read=0`，不会发空 FIFO burst；仍会读取两个计数寄存器。
- 有溢出时返回 `FifoOverflow`，`read=0`，`available=128`（沿用旧 API 的溢出报告约定），不消费 FIFO。
- 无溢出但计数大于128时返回 `FifoCountInvalid`，不消费 FIFO。
- 一个词仍是原来的 tag（5位）及无符号19位值；API 不过滤 Timestamp/InvalidData 等标签，应用必须验证自己的预期标签序列。

计数/溢出来自两个依次读取的寄存器，不是与 ADC 采样同时锁存的时间戳；应用必须持续检查后续 loss/计数证据，不能将一次 `Ok` 宣称为整段采集无丢失。

**原 `readFIFO()` 保持全有或全无：** backlog 大于 capacity 时仍返回 `BufferTooSmall`，不会偷偷变成分批读取；旧的空 FIFO/null/零容量行为也保持不变。需要限量服务的联合 target 必须显式调用新方法。

以下仅演示调用契约，**不是可直接烧录的完整固件/上电流程**：

```cpp
SPIClass sensorBus(FSPI);
MAX86141 ppg(17, sensorBus, 1000000UL);
MAX86141FifoItem batch[12];

// Once, after board-specific safety/power preparation and both CS GPIOs HIGH:
sensorBus.begin(12, 13, 11, -1);
MAX86141Status status = ppg.beginOnSharedBus(false);
// Check status, reset/configure with readback and a bounded state machine.

// At a scheduler-approved point, while the ECG CS stays HIGH:
MAX86141FifoReadResult result;
status = ppg.readFIFOLimited(batch, 12, result);
// Check status first; consume only [0, result.read), preserving tag/frame order.
// Do not loop until FIFO empty here; return control to the ECG deadline owner.
```

1MHz 下，12词 burst 为 `2+3*12=38` 字节，加两个3字节计数读取，线速占用约352µs；这是**线速计算，不是任务最坏耗时保证**。仍需测 MCU/调度开销、SPI mode 切换、DRDY延迟和输出队列背压。不要在有界调用外重新套一个无界 drain 循环。

## 联合首版的采样和安全边界

建议先采用普通、低电流配置，不启用 dual-current/HDR：

- 双 PD，25sps，AVG1，117.3µs 积分，12µs LED settling；low-power、ALC开、offset关、CDM，burst/timestamp关。
- 显式将六路电流/pilot先清零，FIFO rollover关。不要直接依赖 `Configuration()` 的默认两槽和 rollover=true。
- 首先仅一个物理 LED、单槽、31mA档/PA8（约0.973mA名义峰值，不是实际31mA）；通过离体台架后再扩三槽 LED1/2/3，各 PA8。
- 单槽标签 `01,07`；三槽 `01,07,02,08,03,09`。三波长是顺序曝光，不是同一时刻测三种光。
- FIFO flush 不保证 LED 序列重新从首槽开始。应用需有界丢弃有序前缀，再在正确标签边界开始组帧；批次间允许一帧跨多个 read，但不能丢弃或重排原始词。

MAX 板 1V8 来自 VLED 上的 ME6211，因此只开 NIRS_3V3D 不代表 MAX 已供电。完整后端应保留受控上电、shutdown读回、5V先关/3V3D后关、FAULT、超时及 USB/输出失败保护；电源 EN 读回或 FAULT 高不等于板端电压合格，也不等于已确认 LED 关闭。

传感器端 MAX INT#、GPIO1/GPIO2 都未连到连接器。故 **GPIO18 不是可用的 MAX DRDY，U12.11 的 SYNC_OUT 也没有接入 MAX GPIO**。不要开启假中断或把 GPIO47 当作现板 PPG 同步采样输入。

当前旧协议每行 `elapsed_ms` 是 FIFO读取/输出附近的 `millis()`，不是逐样本采样时刻。联合应用可用同一单调µs时钟记录 ECG DRDY ISR 时间及 PPG burst 开始/结束和帧序号，但必须标清 PPG 为读取/估算时间；内部时钟漂移、槽间曝光差和约40ms的25sps帧间隔仍然存在。不能声称硬同步、无漂移或已满足脉搏传播时间测量。

先在离体光学夹具与 ECG 信号源上分别验证，再联合长窗检查：两个CS互斥、无 FIFO overflow/标签错误/DRDY丢失、队列有界、全部故障和停止路径正确关电。软件测试和构建不证明电气隔离、人体接触/光学安全或生理信号质量；未完成专门安全评估前不要接人体。

## 测试与构建（不上传）

在本仓库根目录：

```sh
python3 -m unittest discover -s tests -p 'test_driver_shared_boundary.py' -v
python3 -m unittest discover -s tests -p 'test_*.py' -v
python3 -m unittest discover -s host/tests -p 'test_*.py' -v
pio test -e native
pio run -e max86141_test
```

若 `pio` 未在 PATH，使用本机已安装的 PlatformIO Core 可执行文件；项目固定平台版本见 [PlatformIO配置](<../platformio.ini>)。完整 Python firmware suite 的旧 PowerShell helper 集成测试需要 `pwsh`/Windows PowerShell；没有该依赖会失败，不能把这六项报告为通过。

新增 [driver边界测试](<../tests/test_driver_shared_boundary.py>) 编译实际库源码及独立 [Arduino](<../tests/driver_fakes/Arduino.h>)/[SPI](<../tests/driver_fakes/SPI.h>) mocks，检查 SPI生命周期、引脚绑定、每次事务MODE/时钟/CS/字节，以及限量1/12/128、超限backlog、空FIFO、非法容量/null、溢出/非法计数和旧API兼容性。现有 CI 的全量 discovery 自动收集它，不需要改变旧固件 source filter。

这些 mock 不模拟真实 U8、隔离器、电源、ADC 时钟或实时调度。`max86141_test` 构建仅验证旧默认 target 没有因库扩展退化，**并非允许将它部署到新主板**。
