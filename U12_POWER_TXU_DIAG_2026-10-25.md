# U12 电源与 TXU0304 定向诊断

日期：2026-10-25，Asia/Shanghai。目标：区分 U12 电源控制、传感器 3V3 路径、TXU 输出与 MISO 断路，而不是重复修改 SPI 模式或强行点灯。

## 结论

**当前 0x00 不应视为 MAX86141 的有效响应。MISO 在 SPI 读事务中随 ESP32 内部弱拉改变：弱上拉读 0xFF，弱下拉读 0x00。** 这确认 SPI 接收器能采样 GPIO13，但没有收到足以覆盖弱拉的外部输出。

被动 CS 对照支持 P03 控制的 3V3 已到达传感器 R1 上拉路径；不能据此确认准确电压、TXU 电源焊盘电压或 5V/1V8 正常。具体故障点仍有两类：

1. `U20 OUT -> U12.1 -> 传感器 VLED -> ME1 VIN/CE -> ME1 OUT/1V8 -> TXU VCCB` 供电路径，或 TXU VCCA/OE/器件状态异常。
2. `TXU A4Y(pin5) -> 传感器接口 pin8 -> 线束 -> U12.8 -> GPIO13` 输出回传路径未连通。

**尚未定位到某个具体器件或焊点，不能判定 MAX86141 损坏。** 用户确认没有其他外接 SPI 板，并表示相关部位焊接没有问题；本轮没有照片、万用表或示波器实测，不能把该反馈等同于电气连通性和电源电压证据。

## 电源链核对

两份网表与源码一致：

| 路径 | 控制 | 接收端 |
| --- | --- | --- |
| 5V_SYS -> U20 -> U12.1 | TCA9555 P02，高有效 | VLED；ME1 VIN/CE，ME1 输出 1V8 |
| 3V3_D -> U19 -> U12.3 | TCA9555 P03，高有效 | TXU VCCA/OE；R1=100k 上拉 CS |
| 共用 FAULT# | TCA9555 P13，低有效，10k 上拉 | 故障信号，不是 power-good |

[TI TPS2553/-1 手册](https://www.ti.com/lit/ds/symlink/tps2553-1.pdf)确认 TPS2553 高有效，`-1` 为锁存关断版本；FAULT 不能证明输出电压合规。[TI TXU0304 手册](https://www.ti.com/lit/ds/symlink/txu0304.pdf)说明任一供电缺失或 OE 低时输出可为高阻，正常供电使能时 MISO 输出不由 MAX 的 CS 自动三态。

网表没有 U12.1、U12.3 或 1V8 到 MCU/ADC 的电压反馈。没有新增安全测量连线，软件不能直接量出这三条电源轨。

## 新实测证据

设备：COM6，USB VID:PID=303A:1001，MAC `80:45:6B:2C:1B:80`。

原始日志：`logs/device-monitor-261025-204413.log`（两次被动电源对照）和 `logs/device-monitor-261025-205058.log`（加入事务中弱拉读取）。

| 阶段 | TCA IN / OUT | CS 被动读回 | MISO |
| --- | --- | --- | --- |
| P02/P03 都低，CS 弱下拉保持 5秒后释放 | FF00 / 03F3 | CS_float=0 | 弱上拉1、弱下拉0 |
| 仅 P03 高，ESP 未驱动 CS | FF08 / 03FB | CS_float=1 | 弱上拉1、弱下拉0 |
| P02/P03 都高 | FF0C / 03FF | ESP 驱动时保持高 | 弱上拉1、弱下拉0 |

三个阶段 CONFIG 都为 FCF3、POLARITY 都为 0000，P02/P03 为输出、P13 为正常极性输入。其他 TCA 通道保持原状态，未为排错乱改其他供电。

事务对照实际打印：

```text
PART_ID[1]=0x00
PART_ID[2]=0x00
PART_ID[3]=0x00
SPI_DIAG mode0_100k cmdFF=0x00 cmd80=0x00 CS=1 MISO=0 DRDY=0
SPI_BIAS up_pin=1 up_read=0xFF down_pin=0 down_read=0x00; inference_only
```

CS 只使用输入/弱下拉进行被动观察，未用 ESP 弱上拉经 R1 给传感器 3V3 反向供电。MISO 始终是输入，偏置结束均恢复 FLOATING。5秒观察仍不是放电电压测量，其他硬件版本的电容、泄漏或反向供电会影响结果。

## 下一项区分测试：线束回环

固件新增 `cable` 命令，但**尚未收到用户完成桥接的确认，未执行实物回环测试**。

准备：断开 USB；把传感器板从线束拔下，线束主控端保留在 U12；在线束自由端仅临时接通电气 pin7(MOSI) 与 pin8(MISO)。若不能明确针号，不能盲接，也不能桥接任何电源针。接好后再连接 USB。不要接着桥接线运行 `probe`、`test` 或 `stream`。

`cable` 会先确认两路使能 OFF，不启用电源，不启动 SPI/LED，GPIO11/13 始终为 INPUT。MOSI 以弱拉发送 0x59，MISO 每位先反向预充电再恢复悬空采样，减少邻线电容耦合假阳性。仅在准备正确的情况下，`MOSI=0x59 MISO=0x59` 才支持主控+线束这两根信号的低速连通；不证明电源、TXU 或传感器正常。

回环通过后，应把重点放到 5V/ME1/1V8/TXU 及传感器侧 MISO；回环未通过则先核实桥接，再检查线束和连接器。不能把“未接桥的预期失败”误判为硬件损坏。

## 固件与验证状态

- Python contract 24/24，native 39/39，ESP32-S3 构建成功。
- 本轮已安装 PlatformIO 宿主 MinGW 工具链，当前进程 PATH 使用 `C:\Users\Stark\.platformio\packages\toolchain-gccmingw32\bin`。首次错误指向 D盘路径导致找不到 gcc，纠正后通过；新增 `cable` 解析测试先失败，实施后通过。
- 当前构建 RAM 21048 bytes，程序 313533 bytes，firmware.bin 313904 bytes，已烧录 COM6，esptool 校验通过。
- 为保证回环准备安全，最新版本取消启动时自动 probe：启动只释放 SPI 引脚并请求两路使能 OFF；必须显式 `probe` 才请求传感器上电。
- 上述 205058 数据来自加入 cable 前的诊断版本。最终包含 cable 的版本仅做了构建/烧录和 OFF 状态验证，未冒充完成了回环 HIL。
- 最终日志 `logs/device-monitor-261025-210708.log` 确认两路使能 OFF、off_verified=yes、fault_latched=no；已 stop 并关闭监控。未启动 LED/FIFO/光学测试。

| 当前文件 | SHA-256 |
| --- | --- |
| `.pio/build/max86141_test/firmware.bin` | `6737EBF91491ED3F9C46C8D8E3B98DBB4C00FFD2C1A8B20B69B220B51593F3D3` |
| `logs/device-monitor-261025-205058.log` | `A75DD4D62BE8AA5F8897A88A09E3D7C3F7442967CDD478BBDAED17DECD0F1AAF` |
| `logs/device-monitor-261025-210708.log` | `9121FF9E1E81E2950DC512101F078280485DD7146092A0C5F6C75B379D348AE4` |
