# 版本改动

## 20261029-v1

- 建立私有GitHub版本管理，沿用GLOCWarning的北京时间日期加当日序号。
- 修复重复probe在MAX的1V8未建立时要求shutdown读回的问题。仅transport预供电阶段
  使用明确标记未验证的原始请求；正常供电后的读回验证保持不变。
- 新增两项回归契约。不修改vendor驱动、供电顺序、FAULT、GPIO、LED限值或温度代码。
- C8应用区烧录/回读哈希一致，三轮probe/OFF通过。三个LED的2秒FIFO检查均得到
  两路各50样本、issues=0x0000；完整光学和温度有效性仍未验证。
- 详细结果和限制见 `docs/releases/20261029-v1.md`，不把软件测试等同于整板合格。
