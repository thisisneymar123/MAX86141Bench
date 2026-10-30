# 2026-10-30 C8/MAX86141 USB瞬时状态恢复验证

时间按Asia/Shanghai。目标是U12上的MAX板，USB 303A:1001，序列号/MAC `80:45:6B:2C:1B:C8`。未操作尾号1B:80的ECG板。

## 结论

前一版在普通stream主循环中只要一次`bool(Serial)==false`就静默关电；诊断版已两次复现这一直接软件触发，但不能由此证明物理USB拔出或确定SDK上游根因。现仅对普通异步stream的USB状态加100ms连续异常确认：确认前暂停FIFO读取、串口输出和命令处理，短暂恢复后继续原采集；确认异常或跨原采集截止则依原顺序静默关电，不把不完整窗口报为PASS。

新版实机2秒冒烟一次、独立60秒窗口三次，均取得正式`PASS capture`、`issues=0x0000`、同run `failure=none/terminal=stream_complete`及最终两轨`OFF/off_verified=yes`。后两次60秒stream会话分别记录1次短USB异常，软件观察时长2ms、3ms，恢复后完成，不再因一次false退出。诊断未记录短异常绝对时刻，不能细分发生在250ms稳定期还是60秒有效采集段，也不能称100ms阈值的真实持续断线情形已实机测试。

三次60秒各路都是1499点，比名义25sps×60s的1500少1点。全部原始字节、持久化日志、设备计数闭合，且未报FIFO溢出、错误标签或采集错误；这不是已接收CSV漏行的证据。按本次明确采用的**每路名义点数允许±1点**的窗口样本数准则，三轮采样率判定通过（偏差1/1500，约0.067%）。`nominal_count_match`仍为false，记录精确点数不符；本判定不是对MAX内部采样时钟精度、长期稳定性或其他窗口时长的证明。当前`pollStream()`按主控的60秒截止，并在截止时最后读一次FIFO，不是“必须凑满1500点才结束”；不延长采集或重复CSV凑数。

## 改动与边界

- `include/stream_usb_guard.h`复用现有`MeasurementUsbGuard::CONFIRM_MS=100`；未改SDK、MAX配置、LED电流、SPI/CS或电源时序。
- `src/main.cpp`在pending期间不向USB写CSV、状态或摘要，也不读取FIFO；仍做quiet电源/FAULT检查，保留输出写失败、FIFO溢出/标签异常、CS与关电读回、stop及提示超时等硬保护。
- 短恢复不清FIFO、不重置两路计数/标签顺序、不重启计时。旧采集失败锁存后，重连仅可用`probe/status/stop/help`，必须显式新probe才能重新上电执行有源命令。
- 若pending跨原60秒截止，即使紧接着恢复也记`capture_incomplete`并关电，不把超窗数据补成PASS。
- 同步probe内的`passiveRailHealth()`仍直接检查原始USB布尔值，一次false可能导致probe中止。本次修复范围不是所有流程的通用USB容错；100ms为软件判定门槛，不是硬实时关电保证。
- 旧应用启动时run0仍可能记录`checked_output/capacity`（例如available=67、requested=115）；每次新probe的run1会清除此历史事件。该启动事件不等于stream发生输出失败，本次三个60秒run1均`output_failed=0`。

## 软件与部署

- 来源是已核对GitHub提交`8ccd8496a3560eb4db642756d5a4a9f66a360ca6`的本地完整快照，目录`C:\Users\Stark\Desktop\MAX86141Bench-diagnostics`，不是Git checkout；旧`Desktop\max86141`的源码不是本轮烧录来源。
- 独立审查发现并修正两处集成问题：确认断连后有源命令白名单、在截止后恢复时不能抹去前一轮pending。新增回归先RED后GREEN；本次加入±1点判定边界测试后，最终Python47/47、native93/93、ESP32构建SUCCESS。
- 刷机前先stop/status确认两轨OFF，仅从C8的app0@`0x10000`回读321568字节。备份`outputs/pre_usb_guard_app0_416acf_20261030.bin`与板内旧应用SHA256一致：`416ACF3BE2ED975FAD9E9B8EB37FB887A3D8040E45126E4848AA86C73E4CF1FB`。
- 新应用322528字节，`outputs/usb_recovery_app0_20261030.bin`，SHA256=`B2A8F9AEC3FBDC62025F5077CC490EBB6D4A9A3BAE889775E69ACCBE35B87C08`；仅刷app0，写入校验且再次回读相同322528字节，SHA256一致。未动bootloader、分区表、NVS或eFuse。
- 同步目标为现有GitHub PR #1的`codex/prepower-shutdown`分支；二进制应用、原始日志和备份不上传。实际提交状态以PR分支记录为准。

## 实机数据

每轮均新probe，三读PART_ID=`0x25`，两轨ON且FAULT#清；LED3按用户映射850nm，PA=`0x08`保持原设置。以下为独立窗口，不是连续180秒不停机测试。

| 日志前缀 | 时长 | PPG1/PPG2 | 完成elapsed | 短USB次数/最长 | 点数判定/最终关电 |
| --- | ---: | ---: | ---: | ---: | --- |
| `usb-recovery-261030-004102` | 2s | 50/50 | 2003ms | 0/0ms | PASS, OFF verified |
| `usb-recovery-261030-004117` | 60s | 1499/1499 | 60003ms | 0/0ms | ±1通过, OFF verified |
| `usb-recovery-261030-004239` | 60s | 1499/1499 | 60003ms | 1/2ms | ±1通过, OFF verified |
| `usb-recovery-261030-101146` | 60s | 1499/1499 | 60003ms | 1/3ms | ±1通过, OFF verified |

各前缀在`outputs/`下对应`.log/.raw.bin/.raw.jsonl/.host.json`。独立离线审计：raw按LF严格解码逐行等于落盘`.log`去时间前缀；JSONL偏移、总字节/块数和host记录闭合；raw末尾LF且tail=0。四轮CSV行数分别100/2998/2998/2998，与`PASS capture`计数和`DIAG tx_accepted`一致。三次60秒均`fault=overflow=invalid=acquisition_error=0`。最后一次10:12:52.051确认两轨OFF、off_verified=yes、fault_latched=no，宿主串口进程已退出。

## 未解决项

- `bool(Serial)`为什么偶发false：当前只能证明应用曾对单个false过度敏感，不能证明SDK SOF、USB硬件、驱动或主机的根因。未更改全局SDK。
- 三轮60秒按±1点窗口准则通过；精确采样时钟/长期稳定性仍未测，不能把这一窗口级判定推广成整板性能验收。
- 本轮仅为LED3的数字链路/USB持续性验证，不重做660/770nm光学条件、LED-off暗基线、实际LED电流或生理测量合格性。

## 先前暗基线漂移状态

2026-10-29衣物紧贴光学窗、LED仍开启的D1到D2读数，PPG1分别变化+4.82%（660nm）、-32.72%（770nm）、-75.15%（850nm）。这些是遮挡条件下的光学基线变化，**不是真正LED-off暗电流**，贴合衣物还可能改变反射/散射光路。随后固定非接触罩下两次850nm短重复，PPG1均值2782.14与2782.16，短时接近；仅两次2秒窗不能证明长期漂移消失。此次USB复测没有受控遮光或LED-off对照，因此无法判断原变化是否仍存在，也无法称已修复。需在固定几何/照明/供电条件下做长时重复，且最好加入LED-off对照；现有命令尚不支持LED-off采集。
