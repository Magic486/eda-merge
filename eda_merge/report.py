"""A self-contained review document. Never interpret netlist content as HTML."""
from html import escape

LABELS = {"base": "共同原版", "left": "分支甲", "right": "分支乙", "merged": "合并预演"}
STATES = {"pass": "通过", "fail": "不满足", "unknown": "未判定"}
REASONS = {
    "combination": "两支分别通过，合并后违反约束",
    "divergent": "同一字段被改成不同值",
    "delete_edit": "一边删除，另一边修改",
    "add_add": "新增器件使用相同 ID 但内容不同",
    "duplicate_ref": "位号重复",
    "ambiguous_identity": "同时出现删除和新增，无法排除身份变更",
    "unknown": "证据不足，停止预演",
    "fail": "连接要求未满足",
}


def e(x):
    return escape(str(x), quote=True)


def change_row(c):
    if c["field"] == "component":
        edit = "移除器件" if c["to"] is None else "新增器件"
    else:
        edit = f'{e(c["field"])}　{e(c["from"])} → {e(c["to"])}'
    return f'<li><b>{e(c["ref"])}</b> · {edit}</li>'


def issue_row(i):
    where = LABELS.get(i.get("stage"), "三方比对")
    if "check" in i:
        where += f' · 规则 {i["check"]+1}'
    if "path" in i:
        where += " · " + " / ".join(i["path"])
        if i["kind"] == "divergent":
            values = ["缺失" if x is None else str(x) for x in i["values"]]
            where += f" · 原值 {values[0]}，甲 {values[1]}，乙 {values[2]}"
    if "ref" in i:
        where += " · " + i["ref"]
    return f'<li>{e(REASONS[i["kind"]])}　<small>{e(where)}</small></li>'


def render(report):
    blocked = report["status"] == "blocked"
    title = "暂停合并" if blocked else "预演通过"
    result = "".join(issue_row(i) for i in report["issues"])
    if not result:
        result = "<li>已核对列出的规则，候选网表投影见 JSON。尚未写回工程。</li>"
    changes = ""
    for stage in ("left","right"):
        rows = "".join(change_row(c) for c in report["changes"][stage])
        changes += f'<article><b>{LABELS[stage]}</b><ul>{rows or "<li>没有变化</li>"}</ul></article>'
    rules = ""
    for index, rule in enumerate(report["checks"]["base"]):
        intent = "须连通" if rule["expect"] == "connected" else "须隔离"
        rules += f'<h3>规则 {index+1}　{e(rule["from"])} ↔ {e(rule["to"])}　{intent}</h3><section>'
        for stage, label in LABELS.items():
            if stage not in report["checks"]:
                rules += f'<article>{label}<h4>未生成候选</h4>请先解决直接冲突</article>'
                continue
            c = report["checks"][stage][index]
            state = c["status"]
            path = " → ".join(c["path"]) or c.get("reason", "无许可通路")
            rules += f'<article>{label}<h4 class="{state}">{STATES[state]}</h4>{e(path)}</article>'
        rules += "</section>"
    fixes = "".join(f'<li>只撤回{LABELS[x["stage"]]}对 <b>{e(x["ref"])}</b> 的删除，'
                    '保留其他改动。重新计算后，所有已声明规则均通过。</li>'
                    for x in report["alternatives"])
    if fixes:
        fixes = '<h2>可选方案 · 已在内存复验</h2><ul>' + fixes + '</ul>'
    tone = "fail" if blocked else "pass"
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>EDA Merge · {title}</title>
<style>
*{{box-sizing:border-box}}body{{background:#f1f4f4;color:#182d37;font:16px/1.6 "Microsoft YaHei",sans-serif;margin:0}}
main{{max-width:1140px;margin:auto;padding:36px 5%;overflow-wrap:anywhere}}
header{{border-bottom:2px solid #173342;padding:8px 0;font-weight:bold;letter-spacing:2px}}
h1{{font-size:36px;margin:24px 0 4px}}h2{{font-size:21px;margin:28px 0 8px}}
h3{{font-size:17px;margin:18px 0 8px}}h4{{margin:10px 0 4px;font-size:19px}}
section{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}}
section.two{{grid-template-columns:1fr 1fr}}article{{background:white;border-radius:10px;padding:18px;border:1px solid #dae2e4}}
article:nth-child(4){{border:2px solid #617987}}
ul{{padding-left:20px;margin:8px 0}}small,footer{{color:#516573}}footer{{margin-top:32px;font-size:14px}}
.fail,.unknown{{color:#ae361c}}.pass{{color:#007661}}
@media(max-width:760px){{section,section.two{{grid-template-columns:1fr 1fr}}}}
@media(max-width:480px){{section,section.two{{grid-template-columns:1fr}}}}
</style><main><header>EDA MERGE　 /　原理图网表审查</header>
<h1 class="{tone}">{title}</h1><ul>{result}</ul>
<h2>两个分支分别改了什么</h2><section class="two">{changes}</section>
<h2>连接要求复验</h2>{rules}{fixes}
<footer>端点名称沿用原版，随器件 ID 追踪。只考虑同名网络和指定的桥接引脚。原工程保持不变。结果不代表实际电气性能或生产可行性。</footer>
</main></html>"""
