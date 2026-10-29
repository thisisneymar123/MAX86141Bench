# 2026-10-28 TXU返修后MAX通信复测

日期和时间按Asia/Shanghai。用户报告“返修了TXU”，要求先重试MAX通信、随后再查电路；没有说明返修是重焊还是更换新器件，也没有提供返修后电压读数。对U12正常接线、表笔/跳线移开、USB准备问题回复“继续”。

## 设备与固件

- 重新枚举USB，目标为COM5、VID:PID=303A:1001、MAC/序列号80:45:6B:2C:1B:C8；没有使用COM3/COM4蓝牙端口。
- 首次串口实际运行ECG_LAB_V1，不是MAX测试固件。查询为idle、en3/en5=false；发送stop后收到POWER_OFF verified=1，再次status确认idle，退出监视器。日志：`logs/device-monitor-261028-164349.log`。
- 使用本工程 `tools/platformio.ps1 -Task Upload -Port COM5` 构建并上传MAX固件。构建成功，esptool核对同一MAC并校验各写入区哈希成功；仅常规应用/分区/引导区上传，没有整片擦除、eFuse或格式化。
- 源码未改动。RAM21104 bytes，程序317089 bytes，firmware.bin317456 bytes；SHA256仍为 `9B46361961EE3DE8E8BFE7138D862C966ED14BB18EE793C9E182B4649327CFFE`。
- 上传后重新枚举同一USB身份，串口status确认MAX工作流、两路OFF、off_verified=yes。没有把磁盘产物当作板内固件的唯一证据。

## 只读GPIO ID检查

16:50:46运行 `idcheck`，启动前为电源/传输OFF。

- TCA候选唯一且符合网表地址0x20；先确认安全OFF，再启P03/3V3D、P02/5V，FAULT未报告故障。这些是控制读回，不是实际电压测量。
- MODE0/3，半周期10/100us，MISO无偏置/弱上拉/弱下拉，每组3读，共36次。
- 无偏置12次全部00，弱上拉12次全部00，弱下拉12次全部00；0次读到25，`readable_groups=0/12`。
- 此命令不用SPIClass、不写MAX寄存器、不配置LED。结束释放GPIO并关电，status确认3V3D=OFF、5V=OFF、off_verified=yes、fault_latched=no。
- 记录为diagnostic_complete，elapsed_ms=513，requested_ms=5000。5秒是最大保护窗口，不是要求固定上电5秒；本次是诊断完成后主动关电，不是提前故障关电。

## 正常SPI驱动交叉检查

16:52:11运行一次 `probe`，先安全OFF和约5秒被动诊断，再启3V3D、初始化传输、启5V。

- 主控侧SCLK/MOSI=010，GPIO17/CS_MAIN读回HIGH；这只证明主控侧，不证明TXU1第8脚/CS_MAX为高。
- 仅3V3D时，MISO pullup=1、pulldown=0；两路都开后，MISO pullup=0、pulldown=0。
- `PART_ID[1..3]` 全为0x00，未满足三次0x25要求。
- 100kHz/MODE0诊断：cmdFF=0x00、cmd80=0x00；SPI_BIAS中up_pin=0、up_read=00、down_pin=0、down_read=00。
- probe失败并关电。probe传输初始化会请求shutdown，因此不能把整个probe称为零寄存器写入；本次未到达ID成功后的复位/温度检查，也没有LED配置、FIFO或光学测试。

## 结果与边界

**返修后通信仍未恢复，尚未读到0x25，整板未通过可用性验证。**

与10-27返修前有一项可观测变化：此前弱上拉会得到FF，本次在GPIO及正常SPI检查中，启用两路电源后弱上拉也仍为00。该变化说明MISO读数行为不同，不能据此宣布TXU全部正常、唯一认定MAX损坏或排除所有软件/接线因素。

通信复测阶段按用户指定顺序先做通信，没有先要求万用表量电路；截至16:54尚未取得返修后焊盘电压。后续17:55窗口已补CS读数，见末节；电源/OE及MISO焊盘电压仍未重测。10-27其他电压/阻值仍为返修前基线。

下一步由用户继续电路排查时，优先在受控rails窗口重新核对TXU1第4脚CS_MAIN与第8脚CS_MAX的静态转换，并核对返修后局部供电/OE；若CS转换恢复，再检查第7脚MISO_MAX到第5脚MISO_MAIN的路径。不自动开启万用表窗口，不短接绕过TXU，不向1.8V侧注入3.3V。

## 停机与证据

- 16:53:57发送stop；16:53:58 status确认 `3V3D=OFF 5V=OFF off_verified=yes fault_latched=no`，监视器退出，进程exit code 0。
- 原始MAX日志：`logs/device-monitor-261028-164949.log`。
- 该日志SHA256：`3CC6ED136311D000418C533922351C0F9DBA1C4F99E057E48E3FC933247CA89C`。
- 日志记录串口控制与诊断结果，不包含自动测量的模拟电压。
- 今天完成构建/上传/两种通信诊断；Python/native软件测试未重跑，不把10-27的24/77项结果写成今天新测试。

## 17:54之后：返修后CS静态复测

- 日志 `logs/device-monitor-261028-175403.log`。重新枚举同一C8主控并核实MAX/OFF后开启rails60，按用户要求重开一次；两轮分别在17:55:27和17:56:50以timeout/elapsed_ms=60000正常结束。
- 对第二轮17:55:50至17:56:50窗口，用户明确报告：黑笔固定已知GND，**TXU1第4脚=3.21V，第8脚=0V**。这是返修后的新读数，不是沿用10-27数据。
- 17:57:22 status确认两路OFF、off_verified=yes、fault_latched=no；监视器退出。日志SHA256为 `2504ED8A0F6750C5AC5DB315EF5D0887B2DC683F00B26A1354216BCCFEDAE4E5`。
- 用户表示准备再次更换/返修TXU，尚未确认已实施；已提醒物理拔掉USB及其他供电，不能将软件使能OFF当作返修时已彻底断电。没有再次自动上电。
- 随后用户询问TXU本体以外的原因。候选包括返修后VCCB/OE/VCCA/局部地未真正到封装、A3/B3Y焊盘开路或测点/封装映射不符，以及CS_MAX被MAX CSB上电异常负载或板上连接钳低。返修前OL不排除上电相关负载；SPI模式/时钟异常可影响ID，但不能解释无SPI活动时A3高、B3Y低。上述均为待区分的假设，不是已经证实的硬件故障。
