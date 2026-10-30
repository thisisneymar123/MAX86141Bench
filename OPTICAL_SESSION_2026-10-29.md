# 2026-10-29 C8分阶段光学验证

> 2026-10-30后续：当前板内已换成USB 100ms确认应用，三轮独立60秒数字采集均完成，其中两轮恢复短false；各路每轮1499点，按名义1500点允许±1点的窗口样本数准则通过，但精确采样时钟和完整光学验收未完成。详见[USB恢复记录](HIL_USB_RECOVERY_2026-10-30.md)。以下是2026-10-29历史状态。

日期/时间按Asia/Shanghai。用户要求先查看GitHub进度并继续测试，需人工操作时提醒。

## 23:21后续诊断更新

已在保留全部保护的诊断应用中两次复现同类中断，首因均为采集中`usb_observed_false`，分别elapsed27259ms/4593ms；随后进入outputFailure静默关电。两次设备tx_accepted与主机raw/文本CSV计数一致，均未看到FAULT、FIFO溢出或标签错误作为首因。该证据定位了新复现的直接软件触发，不等于证明物理USB线被拔，也不能追溯确证旧无诊断事件的唯一原因。

当时板内换为只加取证的诊断应用，app0回读SHA256=`416ACF3BE2ED975FAD9E9B8EB37FB887A3D8040E45126E4848AA86C73E4CF1FB`，原762291修复应用已备份；未改分区/NVS或放宽保护。23:21:47.881确认两路OFF、off_verified=yes、fault_latched=no，所有串口进程退出。完整源码在独立`MAX86141Bench-diagnostics`目录，旧`max86141`目录的9B46源码不能用于覆盖应用。

详见[采集中断诊断记录](HIL_STREAM_STOP_2026-10-29.md)。此节记录当时诊断改动尚未提交GitHub的历史阶段；当前USB修复及版本状态以前述2026-10-30报告为准。

## 本次结论

截至2026-10-29 22:12，主要流程9/9窗口、衣物贴合追加2窗、非接触罩追加2窗均已完成；另一次60秒连续采集未完成。最后软件确认两路OFF、off_verified=yes、fault_latched=no，所有串口进程已退出。原660nm轮A仅作历史探索记录，不混入主要九窗或追加对照。

- 三种波长分别取得D1/R/D2，每窗双PPG各50样本；主要9窗共900条CSV，标签、配对时间、范围、capture计数与issues均核验通过。每窗probe三读ID=0x25、复位/配置PASS。
- 按已核对同版本test_logic离线判据，660/770/850nm的两路均为RESPONSE_DETECTED，即三种LED选择条件下，白纸与衣物贴合两类条件的双通道差异均达到离线响应门槛。缺少LED-off对照，不能仅凭差值分离环境光与LED激励贡献；波长归属沿用用户提供的LED对应关系，未用光谱仪验证实际光谱。
- 不能宣称整板完全合格：PPG1前后暗基线仍有明显变化，660nm重测+4.82%、770nm -32.72%、850nm -75.15%。代码没有独立暗漂移阈值，因此既不抹去光学响应，也不自创firmware FAIL或断言PD损坏。
- 固定当前遮光追加两次850nm采集，PPG1均值2438.50/2438.74，差0.24；这两次短窗接近，不证明此前D1/D2条件等效、长期稳定性合格或漂移根因已找到。
- 本流程是独立stream窗口离线比较，不是原生test SUMMARY PASS；温度有效性、实际LED电流、长期稳定性、定量测量精度仍未验证。本次未烧录、未修改固件、未增加LED电流。
- 用户随后明确：D1/D2使用衣物紧贴LED/PD光学窗口。因此这些D标签仅表示LED开启时的衣物贴合遮挡条件，不是零光输入或电学暗电流基线。不能排除LED照射遮挡物后的反射/散射，不能把同一件衣物等同于完全相同的光路几何。已有均值、SD及数值响应不变，但解释范围需据此收紧。
- 用户确认非接触遮光罩已准备好、USB直连电脑；22:09已取得固定罩下两次850nm短重复，各两路50/50、issues=0并关电。PPG1 mean2782.14/2782.16，PPG2 mean483.66/483.44；罩下仍非零，不是严格暗电流。
- 追加60秒连续采集未完成：只收到658/658样本，最后elapsed=26323ms，之后没有采集完成行，主机66秒等候超时。22:12:10.684已显式stop/status确认两路OFF并关闭串口。不能报60秒稳定性PASS；优先补充中止/USB/输出保护诊断，不据此直接返修传感器。

