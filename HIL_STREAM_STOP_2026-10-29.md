# 2026-10-29 C8采集中断原因诊断

> 2026-10-30后续：单次USB false过度敏感已在本地应用改为100ms确认，三轮独立60秒采集完成；后两轮各恢复一次短false。当前板内应用已不是下文的416ACF版本。详见[USB恢复实机记录](HIL_USB_RECOVERY_2026-10-30.md)。以下原结论和固件状态均为2026-10-29历史快照。

日期和主机时间均按Asia/Shanghai。目标是U12连接的C8/MAX板，USB303A:1001、序列号80:45:6B:2C:1B:C8；另一块80/ECG未操作。原先60秒采集仅收到658/658、末elapsed26323ms，未取得完成行，尚不能仅凭旧日志定位触发原因。

## 结论

已在诊断版两次复现同类断流，并锁存相同直接触发：普通stream路径观察到一次`bool(Serial)==false`，上一轮观察为true，随后执行`outputFailure()`静默shutdown及依序关两轨。两次分别发生于采集elapsed27259ms、4593ms，不是固定26秒软件期限。

两次首因均`usb_observed_false`、`site=loop`、`cmd=stream`，而非输出容量拒绝、器件ID失败或已观察到的NIRS_FAULT。触发时`output_failed=0`、`fault=0`、`overflow=0`、`invalid=0`、`acquisition_error=0`。raw字节、文本CSV和设备tx_accepted计数一致，未发现已被设备接受的CSV行在宿主拆行/记录层丢失。

这是对新诊断版复现事件的直接证据。旧26.323秒事件当时没有锁存首因，不能事后把旧事件的唯一原因追溯确证。`bool(Serial)`为false也不等于物理USB线已经拔出；更上游是连接/驱动变化、底层USB/SOF判定或短时状态变化，尚未区分。

当前只完成原因取证，未实施USB判断去抖、忽略断连、增加超时或绕过保护的修复。下一步应针对USB存活判据验证安全处理，不优先返修MAX/TXU。

## 源码与安全边界

- 在独立目录恢复GitHub提交8ccd849的完整54文件快照，逐Git blob SHA核验。Git HTTPS证书失败后没有禁用TLS验证；源码通过已认证GitHub API取回，旧目录未被覆盖。`outputs/source_snapshot.json`保留来源校验。
- 只增加RAM首因/终止事件锁存和状态诊断，不更改USB/FAULT/输出保护、SPI/CS、正常供电shutdown读回或关电顺序，不增加LED电流。
- 首个失败事件在清理前保留，跨status/stop/console.resume不丢失，仅显式新probe清新run；正常完成另记terminal，不能伪装故障。
- 捕获触发分支已采样的USB布尔值，不为取证重新调用bool(Serial)。`usb_observed_false`不等于证明USB线被拔；`available=0`也不等于已证明TX缓冲满，可能涉及底层取锁/连接实现。
- 输出计数是write API接受的行，不是主机已收到的行。读FIFO的PPG计数在输出前递增，可能比主机已收到数据多。

## 软件验证

- 原始快照基线：Python26/26、native77/77、ESP32构建成功。
- 新锁存测试先RED，后6/6及全native83/83通过。
- 独立源代码审查发现两处Important：电源故障打印可能抢先触发输出失败锁存；idle故障关电可能漏记terminal。一次修复加入电源观察边界RAM回调及failure+terminal记录。
- 编译真实NirsPower实现、仅替代Arduino/Wire外部边界的回归先后复现exit1首因错分和exit2终止事件缺失，修复后GREEN。最终Python27/27、native83/83、ESP32构建成功。
- 现有静态契约针对缓存原始available值做兼容维护，仍要求单次容量查询及原拒绝阈值；不把静态检查冒充完整输出链路运行测试。
- 非阻断限制：同时存在failure和terminal时，status打印failure详细快照及terminal种类；terminal完整副本仍在RAM，暂未单独输出其全部字段。执行决策和延期项见`outputs/diagnostic_ledger.md`。

## 应用区部署与回读

- 23:07先stop/status确认两路OFF；仅回读app0@0x10000的317632字节，原应用SHA256=`762291E9CEFDECA387294D6C44BF4450A29DFC9EE3E5235F11F09ED1F0EEF7BF`，匹配此前已确认修复版。
- 原应用备份只留本机`outputs/pre_diagnostic_app0_762291e9.bin`。
- 诊断应用321568字节，SHA256=`416ACF3BE2ED975FAD9E9B8EB37FB887A3D8040E45126E4848AA86C73E4CF1FB`；只写0x10000应用范围，写入工具校验后再次完整回读相同范围并SHA256一致。
- 未覆盖bootloader、分区表、NVS，未整片擦除或修改eFuse。这是本地诊断应用，不是GitHub已发布固件或原版本重新验证；当前板内已不再是旧762291应用。

## 宿主取证

