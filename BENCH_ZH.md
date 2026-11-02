# AFE 参数台架对照

仅用于离体固定台架，不用于人体或医疗结果。三组目标、遮光、距离和角度必须保持不变。

## 三组配置

| 命令配置 | LED 档/PA | PD1/PD2 满量程 | 配置偏置 |
| --- | --- | --- | --- |
| base | 62mA / 8 | 16384 / 16384 nA | 0 |
| offset | 62mA / 8 | 16384 / 16384 nA | 8192码 |
| pd2low | 62mA / 8 | 16384 / 4096 nA | 8192码 |

这里的62mA是电流DAC量程，PA8约为1.95mA名义峰值，不是实际输出62mA，也未实测电流。
三组均ALC开启、CDM、AVG1、117.3us积分、12us稳定、三灯依次曝光、双PD、每路约25sps。
先base对offset，只改偏置；再offset对pd2low，只改PD2量程，不同时改多项参数。

新设置仅由显式 `bench base|offset|pd2low [seconds]` 使用。普通 `wear`、`stream`、`dark`
保留原电流档和原始协议；Mac图形上位机不自动切换到新台架设置。台架CLI目前使用macOS的lsof，
不是已验证的Windows采集入口。固件命令允许1..60秒，宿主工具仅允许2秒或60秒。

## 采集

先确认传感器已离开人体、线束正确、表笔/临时跳线移开，关闭其他串口占用程序。
用已安装pyserial的Python从项目目录运行，例如：

```sh
python3 tools/capture_bench.py --profile base --seconds 2 --output-prefix /absolute/private/base_2s
python3 tools/capture_bench.py --profile offset --seconds 2 --output-prefix /absolute/private/offset_2s
python3 tools/capture_bench.py --profile pd2low --seconds 2 --output-prefix /absolute/private/pd2low_2s
```

输出路径的父目录须已存在，前缀不得重复。工具只接受唯一C8身份，检查cu/tty两种端口占用，
以独占方式打开；每次均执行新鲜OFF、三次ID0x25、复位/配置、健康供电门和有界采集。
每个窗口最后stop/status确认OFF再关闭串口。不自动续采、不调参数、不烧录、不操作ECG板。
OFF未确认时需按安全流程物理断开MAX供电；关闭串口不是断电证据。

每组2秒均通过后才手工安排60秒窗口。任何模拟报警、上端饱和、固件WARN、完整性失败或
OFF未确认均停止后续窗口。base中少量零码是偏置诊断的观察对象，仅在固件PASS/零issues
前提下允许保持同一电流继续偏置对照，且标记分析不合格；偏置开启后仍有零码则停止。
95%以上聚合端点导致的原固件WARN门槛没有放宽，也不会为了完成比较自动换电流。

## 状态证据与判读

- `BENCH_CONFIG` 绑定独立AFE run与具体配置；`BENCH_REG` 是22个实际关键寄存器读回。
- 模拟报警使能读回必须为0x2A。LED_COMPB检测需要使能位；物理INT未连接，不作为PASS条件。
- 采集期间轮询读清状态寄存器0x00/0x01，锁存/计数ALC_OVF、LED_COMPB、VDD_OOR。
  任一相关报警拒绝该窗口并走原关电流程。状态记录是轮询观察，不是独立电压/电流仪测。
- `AFE_STATUS` 是缓存摘要，关电后的status不再读MAX SPI。成功CSV区间内不插入轮询文本。
- 每次保存原始字节、设备日志、原始六列CSV和JSON；失败也保留证据，不改写成PASS。
- 偏置组的解释用有符号 `raw-8192`，不截负值。base不扣偏置，不能把8192统一扣到旧wear。
- PD1及PD2普通档为31.25pA/码，pd2low的PD2为7.8125pA/码。跨量程比较须先扣本组偏置，
  再换算码等效单位；码值增加四倍不等于光变强或信噪比改善四倍。
- 换算值不是实测光电流，更不是隔离的PD本体暗电流。静态台架通过不代表已恢复人体脉搏。

实机结果及限制见 `HIL_AFE_BENCH_2026-11-02.md`。原始贴身记录、应用/NVS备份和运行日志不得上传仓库。
