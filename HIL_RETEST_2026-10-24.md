# MAX86141 接口修复后实测

日期：2026-10-24，Asia/Shanghai。结论：**芯片身份识别未通过，不能判定板子可用，也不能据此判定 MAX86141 损坏。**

## 本次操作

- 用户确认原线束反序，并报告接口已修复。
- 重新枚举到 COM5，USB VID:PID=303A:1001，序列号/MAC=80:45:6B:2C:1B:C8；COM3/4 是蓝牙端口，未使用。
- 当前 PlatformIO 位于 `D:\PlatformIO\penv\Scripts\pio.exe`。重新构建并烧录成功，esptool 校验通过。
- 接口修复后的原固件测试两次；加入有限时长、无点灯的 GPIO/MISO 诊断后再测试两次。
- 本轮未发送 `test`、`next` 或 `stream`，未进入 LED/FIFO/光学采集。

## 最新实测结果

最新原始日志：`logs/device-monitor-261024-180733.log`。早期复测日志：`logs/device-monitor-261024-175015.log`。

| 检查 | 观察结果 | 解释边界 |
| --- | --- | --- |
| TCA9555 | 唯一候选 0x20，寄存器及使能输入读回通过 | 不是 TPS 输出电压测量 |
| P03/P02 | 按 3V3D 后 5V 开启，FAULT# 未触发 | 不证明传感器板实际有 3.3V/5V/1.8V |
| CS/GPIO17 | 输入、输出、SPI 初始化后均为高 | 原反序导致的强拉低现象已消失 |
| SCLK/GPIO12、MOSI/GPIO11 | CS 保持高时，各自 LOW/HIGH/LOW 读回均为 010 | 只检查主控端数字电平，不证明信号到达 MAX |
| MISO/GPIO13，P03 ON/P02 OFF | 弱上拉=1，弱下拉=0 | 数字偏置观察，不是电压测量 |
| MISO/GPIO13，两路 ON | 仍为弱上拉=1，弱下拉=0 | 未观察到足以压过弱拉的输出驱动，优先查转换器供电/OE/MISO 路径 |
| 三次 PART_ID | 全为 0x00 | 未达到 MAX86141 所需的 0x25 |
| 100kHz mode0，读命令 FF/80 | 都为 0x00 | 降频未恢复通信 |
| stop 后状态 | 3V3D=OFF，5V=OFF，off_verified=yes，fault_latched=no | 确认的是使能管脚关闭，不是模拟电压归零 |

MISO 诊断始终保持 GPIO13 为输入，只短时改变内部弱拉；打印之前恢复无上/下拉。偏置结果从不作为 PASS 条件。P02 关闭后，1.8V 电容可能残留电荷，不能假定 P03-only 阶段转换器必然完全掉电。

## 新传感器网表核对

已读取 `Netlist_Schematic4_2026-10-24.enet`，不再缺少传感器板网表。

- 传感器 U1：1=VLED、3=3V3、4/5=GND、6=SCLK、7=MOSI、8=MISO、9=CS，与主控 U12 对应。
- TXU1 为 TXU0304RUTR；A1/A2/A3 到 B1Y/B2Y/B3Y 分别传输 SCLK/MOSI/CS，B4 到 A4Y 回传 MISO，方向匹配。VCCA=3V3、VCCB=1V8、OE=3V3。
- ME1 的 VIN/CE 都接 VLED，VOUT=1V8。MAX1 的 VDD_DIG/VDD_ANA 均接 1V8。因此 **MAX 的 1.8V 来自 P02/5V，并非 P03/3V3D**；当前固件在 P02 开启后等待 100ms 才读 ID。
- MAX1 INT# 和传感器连接器 pin10 均未连接；GPIO18 读零没有诊断意义，不应为此补线或改变测试结论。
- **需要核实的原理图遗漏：** PD_GND 网仅包含 MAX1.C5、PD1.1、PD2.1，网表没有到 GND 的连接器件或 net-tie。[ADI Rev5 第49页](https://www.analog.com/media/en/technical-documentation/data-sheets/MAX86140-MAX86141.pdf)要求 PD_GND 在 PCB 上与 GND 单点连接。需检查 PCB 是否已有实际铜连接，不能仅凭网表认定实物未连接，也不能把它认定为 ID 全零的原因。

TXU 引脚方向与掉电隔离特性依据：[TI TXU0304 数据手册](https://www.ti.com/lit/ds/symlink/txu0304.pdf)。

## 当前判断与下一步

软件测试无法测得 MAX 电源轨电压。MISO 上电后仍随弱拉变化，使 1.8V 缺失、TXU 供电/OE/焊接异常、MISO 线路断开成为优先检查项；尚不能定位到其中某一个器件，也不能排除其他硬件异常。不要继续修改 SPI 模式或绕过身份检查强行点灯。

用户当前没有万用表。下一步可先提供传感器板正反面清晰照片，重点包含修复后的 GH 接口、TXU1、ME1、MAX1 与周围焊点。进一步区分供电和信号通路，仍需要万用表/示波器/逻辑分析仪或受控连通性测试。当前已关电且关闭串口监控；停机状态测到零电压不能作为故障证据。

## 软件验证与产物

- Python contract：20/20 通过，包含新增 GPIO/MISO 诊断约束；这些是源码约束和脚本执行测试，不是模拟硬件的运行测试。
- ESP32-S3 构建成功：RAM 21048 bytes，程序 311509 bytes；firmware.bin 为 311872 bytes。
- 本轮未重跑 native suite：迁移后的环境未找到宿主 g++；此前 38/38 是历史结果，不作为本轮新鲜结果。
- 独立只读审查未发现新增诊断的烧录阻断问题。

| 文件 | SHA-256 |
| --- | --- |
| `.pio/build/max86141_test/firmware.bin` | `5A0EDEB839AED366980FA498546265DE7ED84E5271C4F60D8E0A6E983D3F5908` |
| `Netlist_Schematic4_2026-10-24.enet` | `0AEC7C266C9FBA0212590180823241D08C38D9A79FCA6D77E92C7DF4DCB1D9AB` |
| `logs/device-monitor-261024-180733.log` | `333669433630AE4804BDF9C716862B4883E4FC3A8E12F2947E519D5F8E8D9BB9` |