本轮保留持续读取、跨read尾段拼接及既有逐行文本记录；另外在解析前保存raw字节与单调时间/偏移，记录read耗时、读取间隔、日志写入耗时、in_waiting峰值及残余尾段。宿主程序原文为`outputs/host_diagnostic_capture.py`，只允许2或60秒，始终执行stop/status及关闭串口。原始捕获和二进制只留本机，不随报告上传。

### 2秒冒烟测试

- 日志`outputs/stream-diagnostic-261029-231610.log`及同名前缀`.raw.bin/.raw.jsonl/.host.json`。
- probe三读25、复位/配置PASS；新run1诊断failure=none，fresh status ON/ON无FAULT；2秒50/50、issues0，terminal=stream_complete，tx_accepted=100。
- 23:16:18.047最终OFF、off_verified=yes、fault_latched=no，进程exit0。后续stop没有覆盖先前正常终止事件。
- 初始run0中发现cmd=boot时的checked_output/capacity：available67、requested115；新probe后run1已清除。该启动事件不能当作60秒采集中断的证据。

### 60秒复现

| 轮次/日志前缀 | 已收PPG1/PPG2 | 设备事件elapsed | 设备uptime | tx_accepted | 直接触发 | 最终OFF主机时刻 |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| `stream-diagnostic-261029-231634` | 681/681 | 27259ms | 49297ms | 1362 | usb_observed_false | 23:17:45.965 |
| `stream-diagnostic-261029-232036` | 114/114 | 4593ms | 180661ms | 228 | usb_observed_false | 23:21:47.881 |

- 两轮均在新probe后确认run1 failure=none、ON/ON健康，再发stream3 60。均没有capture完成行，宿主66秒等待完成确认超时，程序exit1；这不是完整60秒或稳定性PASS。
- 超时后先读取status再发送stop：此时两路均已OFF、runner已power removed，首因仍为采集中`usb=0 previous_usb=1`。随后显式stop/status不会覆盖同一首因快照，最终均off_verified=yes、fault_latched=no，串口进程退出。
- 首轮raw为36184字节、1439非空串口行，CSV1362；次轮raw为9807字节、305非空串口行，CSV228。原始字节解码与去时间前缀文本逐行完全一致，raw分块偏移覆盖完整，host byte/chunk计数一致，尾段均0。
- 首轮最后CSV elapsed27243ms，首因发生于27259ms；次轮最后CSV elapsed4563ms，首因发生于4593ms。事件uptime/elapsed是MCU锁存值，不是约66秒后主机收到诊断文字的时间。
- 独立审计在CSV接收段未发现大于100ms的正字节块间隔；首轮最大约49.73ms、次轮约49.89ms，pending峰值46/44。该描述不能排除所有底层USB/驱动调度变化，也不把全局包含空闲读取的max_read_ms当作宿主停顿根因。
- 设备快照中的digital/led=1是关电前的缓存状态，fresh status的OFF才是后续控制状态；均不是新模拟电压测量。未看到的后续FIFO部分不能用首因时的overflow=0外推为完整60秒无溢出。
- run0 cmd=boot的checked_output容量事件另存，与这两次run1采集的USB false首因严格分开。

### 可核验的原始日志哈希

所有原始文件仅在本机`outputs`，不上传串口日志/原始采集或应用备份。

| 记录 | SHA256 |
| --- | --- |
| 2秒文本log | `59A1195A747EC6DACF2457C6C332D5A4B885B37BF209D050F60C423A46881508` |
| 2秒raw.bin | `8E946A93C9E461E63E4B0696A0CDC11304C21FF45C4521F50E85DFCB6130EB58` |
| 60秒首轮文本log | `BF1743477AB2A065EFA4FD4B9A0A2536C1C05A85B380A39DC4C92CFCD501D815` |
| 60秒首轮raw.bin | `A8C0D829000D78F0D70980617157B73F0F441366FC765F6998CD90350F440BCB` |
| 60秒次轮文本log | `1E5234CE8CE6EED9C4AC31A12DA8A35337D545D2714632AEE9786C26F45F96A9` |
| 60秒次轮raw.bin | `8840D56FFCB5FB4C1D8247F9AAD5455C5F9B9E88136635EB830A8771F1B3A8F9` |

## 最终状态与后续

23:21:47.881最后确认两路OFF、off_verified=yes、fault_latched=no；所有串口进程均已退出。当前板内为上述416ACF诊断应用，原762291应用备份可用于有意恢复，不要误刷旧9B46版本。RAM锁存在新probe、设备重启或掉电时清除，不承诺跨重启保存。

本轮没有Git提交、推送或发布Release；远端8ccd849仍是先前文档同步及原修复版代码，不能将其当作已包含本地诊断改动。后续若同步，应只传诊断源码、测试与报告，继续排除outputs、raw/log、备份、NVS和二进制。

已定位直接触发，但USB布尔值变false的上游根因及生产修复仍未完成；光学定量精度、温度有效性和长期稳定性也未因此获得合格结论。
