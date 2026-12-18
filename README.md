# EDA Merge

面向多智能体协同开发的硬件工程语义合并与验证系统

两份改版各自通过检查，合到一起为什么会断路？EDA Merge 从共同原版、甲分支和乙分支出发，核对各自的变更，检查合并后能否保持用户指定的连接要求。

项目启动于 2026-12-17。[计划与验收表](PLAN.md) · [公开样例复测记录](EVIDENCE.md)

## 在嘉立创 EDA 专业版中验证

已用 Windows 版 4.1.128 在本地 .eprj3 工程副本跑通单页位号合并。原版的 R1 和 C1 分别在两个分支改名。合并后关闭并重新打开，网表和 BOM 中同时出现 R11 和 C11，3 个器件的 10 个引脚记录保持原样。[实测步骤和限制](NATIVE.md)

## 离线体验

首版提供离线网表三方预演和原理图身份检查。无需模型密钥和联网。使用 Python 3.10 或更新版本，在仓库根目录运行。已测试 Windows 和 Python 3.12.7，只有标准库依赖。

```powershell
python -m unittest discover -v
python -m eda_merge examples/base.enet examples/left.enet examples/right.enet examples/rules.json --out out/demo
```

打开 `out/demo/report.html`。此例预期退出码为 1，表明成功拦截冲突。甲移除 W1，乙移除 W2，各自仍有通路。甲乙同时生效时 P1.1 到 P2.1 不再连通。工具尝试逐一撤回单项删除，在内存中复验原来的所有规则，报告两种通过的方案。

### 三个自建最小案例

前两份输入总是原版和分支甲。换用下表中的分支乙来复现不同结果。以下是构造的网表数据，未在编辑器中绘制。

|分支乙|预期结果|退出码|
|---|---|---|
|`right.enet`|合并才断路，列出两个已复验的单项撤回方案|1|
|`independent.enet`|保留甲对 R1 的调整及 W1 删除，保留乙将 P2 改名为 P3 的修改|0|
|`divergent.enet`|R1 的 Value 从 1k 分别改为 2k 和 3k，暂停生成候选|1|

```powershell
python -m eda_merge examples/base.enet examples/left.enet examples/independent.enet examples/rules.json --out out/pass
python -m eda_merge examples/base.enet examples/left.enet examples/divergent.enet examples/rules.json --out out/conflict
```

输出目录必须是新目录，以防覆盖旧结果。省略 `--out` 时直接向标准输出打印 JSON。退出码 2 表示输入或文件错误。检查通过时 `projection` 仅含约定字段，阻断时为 null。报告可能含设计数据，请勿随意公开。

## 输入约定

- 输入三份同源 JSON 网表，文件以 UTF-8 保存。读取 `components` 下各元件的 `props` 和 `pinInfoMap`。仅支持字符串属性，要求非空且跨版本稳定的 `Unique ID`、已分配的 `Designator`、不重复的引脚 `number` 和非空的网络 `net`。其他字段不参与预演。不同专业版的实际导出有可能不符合此子集。
- 参考 [规则文件](examples/rules.json)。在原版位号上声明引脚对，后续按 ID 跟踪。只有相同网络名和明确允许的桥接引脚连通。检查类型为 connected 或 isolated。隔离仅表示此图中没有许可路径，无法证明实际绝缘。若桥接器件属性或引脚集合变化，需重新核对。
- 原版或任一分支不满足规则、同字段冲突、删改冲突、重复位号、被检查端点缺失、同一结果同时有新增和删除等情况都会阻断。多单元器件、未连接引脚、层级网络和网络名跨版本重新分配需要人工核对。调用者须确认工程同源和网络命名可比较。
- 离线预演命令不写回工程。独立的 `eda_merge.native` 命令仅支持单页位号变更。任何一项通过都不能代替 DRC、电气设计审核或实物验证。

## 只读身份诊断

```powershell
python -m eda_merge.identity before.esch2 after.esch2
```

读取行式 SCH_PAGE 记录，以图页 UUID 和图元 ID 观察器件名称变化、空身份字段和空记录。此命令独立于网表合并。图元 ID 与网表 Unique ID 之间的映射仍需验证。

#嘉立创EDA AI生态热身赛
