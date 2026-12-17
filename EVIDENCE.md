# 离线复测记录 · 2026-12-17

Windows，Python 3.12.7。以下使用公开样例，只读原文件。第三方工程未随本仓库分发。这里验证的是具体输入的处理结果，未测量通用检出率。

## 两条并联路径

数据来自 [PinTrace 固定版本的 inputs](https://github.com/YZYY95K/PinTrace/tree/f56b7ca21bae898aae329e99eb4675874f7b2097/examples/inputs)。将 B11、B10、B01 当成共同原版和两个独立分支，这是本项目设定的角色。按下列内容准备 rules.json，与三份输入放在同一目录后传入对应路径。

```json
{"bridges":[["JP1.1","JP1.2"],["JP2.1","JP2.2"]],"checks":[{"from":"J1.1","to":"J2.1","expect":"connected"}]}
```

```powershell
python -m eda_merge B11.enet B10.enet B01.enet rules.json
```

实测原版通过，甲保留 JP1，乙保留 JP2。删除动作合并后没有许可路径，只有一项 combination 阻断。依次撤回甲删除 JP2 或乙删除 JP1 均复验通过。这个例子复用了已知答案，不能替代后续独立盲测。

## 图元身份

使用 [eprj3diff 的 real-case](https://github.com/7vLLL/eprj3diff/tree/e0957e1d8b5f696def736bba9590f8bab1f1b0b5/examples/real-case) 下的两个原理图文件。

```powershell
python -m eda_merge.identity v1/sch/Schematic2/P1.esch2 v2/sch/Schematic2/P1.esch2
```

两版各有 3 个带 Designator 字段的器件，三者的 Unique ID 属性均为空。两版有 2 个共享的图页与图元 ID 组合。其中一个从 U1 变成 U2。C1 仅在旧版，新版有 1 个空记录和 1 个未分配位号的新图元。单一样例无法证明其他导出版本保持同样规律。

## 下一项实测

在专业版创建一张包含并联跳线的自有原理图，保存同源副本。对同一器件做改名、移动、替换和删除，逐步比对源文件、网表与 BOM。确认跨文件身份映射和持久化后再开放有限写回。
