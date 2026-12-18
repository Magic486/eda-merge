# 专业版实测 · 两份位号改版合成一份工程

2026-12-17，Windows x64、Python 3.12.7、嘉立创 EDA 专业版 4.1.128.eafc08c8，HALF_OFFLINE 模式。当前仅支持一个目标图页的位号变更，适用于验证同源副本的合并流程。

## 实验记录

使用 [eprj3diff 的固定版本样例](https://github.com/7vLLL/eprj3diff/tree/e0957e1d8b5f696def736bba9590f8bab1f1b0b5/examples/real-case/v1)。9 个原始文件与对应 Git blob 校验一致。实验者使用专业版 CLI 在两个独立副本上执行指定修改，没有调用大模型生成设计。未分发第三方工程。下表记录两个改版分别被打开、验收，以及合并后复验的结果。

|来源|器件 1|器件 2|器件 3|导出网表引脚数|BOM 行数|
|---|---|---|---|---:|---:|
|原版|R1|C1|U1|10|3|
|甲|R11|C1|U1|10|3|
|乙|R1|C11|U1|10|3|
|合并写入后|R11|C11|U1|10|3|
|关闭并重开|R11|C11|U1|10|3|

使用同一组分支在两个新目录复跑，均通过。第二轮启用了内置格式复核。原版及重新打开的图页各 487 条记录，0 个错误，1 个相同警告（缺少 CANVAS，采用默认画布），1 条相同提示（跨文档引用无法在单文件核验）。10 个引脚中 4 个的网络为 GND，另 6 个网络名为空。比较的是每个引脚的记录，未把空网名推断成彼此相连。3 个输入目录的文件哈希在各轮前后保持一致。

另生成两份真实改版，分别与甲组合。R1 同时改为 R11 和 R12 触发 divergent，R1 和 C1 分别改成 R11 触发重复位号。两项都在创建输出工程之前停止。本轮尚未在真实工程中验证跨分支断路、布线、物料替换或多页联动。不能据此估计通用成功率。

2026-12-18 按下方命令从最初的工程副本重新构造两个分支，并重跑五阶段核验。位号对照表、验收摘要与专业版格式诊断均与上一轮一致。两次使用的是同一个项目，未增加独立工程数量。

## 一次复现

安装[嘉立创 EDA 专业版](https://lceda.cn/page/download)。用本地工程模式，退出正在编辑的测试副本。仅在有权使用、可信且已备份的完整工程目录中操作。若客户端不在 PATH 或默认安装目录，请设置环境变量 `LCEDA_CLI` 指向 lceda-pro.exe。以下命令在本仓库根目录运行。

将上面链接中 v1 目录的全部内容（保留子目录结构）放到 `private/seed/DiffDemo`。入口应为 `private/seed/DiffDemo/DiffDemo.eprj3`。原件保持关闭。输出目录须不存在，重复执行时改用一个新目录。

### 1. 由专业版生成基准副本、甲、乙

```powershell
python -m eda_merge.fixture private/seed/DiffDemo/DiffDemo.eprj3 --schematic Schematic2 --page P1 --left R1=R11 --right C1=C11 --out out/replay/inputs
```

源样例有些 Unique ID 为空，编辑器首次保存可能补填字段。基准副本与两个分支需使用同一版本专业版初始化。工具按图页 UUID 和图元 ID 对应器件，并按当前位号将 Source 和导出结果对齐。

### 2. 合并并重开复验

```powershell
python -m eda_merge.native out/replay/inputs/base/DiffDemo/DiffDemo.eprj3 out/replay/inputs/left/DiffDemo/DiffDemo.eprj3 out/replay/inputs/right/DiffDemo/DiffDemo.eprj3 --schematic Schematic2 --page P1 --out out/replay/run
```

在校验输入差异后，程序单独复制原版和两个分支用于读取。写入发生在一份全新的候选副本上。运行时会等待图页就绪，写入后依次检查 waitForPersistReady 和 waitForAllDocsConsistent。再验证 Source、网表及 BOM，关闭并重新打开候选，重复导出比对，最后核查原始输入目录及专业版格式诊断。

仅当进程成功且新目录中存在 `verified.json` 时，本次验收通过。查看 `candidate/DiffDemo/DiffDemo.eprj3` 时需保留旁边的 sch、pcb 等完整文件夹。五个 *-export 子目录分别保留源对象摘要、网表与 BOM。遇到中途失败应检查错误并保留现场，不能采用残留候选。工程与报告默认仅留在本地。

### 3. 查看中文验收页

```powershell
python -m eda_merge.native_report out/replay/run
```

打开输出的 `report.html`，可同时查看原版、两个分支、写入和重开五组数据。工具先读取并复核五组 Source、网表、BOM 和已保存的诊断，遇到不匹配会报错。它不会重新启动专业版。要重新验证当前磁盘上的工程，请使用新的输出目录重跑上一步。

### 4. 检查两种冲突

```powershell
python -m eda_merge.fixture private/seed/DiffDemo/DiffDemo.eprj3 --schematic Schematic2 --page P1 --left R1=R12 --right C1=R11 --out out/replay/conflicts
$base = 'out/replay/inputs/base/DiffDemo/DiffDemo.eprj3'
$left = 'out/replay/inputs/left/DiffDemo/DiffDemo.eprj3'
python -m eda_merge.native $base $left out/replay/conflicts/left/DiffDemo/DiffDemo.eprj3 --schematic Schematic2 --page P1 --out out/replay/disagreement
python -m eda_merge.native $base $left out/replay/conflicts/right/DiffDemo/DiffDemo.eprj3 --schematic Schematic2 --page P1 --out out/replay/collision
```

最后两条命令都应退出 1 并给出对应冲突原因，且没有新建候选。

## 哪些工程应暂缓使用

- 三份输入都必须是同一来源的本地文件夹工程。工程中除目标图页位号及允许的保存元数据外，出现其他差异会暂停。直接复制输入工程所在目录的所有文件，请为每份工程使用独立目录。
- 仅支持字母加数字的位号、无重复的单元件编号、一行一个器件的英文表头 BOM。暂不处理位号互换、增删器件、组合行、其他格式导出及跨页对齐。目标图页必须能与导出表一一对应。
- 写回工具验证的是位号变化和其他内容保持。离线网表模型中的跳线通断规则还未接入本命令。格式校验也不能替代 DRC 或板级功能验证。
- 客户端冷启动时有一次基准读取触发默认的 60 秒超时。已将 invoke 等待上限调整为 150 秒。超时不保证编辑器已停止执行，程序不会在同一副本上自动重试。