| 波长 | PPG1反射减暗均值 | PPG2反射减暗均值 | 两路判据门槛 | PPG1暗值D2-D1 |
| --- | ---: | ---: | ---: | ---: |
| 660nm重测B | 24911.37 | 12793.87 | 均128 | +1027.94（+4.82261%） |
| 770nm | 30504.98 | 19701.47 | 均128 | -2925.88（-32.72438%） |
| 850nm | 27787.44 | 21638.76 | 均128 | -7428.76（-75.14607%） |

## 当前版本与前置进度

- 最新来源不是默认main，而是开放PR #1：`codex/prepower-shutdown`，固定提交 `b283522da6fab9e6d4e21ad828054c1e71f8e946`。
- 版本化HIL报告记载TXU返修后4脚3.2V/8脚1.8V，用户更换同型号MAX86141并修复短路；三轮probe/OFF共9次ID25、三LED各2秒FIFO双路50/50均通过。这些是GitHub报告中的前序结果，不是本次重新取得的全部实测。
- 本次重新枚举COM5，USB303A:1001、MAC/序列号80:45:6B:2C:1B:C8。
- 先只读status确认MAX工作流和两路OFF；随后仅回读app0@0x10000的317632字节，SHA256匹配 `762291e9cefdeca387294d6c44bf4450a29dfc9ee3e5235f11f09ed1f0eef7bf`。没有烧录、擦除、修改eFuse或读取NVS。
- Git下载受网络/证书问题影响，没有完整本地新源码checkout；`Desktop/MAX86141Bench/INCOMPLETE_SOURCE_SNAPSHOT.md`已标明不完整。未关闭证书验证。旧 `Desktop/max86141` 目录只用于串口日志，不能将其旧9B46应用再次上传覆盖当前修复版。
- 参考：[PR #1](https://github.com/thisisneymar123/MAX86141Bench/pull/1)、[固定版本HIL报告](https://github.com/thisisneymar123/MAX86141Bench/blob/b283522da6fab9e6d4e21ad828054c1e71f8e946/HIL_RETEST_2026-10-29.md)。

## 测试方式与边界

为避免原生test每步等待next的30秒期限与人工摆位冲突，每阶段先让用户摆好并确认，再单独probe、健康检查通过后stream指定LED 2秒，结束关电。配置保持原有PA0x08/31mA量程，双PPG、25sps，250ms稳定后清FIFO、采集2秒，不增加电流。

这是九次独立stream窗口的离线D1/R/D2比较，不是原生test完整运行或最终SUMMARY PASS；每窗重新供电/probe，不同于原test阶段间保持电源的条件。保留完整六列CSV、每窗capture/OFF日志和人工摆位确认，后续按同版本test_logic统计/光学判据比较并报告漂移。温度0.0000C不能当作已验证温度有效，实际LED电流及长期稳定性未测。

反射目标允许使用普通未打印、非光面的白色A4纸，可叠几层，固定距光学窗口约10mm（±2mm）。A4纸不代替D1/D2不透光遮挡物，尤其不能假定它遮住近红外。

## 阶段进度

660nm重测轮B、770nm、850nm三阶段均已完成。原660nm轮A保留为暗基线变化较大的探索记录，两轮严格分开。当前主要流程完成9/9个窗口，另加2次衣物贴合850nm短重复及2次非接触罩850nm短重复；另一次60秒连续采集未完成。不把原轮A、未启动采集的probe、追加窗或未完成片段混入主要九窗。

| 波长/LED | D1遮光 | R反射 | D2再遮光 |
| --- | --- | --- | --- |
| 660nm/LED1重测轮B | 已采集，两路50/50，issues=0x0000 | 已采集，两路50/50，issues=0x0000 | 已采集，两路50/50，issues=0x0000 |
| 770nm/LED2 | 已采集，两路50/50，issues=0x0000 | 已采集，两路50/50，issues=0x0000 | 已采集，两路50/50，issues=0x0000 |
| 850nm/LED3 | 已采集，两路50/50，issues=0x0000 | 已采集，两路50/50，issues=0x0000 | 已采集，两路50/50，issues=0x0000 |

### LED1原轮A D1

- 用户对U12正常接线、表笔/临时跳线移开、用不透光物遮住LED和两路PD的问题回复ok；采集期间提醒保持遮挡和板子不动。
- 20:37:45 probe；三次PART_ID均25，复位/配置PASS。日志温度仍0.0000C，不将其升级为温度有效性证据。
- 20:37:55运行stream 1 2；20:37:58完成，PASS capture count1=50 count2=50 issues=0x0000。
- 20:38:02 status确认3V3D=OFF、5V=OFF、off_verified=yes、fault_latched=no；监视器退出。没有让LED在等待用户摆位期间持续开启。
- 原始日志：`logs/device-monitor-261029-203709.log`，SHA256=`20965CDD6449CCD3DD26C2C726A5675CFE00C501184077C9FDEDBA9759A9CCB1`。已复核100条CSV、50对交替标签、计数与capture行一致；采集段无错误。初始摘要含旧FAIL/NOT_VERIFIED，不能说全日志不存在FAIL字样。
- PPG1：n=50，sum=1569744，sumSquares=49281925978，min/max=31382/31407，mean=31394.88，样本SD=5.472155863635318，zero/full=0/0。
- PPG2：n=50，sum=178，sumSquares=852，min/max=0/8，mean=3.56，样本SD=2.110807950544443，zero/full=5/0。
- 只取得D1，不是光学PASS；两路暗值差异暂不归因为PD故障，需等待R/D2对照。stream不会更新原test的fifoPerformed标记，status中的FIFO=NOT_PERFORMED不抹去本次实际capture，也不能手工修改成原流程PASS。

### LED1原轮A R

- 用户确认普通白A4纸固定在光学窗口前约10mm、板子和纸放稳，回复ok；提醒采集期间不移动。
- 20:46:22 probe三读25、复位/配置PASS；20:46:32 stream 1 2；20:46:34 PASS capture count1=50 count2=50 issues=0x0000。
- 20:46:38 status确认两路OFF、off_verified=yes、fault_latched=no，监视器退出。
- 原始日志 `logs/device-monitor-261029-204546.log`，SHA256=`8A71553976FDF37B67E4B08CDE2DAF19DB59AE09F872001F4BF36ABB55BE340A`。已只读复核100条CSV/50对标签，计数和capture一致；采集段无错误，全部在0..524287范围。
- PPG1：n=50，sum=2222034，sumSquares=98748842522，min/max=44343/44532，mean=44440.68，样本SD=53.56264308913331，zero/full=0/0。
- PPG2：n=50，sum=543643，sumSquares=5911087675，min/max=10786/10961，mean=10872.86，样本SD=52.186091664976274，zero/full=0/0。
- 相对D1均值分别上升13045.80和10869.30，仍待D2对照，暂不判波长光学PASS。

### LED1原轮A D2与离线比较

- 首次D2尝试日志 `logs/device-monitor-261029-204936.log` 仅完成probe，主机因完整PASS回显分两段到达而未发送stream，随后正常关电；没有CSV，不算D2采集，也不是硬件身份检查失败。之后仅改进主机的有限回显等待，没有修改固件或放宽安全条件。
- 有效D2为 `logs/device-monitor-261029-205102.log`，20:51:48 stream1 2；PASS50/50、issues=0；20:51:54两路OFF确认、监视器退出。SHA256=`D5A8F100CB23A4A0321453EF626421EC386AF933C1DEAFF1652987001730049E`。
- PPG1：n=50，sum=1232712，sumSquares=30391578552，min/max=24646/24667，mean=24654.24，样本SD=4.635972918164987，zero/full=0/0。
- PPG2：n=50，sum=162，sumSquares=728，min/max=0/8，mean=3.24，样本SD=2.0360024858651276，zero/full=4/0。
- 三窗各100条CSV、严格成对、计数与capture一致、无采集段错误，均满足本版本capture数值规则。
- 依据同版本test_logic：darkMean=(D1mean+D2mean)/2；delta=abs(Rmean-darkMean)；门槛=max(128,5*max(SD_D1,SD_D2))，SD为样本标准差。用精确整数平方比较复核门槛；PPG1 darkMean=28024.56、delta=16416.12，PPG2 darkMean=3.40、delta=10869.46，两路门槛均128，均为RESPONSE_DETECTED。
- 源码溯源：本地test_logic.cpp原始bytes的Git blob SHA1=`d758cdb3ff39294386ca6a0e8a9c5a415c5c5944`、header=`8b8436b1e362483d55b5ee6c02e5557981b58875`，匹配本次成功读取的GitHub b283522固定tree；不是仅凭旧目录名称假定同版本。
- 但PPG1 D2-D1=-6740.64（约-21.47%），PPG2为-0.32。代码没有独立暗漂移淘汰门槛，不能因此宣称firmware FAIL；数值响应条件满足也不能证明遮光控制重复性。记录为原轮存在明确反射变化、控制条件待复核，不称原生test或整板PASS，不据此反推PD损坏。
- 用户对遮光条件问题回复“重测一下”，按新的一轮D1/R/D2执行，旧三窗保留且不与新轮混用。

### LED1重测轮B D1

- 提醒用户保持当前完整遮光、板位及照明不变后短采集；20:56:35 probe三读25、复位/配置PASS；20:56:45 stream1 2，50/50、issues=0；20:56:52两路OFF确认、监视器退出。
- 原始日志 `logs/device-monitor-261029-205534.log`，SHA256=`556FF574C663352E173FF287F4A5C194C51EDFF83A34B5C2A163B9D5E8B96280`。已复核100条CSV和标签顺序、范围及capture完成。
- PPG1：n=50，sum=1065751，sumSquares=22716504833，min/max=21306/21324，mean=21315.02，样本SD=4.410053449627502，zero/full=0/0。
- PPG2：n=50，sum=476，sumSquares=4748，min/max=4/15，mean=9.52，样本SD=2.101894189457088，zero/full=0/0。
- 该暗值是新轮基线，不用原轮R/D2与之拼接。已提醒记住遮光物位置，D2回到相同位置；本轮R/D2后续已完成，见下。

### LED1重测轮B R、D2及比较

- B-R：用户确认白A4约10mm固定，21:01:32 probe、三读25、复位/配置PASS；21:01:42 stream1 2，50/50、issues=0；21:01:48两路OFF并关闭串口。日志 `logs/device-monitor-261029-210107.log`，SHA256=`B168BAF2B81C6A1522F2E3A9C88521B15FE54546B08ACB6F5F7F75A0B2AF1C1B`。
- B-R PPG1：n=50，sum=2337018，sumSquares=109233232766，min/max=46655/46829，mean=46740.36，样本SD=58.92221091214679，zero/full=0/0。PPG2：n=50，sum=640004，sumSquares=8192301164，min/max=12713/12892，mean=12800.08，样本SD=63.68988642361565，zero/full=0/0。
- B-D2：用户确认同一遮光物回到本轮D1位置、同贴合方式，21:03:26 probe三读25、复位/配置PASS；21:03:36 stream1 2，50/50、issues=0；21:03:42两路OFF、监视器退出。日志 `logs/device-monitor-261029-210258.log`，SHA256=`A833A9F71E0EABAB089D8AC917DF9A071AD13E671DCD84D2064EDDABA0AA7D89`。
- B-D2 PPG1：n=50，sum=1117148，sumSquares=24960394036，min/max=22334/22352，mean=22342.96，样本SD=4.421468958966244，zero/full=0/0。PPG2：n=50，sum=145，sumSquares=591，min/max=0/7，mean=2.90，样本SD=1.8653664081715136，zero/full=6/0。
- 三窗均已核验100条合法CSV、50对标签与完成计数一致、无越界或采集段错误，capture质量均PASS。按同版本精确整数判据，PPG1 darkMean=21828.99、delta=24911.37；PPG2 darkMean=6.21、delta=12793.87；两路门槛均128，均为RESPONSE_DETECTED。
- 仍保留暗偏移：PPG1 D2-D1=+1027.94（相对D1约+4.82261%），PPG2=-6.62。比原轮PPG1变化小，但不能等同于遮光控制完全重复或达到某精度要求。当前确认660nm双通道存在反射变化、满足本版本离线数值条件，不冒充原生test SUMMARY或整板/长期稳定性PASS。

### LED2/770nm D1

- 延续660nm B-D2的遮光状态，不要求用户改变遮挡；21:05:37 probe三读25、复位/配置PASS；21:05:47 stream2 2，50/50、issues=0；21:05:53两路OFF并退出监视器。
- 日志 `logs/device-monitor-261029-210513.log`，SHA256=`BEB021DD38E6F535C5070790B9CE22087659546461B29C998305847ED9E55863`。已复核100条CSV、LED2/770、标签成对和完成计数一致。
- PPG1：n=50，sum=447049，sumSquares=3997056519，min/max=8936/8947，mean=8940.98，样本SD=2.676351461011267，zero/full=0/0。PPG2：n=50，sum=179，sumSquares=753，min/max=0/7，mean=3.58，样本SD=1.5130722901110973，zero/full=2/0。

### LED2/770nm R

- 用户确认同一白A4约10mm固定；21:08:10 probe三读25、复位/配置PASS；21:08:20 stream2 2，50/50、issues=0；21:08:26两路OFF确认、监视器退出。
- 日志 `logs/device-monitor-261029-210746.log`，SHA256=`79A9569E369E97C875BF3FA9C3C0A1D022924F8D13A9955FC098EA14230D6190`。已复核100条CSV、LED2/770、标签顺序、范围、完成计数。
- PPG1：n=50，sum=1899151，sumSquares=72135564453，min/max=37924/38051，mean=37983.02，样本SD=38.871053182415885，zero/full=0/0。PPG2：n=50，sum=985252，sumSquares=19414521896，min/max=19635/19771，mean=19705.04，样本SD=43.28970278653965，zero/full=0/0。
- 本阶段先记录反射值，后续D2与完整三窗响应见下。

### LED2/770nm D2及离线比较

- 用户确认白纸移开，同一遮光物按770nm D1位置及贴合方式恢复，板子与照明不变；21:15:10 probe三读25、复位/配置PASS，21:15:21 stream2 2，21:15:23 PASS50/50、issues=0；21:15:27两路OFF确认、监视器退出。
- 日志 `logs/device-monitor-261029-211447.log`，SHA256=`D4C324DF1CCAFE7573508CF97F24551911CE00EE1F078E2EFF052174AB966717`。
- PPG1：n=50，sum=300755，sumSquares=1809071813，min/max=6008/6020，mean=6015.10，样本SD=2.901442287369986，zero/full=0/0。PPG2：n=50，sum=178，sumSquares=788，min/max=0/6，mean=3.56，样本SD=1.7746514460879468，zero/full=3/0。
- 三窗各100条合法CSV、50对LED2/770交替标签，elapsed33..1993ms、40ms间隔，完成计数一致；capture质量均PASS、最终两路OFF确认。主审与独立审计一致。
- 按同版本精确整数判据，PPG1 darkMean=7478.04、delta=30504.98；PPG2 darkMean=3.57、delta=19701.47；两路门槛均128，均RESPONSE_DETECTED。PPG1 D2-D1=-2925.88（相对D1约-32.72438%），PPG2=-0.02，必须保留暗基线漂移限制。数值响应不等于遮光控制重复性通过，不直接归因为PD故障。

### LED3/850nm D1

- 延续770nm D2的完整遮光状态，已提醒不要移动；21:16:05 probe三读25、复位/配置PASS；21:16:15 stream3 2，21:16:17 PASS50/50、issues=0；21:16:21两路OFF确认、监视器退出。
- 日志 `logs/device-monitor-261029-211545.log`，SHA256=`AE7EB33E75FC690CCAD7753A00BA0FA357AE5724FD2BB3E1E97253994BBBB32B`。
- PPG1：n=50，sum=494288，sumSquares=4886413432，min/max=9875/9896，mean=9885.76，样本SD=4.269301907280651，zero/full=0/0。PPG2：n=50，sum=170，sumSquares=766，min/max=0/8，mean=3.40，样本SD=1.9587584572574412，zero/full=2/0。

### LED3/850nm R

- 用户确认同一白A4纸约10mm固定；21:17:17 probe三读25、复位/配置PASS，21:17:28 stream3 2，21:17:30 PASS50/50、issues=0；21:17:34两路OFF确认、监视器退出。
- 日志 `logs/device-monitor-261029-211657.log`，SHA256=`D59D918C1EB205DD30E93EA04934D88237FE19166656851CF2AC95C7AE55F596`。
- PPG1：n=50，sum=1697941，sumSquares=57660106053，min/max=33897/34000，mean=33958.82，样本SD=26.05464430376892，zero/full=0/0。PPG2：n=50，sum=1082117，sumSquares=23419588225，min/max=21587/21687，mean=21642.34，样本SD=30.031011182660187，zero/full=0/0。
- D1/R均已只读核验100条合法CSV、LED3/850标签顺序、40ms样本对、范围、完成计数与最终OFF；后续D2及比较见下。

### LED3/850nm D2及离线比较

- 用户确认同一遮光物按850nm D1位置及贴合方式恢复，完整遮住LED及两路PD，板子/照明不变；21:31:04 probe三读25、复位/配置PASS；21:31:14 stream3 2，21:31:16.785 PASS50/50、issues=0；21:31:20.756两路OFF确认，监视器退出。
- 日志 `logs/device-monitor-261029-213042.log`，SHA256=`2D51C467C9BCB37C1C5EE2A55817C1C68066CFA08E755BFB285F1AFF9AE944D4`。
- PPG1：n=50，sum=122850，sumSquares=301842640，min/max=2452/2461，mean=2457.00，样本SD=1.9691498217271746，zero/full=0/0。PPG2：n=50，sum=188，sumSquares=910，min/max=0/9，mean=3.76，样本SD=2.0360024858651276，zero/full=2/0。
- 三窗均100条合法六列CSV、严格交替标签、50对33..1993ms/40ms数据、无越界或重复键，capture质量均PASS，最终两路OFF。root对主要9窗重新统一核验，独立审计另行复算一致。
- 按同版本精确整数判据，PPG1 darkMean=6171.38、delta=27787.44；PPG2 darkMean=3.58、delta=21638.76；两路门槛均128，均RESPONSE_DETECTED。PPG1 D2-D1=-7428.76（相对D1约-75.14607%），PPG2=+0.36。D1/R采于21:16/21:17，D2采于21:31，不能把长间隔前后的暗差当作单个2秒窗口内噪声；摆位/环境/时间/独立上电等影响尚未分离。

### 固定遮光850nm短重复

- 告知用户继续保持当前遮光不动，无新摆位要求，不加电流；追加两次相同probe/stream3 2，每次完成均自动关电。
- 追加窗单独保存在一个日志内，按两个CSV header顺序分别标记repeat1/repeat2，不能合并为每路n=100的单窗，也不代替主要D1或D2。
- 日志 `logs/device-monitor-261029-213311.log`，SHA256=`EB1F757AFE590D98B7FF5489E7A3B697AB3948298FB6A7669C8DDD4AC4EA554D`。header位于第36/181行；两窗各100合法LED3/850 CSV、50对交替标签、40ms间隔、完成50/50且issues=0、范围正确；各probe均ID25三读及配置PASS。
- repeat1：21:33:49.731 capture PASS，21:33:52.595两路OFF。PPG1 n50、sum121925、sumSquares297314307、min/max2434/2444、mean2438.50、样本SD1.9923322401401933、zero/full0/0；PPG2 n50、sum181、sumSquares837、min/max0/9、mean3.62、样本SD1.926083050745047、zero/full3/0。
- repeat2：21:34:07.197 capture PASS，21:34:10.059两路OFF。PPG1 n50、sum121937、sumSquares297372885、min/max2434/2444、mean2438.74、样本SD2.2388955002912687、zero/full0/0；PPG2 n50、sum155、sumSquares623、min/max0/7、mean3.10、样本SD1.705333769473332、zero/full3/0。
- 最后显式stop/status：21:34:12.295两路OFF、off_verified=yes、fault_latched=no，Ctrl+C关闭监视器并确认进程退出。
- 两次PPG1差+0.24，约+0.00984%；与原850nm D2均值2457.00相比，分别-18.50/-18.26（约-0.75%）。这些仅量化固定遮光短窗结果，不自创稳定性合格阈值、不证明此前遮挡等效，也不据此断定故障根因。

## 遮挡方式补充与下一项

用户对遮挡问题回复“衣物，紧贴着”。先前只要求完整遮挡，未明确非接触要求，需补正测试条件，不能归咎用户操作或将衣物因素当作已证明的漂移根因。

已查阅[ADI的MAX86141 LED driver排查FAQ](https://ez.analog.com/optical_sensing/a/documents/c/max86141aenp-t-faq/DO19643/are-there-any-issues-with-the-max86141-led-driver)：厂家建议检查光学遮罩引入的偏置、内表面反射，并在受控暗环境比较有/无遮罩；资料同时提出LED温漂和光机设计等可能因素。这是排查依据，不是本板故障诊断。当前数据不能区分衣物反射、贴合/压力变化、环境/时间或硬件因素。

已请用户先拔USB、移开衣物，准备绝缘不透光厚纸盒作非接触固定罩，内侧避免亮面，与LED/PD窗口留几厘米，不压元件，不用金属或防静电袋接触电路，布置好后接回USB并确认。用户回复“好了”，并随后确认USB直接插电脑，不经过扩展坞/集线器。罩本身仍可能有反射，新的采集只能称固定遮罩对照，不自动等于零光。

用户准备确认后的实际操作见下；固件及电流始终保持不变。除明确记录的有时限采集外，等待人工操作期间均关电。

root与独立审计已只读核对固定提交b283522的现有命令：[command_parser.cpp第65行](https://github.com/thisisneymar123/MAX86141Bench/blob/b283522da6fab9e6d4e21ad828054c1e71f8e946/src/command_parser.cpp#L65)中stream仅接受LED1..3，无电流参数；[configureLed第487行](https://github.com/thisisneymar123/MAX86141Bench/blob/b283522da6fab9e6d4e21ad828054c1e71f8e946/src/max86141_runner.cpp#L487)把所选LED电流设为固定LED_PA。现有命令不支持LED电流0时继续双PPG FIFO采集，stream0无效，stop关电也不等于LED-off原始采集。明确缺少这一对照，不能凭现有数据分离环境光与LED激励贡献；本轮不改/刷固件，不临时发送未经验证的寄存器写命令。

长期稳定性、温度有效性、实际LED电流/光谱及定量精度仍未验证；不把capture或离线数值条件升级为整板PASS，不因本次衣物信息直接返修或宣称PD故障。

### 非接触罩前置尝试与串口交叉检查

- 三次PIO前置尝试均重新确认USB303A:1001、C8、COM5，probe各三读25、复位/配置PASS；但均没有CSV header或样本，不能计为光学采集或用来判断遮光罩效果。
- `logs/device-monitor-261029-215700.log`：probe PASS后仅返回`CANCEL stream start failed`；最后21:57:49.877两路OFF确认。SHA256=`E18A432211ACE31A898572E73DE851344E5AA3A1ACEEB712863EC36DC1FFB622`。根因未定，不能归因为主机等待7秒太短或传感器坏。
- `logs/device-monitor-261029-215955.log`：原始22:00:30.336 status明确ON/ON、FAULT未锁存；PTY自动换行把fault_latched字段拆开，主机字符串保护误判，因此根本未发送stream，随后保护性stop。22:00:32.563两路OFF。SHA256=`3548ED2524509314032CF04231FC30935E70EF74EC63AB02D0D7BC2577A21CFD`。这是主机判读问题，不是硬件采集失败；随后改读实时flush的原始log2file日志，没有放宽安全条件。
- `logs/device-monitor-261029-220203.log`：收到完整probe PASS后，fresh status已显示power removed/OFF，因此未发送stream；22:02:56.901两路OFF，监视器退出。SHA256=`73FE1E14BCA66BB8EC08B245210F358D1651F4C5FC7EA673C6788EB280C96B90`。该日志有延后收到的PASS片段；时间戳是主机接收时刻，不证明MCU恰在该时刻完成对应动作。
- 固定版本main.cpp第503行先检查runner.ready；失效会仅打印通用CANCEL。outputFailure可静默关两轨并invalidateProbe；普通模式单次bool(Serial)=false或串口输出故障都可能进入此路径。现有日志不能区分具体触发项。本机HWCDC源码仅作实现参考，未证明镜像内编译对象与本地文件逐字节一致；未修改断连保护或固件。
- 由于用户已确认USB直连，先不要求反复拔插。改用一次性有时限的pyserial直接持续读取交叉检查，避开PIO终端渲染；每条串口原始行实时写入日志，保留原有status OFF、probe PASS、fresh status ON/ON无FAULT门禁。每窗stream仍由同一板载固件执行并自动关电，finally再次stop/status并关闭串口。主机读取方式改变不是已证明的固件修复，也不证明此前USB/输出异常根因已经解决。

### 非接触固定罩850nm短重复

- 两次均成功，每次100条LED3/850六列CSV、双路各50样本、标签严格交替、elapsed33..1993ms/40ms配对、范围正确、capture PASS且issues=0；原始日志 `logs/direct-serial-261029-220858.log`，SHA256=`B4B81148CF66E0647C17D36C08CE5F7B9D27F15359B7719758A3F5633C795906`。两个header位于第36/180行，分窗统计，不混入主要九窗。
- 罩repeat1：22:09:06.394 capture PASS，22:09:06.445两路OFF。PPG1 n50、sum139107、sumSquares387016009、min/max2775/2788、mean2782.14、样本SD4.18944251320251、zero/full0/0；PPG2 n50、sum24183、sumSquares11696837、min/max477/489、mean483.66、样本SD3.1532943576714256、zero/full0/0。
- 罩repeat2：22:09:14.068 capture PASS，22:09:14.120两路OFF。PPG1 n50、sum139108、sumSquares387021434、min/max2775/2788、mean2782.16、样本SD3.835175540776645、zero/full0/0；PPG2 n50、sum24172、sumSquares11686180、min/max478/489、mean483.44、样本SD3.0915289130797663、zero/full0/0。
- 最后显式stop/status：22:09:14.179两路OFF、off_verified=yes、fault_latched=no，直接串口已关闭，进程exit0。
- 两次短窗PPG1差+0.02、PPG2差-0.22，说明这两次观测接近，不是自设阈值下的长期稳定性合格。与衣物贴合短重复相比，两路绝对基线均改变，第二路由约3升至约483，不能说换罩使所有读数接近零。
- 遮物、几何、时间以及主机读取方式均已改变，不是严格单变量A/B；不能把此前全部漂移直接归因于衣物，也不能反推硬件有/无故障。

### 非接触罩850nm连续60秒：未完成

- 已明确告知用户保持罩、板子与照明不动，无其他人工操作；沿用PA0x08、同一LED3/850配置，使用相同直接持续读取方式，启动一次有时限的stream3 60。该命令在现有固件允许的1..60秒范围内，没有修改固件或电流。
- 22:11:04.608收到probe PASS，三次ID25；22:11:04.614 fresh status为ON/ON、fault_latched=no；22:11:04.632收到CSV header。
- 日志 `logs/enclosure-850nm-60s-261029-221059.log`，SHA256=`6D3F22365FB94094F6E66A2F4C027AB9557D87955A1305D62B30D950BC07819A`。只收到1316条CSV，即PPG1/2各658样本，不是预期完整60秒的1500/1500。最后一对收到于22:11:31.206，elapsed=26323ms，此后没有PASS/WARN/FAIL capture完成行。
- 主机等候66秒达到期限，记录Serial response timeout，finally发送stop；22:12:10.684 status确认两路OFF、off_verified=yes、fault_latched=no，串口关闭，程序exit1表示采集未完成而非清理失败。timeout、exit码及串口关闭由本轮主机进程输出确认，串口原始日志本身不包含这些主机事件。
- 已取得片段的标签严格交替、两路时间配对、范围正确。elapsed从33至26323ms，657个相邻样本对间隔中656个40ms、1个50ms；时间戳为软件读FIFO时的计时，不凭单次50ms间隔直接判断丢样。无完整结束诊断，不能升级为capture PASS、无溢出已验证或60秒稳定性通过。
- 仅对已收到的658点描述统计：PPG1 sum1833055、sumSquares5106532055、min/max2774/2798、mean2785.7978723404253、样本SD4.15383723888143、zero/full0/0；PPG2 sum318197、sumSquares153881779、min/max475/493、mean483.5820668693009、样本SD3.3597284601305035、zero/full0/0。没有将这些点与两次短窗合并，也未补齐或插值缺失部分。
- 输出中断与此前probe后就绪被静默撤销现象一起，提示优先排查USB/输出保护和中止原因；没有触发原因的直接记录，不能断言具体哪一项触发，更不能把最后样本时刻等同于关电时刻。断连/输出保护仍原样保留，不为取得PASS而绕过。

### 当前收尾与待办

截至22:12最后确认传感器两路已关电，所有串口进程已退出，不要求用户继续挪动遮光罩或用万用表测量。非接触罩下两次2秒采集成功；一分钟连续采集未完成，异常原因尚未解决。

以上为22:12时的待办；后续已按本文顶部23:21更新取得两轮直接触发证据，锁存为USB false观察导致的静默清理。后续软件恢复与三轮60秒数字链路复测见2026-10-30报告；仍不能宣称整板完全合格，不建议仅凭此前中断直接更换MAX/TXU。
