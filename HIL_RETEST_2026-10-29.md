# 2026-10-29 C8修复、烧录及实机验证

日期按Asia/Shanghai。本文件区分用户报告、实际串口结果、软件验证和未执行项目。

## 晚间测试补充

详细数据、方法限制和日志SHA256见[本日晚间光学及中断记录](OPTICAL_SESSION_2026-10-29.md)。下文修复/烧录及三轮probe记录属于同日更早时点，不是晚间重新烧录或CI重跑。

- 晚间只读回读应用哈希确认修复版，未修改/烧录固件。三波长D1/R/D2九次独立stream均两路50/50、issues=0，六项双通道差异均达到同版本离线响应门槛，不是原生test SUMMARY PASS。
- 用户确认D1/D2使用衣物紧贴LED/PD窗口，LED仍开启；PPG1前后基线有漂移，缺少LED-off对照，不能把该遮挡条件当作严格暗电流，也不能只由差值分离LED激励贡献。
- 非接触固定罩下两次850nm短重复均成功。追加60秒连续采集仅1316条CSV，即658/658，最后elapsed26323ms；没有capture完成行，不能称完整60秒、无溢出已验证或长期稳定性PASS。
- 主机有时限等候超时后stop/status，22:12:10.684两路OFF、off_verified=yes、fault_latched=no，串口关闭。优先取得中止/USB/输出保护原因后复测，未认定MAX/TXU损坏。
- 本次仅同步文档；未上传原始串口日志、个人数据、flash/NVS或固件二进制。

## 硬件阶段

- 用户报告TXU已返修，随后在有效窗口报告TXU第4脚3.2V、第8脚1.8V，其他供电正常。
  这些是用户万用表读数，不是固件ADC测量；没有新增逐电源轨数值记录。
- 用户确认更换的是同型号MAX86141，且更换发生在后续FAULT之前。短路位置、
  返修细节和断电阻值未提供；后续用户报告短路已修复，不据此反推旧芯片本体损坏。
- 用户确认LED和PD已焊接完整、表笔/临时跳线已移开、正常U12接线恢复。
- 目标为USB303A:1001、序列号80:45:6B:2C:1B:C8。另一块末尾1B:80的ECG主板未操作。

## 返修后的通信变化

早期仍ID00；更换MAX后出现共用NIRS_FAULT，测试在读ID前停止，不能记为新MAX又读00。
用户报告修复短路后，一次probe获得三次0x25及复位/配置PASS。其后只读GPIO检查
覆盖MODE0/3、10/100us半周期、none/up/down，各3读，共36次全部0x25，12/12组有效。

## 重复probe的软件问题与修复

第一次识别成功后，vendor initialized_跨transport teardown保留。下一次probe在仅
3.3V开启、P02/5V尚未开启时调用beginTransport，MAX的1V8来自5V/ME1，此时不应
因缓存初始化状态而强制shutdown读回。本次稳定性第1轮因此中止，没有执行后续两轮或LED。

修复仅在beginTransport两处显式使用RequestOnly，原始写入且打印unverified，不访问
vendor寄存器读/读改写。所有正常供电后的默认shutdown读回、FAULT、CS、关电顺序不变。
未清除initialized_来全局绕过验证，未修改vendor驱动或温度代码。

## 软件与烧录证据

- 两项新回归先RED，再20/20便携契约PASS；native77/77 PASS；ESP32构建成功。
- 本机完整Python共26项，20通过，6项PowerShell helper测试因本机缺少PowerShell失败于setUp。
  不能写为本机26/26通过。GitHub Windows CI结果另行记录。
- 独立代码审查未发现阻断项；静态契约不能替代后续实机重复启动验证。
- 新应用317632字节，SHA256：
  `762291e9cefdeca387294d6c44bf4450a29dfc9ee3e5235f11f09ed1f0eef7bf`。
- 当前分区app0位于0x10000，大小6400K；旧应用回读与9B46构建产物完全一致。
- 烧录仅写app0应用范围，新应用完整回读哈希与构建产物一致，未整片擦除、修改eFuse
  或通过烧录命令覆盖bootloader、分区表和NVS。含私有NVS的备份只留本机。

## 修复后稳定性及FIFO

三轮probe/OFF全部通过，共9次PART_ID=0x25，每轮复位/配置通过，无FAULT，关电验证通过。
温度每轮均0.0000 C，仍不能据此认定温度转换有效。

| 项目 | PPG1样本 | PPG2样本 | 结果 |
| --- | ---: | ---: | --- |
| LED1/660nm，2秒FIFO | 50 | 50 | PASS capture，issues=0x0000 |
| LED2/770nm，2秒FIFO | 50 | 50 | PASS capture，issues=0x0000 |
| LED3/850nm，2秒FIFO | 50 | 50 | PASS capture，issues=0x0000 |

使用原有PA0x08、31mA量程，约0.97mA名义电流，未测实际电流。标签按0x01/0x07交替。
第一次连续stream的第二个命令被自动关电后的ready门拒绝，未采集LED2；之后为每个LED
重新probe再stream，才得到上表结果。stream不更新主流程fifoPerformed，故历史SUMMARY
可能仍显示FIFO=NOT_PERFORMED；上表依据实际capture行及CSV计数，不宣称光学PASS。

## 日志与边界

原始日志保留本机outputs，不上传个人采集或串口日志。审计文件名：

- MAX_C8_stability_20261029_fixed.log
- MAX_C8_fifo_20261029_fixed.log
- MAX_C8_fifo_20261029_fixed_led2_led3.log

本节是同日早期记录，当时完整D1/R/D2、温度有效性和长时间稳定性尚未验证；
晚间已执行有方法限制的独立D1/R/D2，连续60秒尝试未完成，详见本页顶部补充。
温度转换有效性和长期稳定性仍未验证。
最终两路使能OFF、off_verified=yes、fault_latched=no，监视器关闭；这不是模拟电压测量。
