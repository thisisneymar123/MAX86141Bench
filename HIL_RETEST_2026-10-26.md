# 2026-10-26 本机调试记录

日期按 Asia/Shanghai。用户已取消另一台电脑交接，继续在本机调试。

## 已取得的证据

- 本次 USB 为 COM5，VID:PID=303A:1001，MAC `80:45:6B:2C:1B:C8`；不是 10-25 的 COM6/末尾 80。端口仍应每次枚举。
- 传感器拔下、仅在线束自由端桥接电气 pin7/MOSI 和 pin8/MISO 后，`cable` 连续两次得到 `MOSI=0x59 MISO=0x59 PASS`。只支持本次主控与线束的低速回环，不代表传感器 PASS。日志：`logs/device-monitor-261026-201743.log`。
- 用户已拆除桥接并恢复传感器到 U12。随后正常 `probe` 仍三次 ID=00；SPI 弱上拉读 FF、弱下拉读 00。日志：`logs/device-monitor-261026-203213.log`。
- 用户在 `rails 60` 有效窗口内报告 U12 接口第1脚对 GND 为 **5 V**。此前 OFF 状态的 0 V 不能作为供电故障证据。日志：`logs/device-monitor-261026-211758.log`；电压来自用户万用表报告，不是固件 ADC。
- 用户在下一次有效窗口内报告传感器 C11/ME1 VOUT 对 GND 为 **1.8 V**，并表示其余电源正常。没有另行记录 TXU 焊盘级 VCCA/VCCB/OE 的具体读数。日志：`logs/device-monitor-261026-213151.log`。
- 用户按断电测量步骤报告传感器接口 U1.8 到 TXU1.5/A4Y 为 **0 ohm**。该阻值也是用户报告，不是软件测量。
- 用户要求暂按焊接和连线正确处理，将进一步硬件复查放到最后。此为排查优先级，不等同于已经获得所有焊盘级电气证据。

## 软件交叉核对

核对 vendored driver、Arduino 2.0.17 SPI 实现和 [ADI Rev5 手册](https://www.analog.com/media/en/technical-documentation/data-sheets/MAX86140-MAX86141.pdf)：

- ID 寄存器地址 FF，MAX86141 期望值 25；读帧为地址、读命令、数据阶段，MSB first，CS 全程保持低。
- FF 和 80 的读命令 bit7 都为 1，其余位不影响读操作，所以原来的 FF/80 对照不能视作两个不同协议。
- shutdown 状态保留寄存器访问；正常代码先识别后软复位，没有发现用错 ID 地址或复位顺序导致初始全零的证据。
- `spi_(FSPI)` 与 driver 按引用绑定，`begin(12,13,11,17)` 引脚参数顺序正确。S3 的 FSPI 为 SPI2，不是 Flash/PSRAM 的 SPI0/1。driver 后续无参 begin 不覆盖已初始化的自定义引脚。

## 新增诊断与实际结果

`rails [seconds]`：默认30秒，范围1-60秒。复用现有 TCA/FAULT/输出读回保护，P03 后 P02 开启，关电 P02 后 P03。只保持供电，不初始化 SPI，不配置 MAX/LED。窗口开始于使能之前，各使能阶段检查期限。stop、错误命令、重复启动、USB丢失、FAULT/I2C错误和输出回压均进入现有关电流程；期限为协作式软件期限，不是独立硬件切断。

`idcheck`：必须从传输和电源均 OFF 的状态开始；活动状态拒绝执行，先 stop 再重试。使用5秒保护窗口，通过独立 GPIO 核心只发送 `FF FF 00`，不调用 SPIClass、不写 MAX 寄存器、不配置 LED。MODE0/MODE3、半周期10/100us、无偏置/弱上拉/弱下拉，每组3次。每帧前后检查健康，CS留20us保护时间；结束恢复输入/无弱拉并关电。诊断不会设置完整 probe 成功状态。

最终日志 `logs/device-monitor-261026-221700.log`：

| 偏置 | 两种模式、两档半周期、两轮结果 |
| --- | --- |
| none | 全部 rx=00,00,00，part=00 |
| up | 全部 rx=FF,FF,FF，part=FF |
| down | 全部 rx=00,00,00，part=00 |

共 **72 行实际 GPIO 读取**，预期 ID25 次数为0；每轮 `readable_groups=0/12`。因此不支持将原故障简单归因于现有 SPI 库、硬件 SPI 外设、单一时钟模式或过快时钟。仍未观察到有效外部 MISO 响应；不能据此唯一定位器件或宣告 MAX 损坏。

首轮新诊断在串口报告阶段触发输出保护，未产生 GPIO 数据行（`logs/device-monitor-261026-221335.log`）；调整为在 OFF 状态先报告测试名称，并在阶段间让 USB 缓冲区排空2ms后，完整重跑两轮。没有取消或绕过回压保护，也没有把首轮当成完成测试。

最终 stop/status 显示 `3V3D=OFF 5V=OFF off_verified=yes fault_latched=no`，监控已退出。未做 FIFO/LED/光学测试，无整板 PASS。

## 构建与复现

- Python contract：24/24；native：57/57，含命令、期限和独立 GPIO 帧测试。新增命令与 GPIO 核心均先取得缺失功能的 RED，再取得 GREEN。
- ESP32-S3 构建/烧录成功，esptool 校验通过。RAM 21056 bytes，程序316129 bytes，firmware.bin 316496 bytes。
- firmware SHA256：`9E0D82F27F464319F61798E4547F26E688BF7F6FBC166729C963693CCDF01D88`。
- 最终 GPIO 日志 SHA256：`80C6D43BC3B1DE9DDAA689A08B3903F30D9AB8802A851F2167DAD5992A11064A`。
- 电源控制软件检查不能替代板端电压、动态波形或芯片功能测量。下一步如继续缩小范围，应检查 TXU 通道实际使能及转换功能，而不是无依据更改 SPI 参数或直接返修焊接。
