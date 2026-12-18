"""Recheck the saved exports and render a portable, offline evidence summary."""
import argparse
from html import escape
from pathlib import Path

from .core import load
from .native import ensure, export_signature, plan

STAGES = ("base", "left", "right", "write", "reopen")


def evidence(folder):
    summary = load(folder/"verified.json")
    ensure(summary["status"] == "verified" and summary["source_unchanged"], "未通过原始验收")
    validation = load(folder/"validation.json")
    ensure(validation["base"]["problems"] == validation["reopen"]["problems"],
           "格式诊断不一致")
    ensure(validation["reopen"]["summary"] == summary["format_summary"] and
           summary["format_summary"]["error"] == 0, "格式验收失败")
    table = {}
    baseline = None
    for stage in STAGES:
        root = folder/(stage+"-export")
        data = load(root/"source.json")
        data["net"] = load(root/"schematic.enet")
        data["bom"] = (root/"bom.csv").read_text(encoding="utf-8-sig")
        table[stage] = {uid:part["designator"] for uid,part in data["parts"].items()}
        current = export_signature(data,table[stage])
        if stage == "write":
            ensure(data["disk"]["ok"] and data["sync"]["ok"], "写入屏障未通过")
        if baseline is None:
            baseline = current
        ensure(current == baseline, f"{stage} 中存在未预期的变化")
    expected = plan(table["base"],table["left"],table["right"])
    ensure(table["write"] == table["reopen"] == expected, "重开结果与计划不符")
    ensure(summary["components"] == len(expected) and summary["pins"] == len(baseline[2]) and
           summary["bom_rows"] == len(baseline[3]) and
           summary["unnamed_pins"] == sum(not n for n in baseline[2].values()), "验收计数不一致")
    return table, summary, validation["reopen"]


def render(folder):
    table, summary, validation = evidence(folder)
    rows = []
    for uid, ref in sorted(table["base"].items(), key=lambda t:t[1]):
        cells = []
        for stage in STAGES:
            value = table[stage][uid]
            style = ' class="changed"' if value != ref else ""
            cells.append(f"<td{style}>{escape(value)}</td>")
        rows.append("<tr>"+"".join(cells)+"</tr>")
    details = "".join(f'<li>{escape(p["severity"])} · {escape(p["message"])}</li>'
                      for p in validation["problems"])
    metrics = [(summary["components"], "个器件"), (summary["pins"],"个引脚"),
               (summary["bom_rows"],"行物料"),(validation["records"],"条图页文件记录")]
    cards = "".join(f"<div><b>{int(n)}</b> {label}</div>" for n,label in metrics)
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>EDA Merge · 专业版重开复验</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#edf2f3;color:#173442;
font:16px/1.7 'Microsoft YaHei',sans-serif}}main{{margin:auto;max-width:1000px;padding:5vh 4%}}
header{{letter-spacing:2px;border-bottom:1px solid #91a6ac;padding-bottom:12px}}
h1{{font-size:clamp(24px,4vw,40px);line-height:1.3;margin-bottom:5px}}h2{{font-size:20px;margin-top:26px}}
section{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}}section div,article{{background:white;
padding:14px;border-radius:12px}}section b{{color:#01675d;font:700 30px Consolas;display:block}}
article{{overflow-x:auto}}table{{width:100%;text-align:center;border-collapse:collapse;white-space:nowrap}}
th,td{{border-bottom:1px solid #dce4e5;padding:14px 9px}}td{{font:18px Consolas,monospace}}
.changed{{background:#d9f3e9;color:#006153;font-weight:bold}}th:last-child{{background:#15463f;color:white}}
footer{{margin-top:24px;color:#52646a;font-size:14px}}ul{{padding-left:21px}}
@media(max-width:650px){{section{{grid-template-columns:1fr 1fr}}}}</style>
<main><header>EDA MERGE　/　专业版单页位号合并</header>
<h1>两份改版均已保留，重开复验通过</h1>
<p>已重新核对五组导出文件。输入工程在原验收期间保持不变。</p>
<section>{cards}</section><h2>位号如何变化</h2>
<article><table><thead><tr><th>共同原版</th><th>分支甲</th><th>分支乙</th><th>写入后</th><th>关闭重开</th>
</tr></thead><tbody>{''.join(rows)}</tbody></table></article>
<p>绿色表示相对原版有修改。按图元 ID 追踪同一器件，再核对各版网表和物料清单。</p>
<h2>复核范围</h2><article>引脚记录与非位号物料字段保持一致。{int(summary['unnamed_pins'])} 个引脚的网络名为空，未推断它们彼此连通。<br>
专业版格式检查没有新增诊断，原版和重开后均为 0 个错误。
<ul>{details or '<li>未报告其他诊断</li>'}</ul></article>
<footer>本页从本地导出记录生成。结论仅限此次位号改版，不涵盖 DRC、实物电气性能、任意布线或多页合并。</footer></main></html>"""


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="复核已保存的五组导出文件，生成本地验收页")
    p.add_argument("folder", type=Path)
    folder = p.parse_args().folder
    doc = render(folder)
    with (folder/"report.html").open("x",encoding="utf-8") as f:
        f.write(doc)
    print(folder/"report.html")
