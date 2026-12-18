"""Merge designator-only changes on a single page of a local folder project."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import sys
import subprocess

from .client import call, snapshot
from .core import InputError, load, merge, require_string, _unique
from .identity import extract


def ensure(condition, why):
    if not condition:
        raise InputError(why)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(root):
    files = {}
    for path in root.rglob("*"):
        if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
            raise InputError(f"不能复制链接 {path}")
        if path.is_file():
            files[path.relative_to(root).as_posix()] = digest(path)
    return files


def normalized_page(text):
    """Keep all records in order, ignoring only write metadata and reference values."""
    result = []
    sheet = False
    for line in text.splitlines():
        if not line.strip():
            continue
        head, sep, body = line.partition("||")
        ensure(sep, "缺少图页分隔符")
        h = json.loads(head, object_pairs_hook=_unique)
        v = json.loads(body.removesuffix("|") or "null", object_pairs_hook=_unique)
        h.pop("ticket", None)
        if h["type"] == "DOCHEAD":
            sheet = v.get("docType") == "SCH_PAGE"
            for key in ("version", "updateTime", "client"):
                v.pop(key, None)
        if sheet and h["type"] == "ATTR" and v and v.get("key") == "Designator":
            v.pop("value", None)
        result.append([h,v])
    return result


def validate_refs(refs):
    ensure(refs, "无可识别元件")
    names = set()
    for val in refs.values():
        require_string(val, "Designator")
        ensure(re.fullmatch(r"[A-Za-z]+[0-9]+",val), f"不支持的位号 {val}")
        ensure(val.casefold() not in names, f"重复位号 {val}")
        names.add(val.casefold())


def inspect_project(manifest, sch, page):
    ensure(manifest.is_file() and manifest.suffix == ".eprj3", "需要 .eprj3 工程入口")
    for name in (sch, page):
        ensure(name not in ("", ".", "..") and not re.search(r"[/\\:]",name), "图名应为单个名称")
    root = manifest.parent
    files = inventory(root)
    ensure(len(list(root.glob("*.eprj3"))) == 1, "每个目录只能放一个工程")
    data = load(manifest)
    ensure(data.get("format") == "folder", "仅支持 folder 工程")
    for category in ("sheets", "schematics"):
        for entry in data["profile"][category].values():
            entry.pop("version", None)
            entry.pop("updateTime", None)
    source = root / "sch" / sch / (page + ".esch2")
    text = source.read_text(encoding="utf-8-sig")
    rows, stats = extract(text)
    ensure(stats["pages"] == 1 and rows, "仅支持包含元件的单页文件")
    refs = {pid: item["ref"] for (_,pid), item in rows.items()}
    validate_refs(refs)
    rest = dict(files)
    del rest[manifest.name], rest[source.relative_to(root).as_posix()]
    page_id = next(iter(rows))[0]
    return refs, (data, rest, normalized_page(text)), page_id, files


def plan(a,b,c):
    for x in (a,b,c):
        validate_refs(x)
    ensure(a.keys() == b.keys() == c.keys(), "器件集合变化，停止位号合并")
    result, conflicts = merge(a,b,c)
    ensure(not conflicts, f"位号修改冲突 {conflicts}")
    validate_refs(result)
    occupied = {r.casefold() for r in a.values()}
    for k, ref in result.items():
        if ref != a[k]:
            ensure(ref.casefold() not in occupied, "暂不支持位号互换或复用原编号")
    return result


def export_signature(raw, refs):
    """Verify a one-to-one mapping across Source, netlist and BOM before comparison."""
    ensure({k:v["designator"] for k,v in raw["parts"].items()} == refs, "Source 位号异常")
    ids = {v:k for k,v in refs.items()}
    rows = {}
    pins = {}
    for component in raw["net"]["components"].values():
        props = dict(component["props"])
        ref = props.pop("Designator")
        ensure(ref in ids and ids[ref] not in rows, "网表与目标图页器件不一一对应")
        pid = ids[ref]
        part = raw["parts"][pid]
        for field in ("Device","Footprint","Symbol"):
            ensure(part[field.lower()] and props[field] == part[field.lower()], f"{ref} 库绑定不一致")
        rows[pid] = {**component, "props":props}
        for pin in component["pinInfoMap"].values():
            no = require_string(pin["number"], "引脚")
            ensure((pid,no) not in pins and isinstance(pin["net"],str), "不支持的引脚")
            pins[pid,no] = pin["net"]
    ensure(rows.keys() == refs.keys() and pins, "缺失器件或引脚")
    # Native BOM may be tab-delimited despite its .csv extension.
    csv_text = raw["bom"].lstrip("\ufeff")
    bom = {}
    for row in csv.DictReader(io.StringIO(csv_text), delimiter="\t" if "\t" in csv_text.splitlines()[0] else ","):
        ref = row.pop("Designator")
        ensure(ref in ids and ids[ref] not in bom and row["Quantity"] == "1", "仅支持一行一个器件的 BOM")
        row.pop("No.",None)
        bom[ids[ref]] = row
    ensure(bom.keys() == refs.keys(), "BOM 漏件")
    parts = {k:{f:v for f,v in item.items() if f!="designator"} for k,item in raw["parts"].items()}
    return parts,rows,pins,bom


def record(folder, name, data):
    path = folder / name
    path.mkdir()
    (path/"schematic.enet").write_text(json.dumps(data["net"],ensure_ascii=False,indent=2),encoding="utf8")
    (path/"bom.csv").write_bytes(data["bom"].encode("utf-8-sig"))
    (path/"source.json").write_text(json.dumps({k:v for k,v in data.items() if k not in ("net","bom")},
                                              ensure_ascii=False,indent=2),encoding="utf8")


def validate_page(manifest, sch, page):
    file = manifest.parent/"sch"/sch/(page+".esch2")
    value = call("format","validate","--file",str(file))
    ensure(value["ok"] and value["summary"]["error"] == 0, "专业版格式检查失败")
    return {"records":value["input"]["records"],"summary":value["summary"],
            "problems":value["problems"]}


def run(inputs, out, sch, page):
    paths = [p.resolve(strict=True) for p in inputs]
    out = out.resolve()
    ensure(all(not out.is_relative_to(p.parent) for p in paths), "输出不能位于输入工程目录中")
    info = [inspect_project(p,sch,page) for p in paths]
    base, left, right = [i[0] for i in info]
    proposed = plan(base,left,right)
    ensure(all(i[1] == info[0][1] for i in info), "发现位号之外的工程变化，暂停写回")
    edits = {k:v for k,v in proposed.items() if base[k]!=v}
    ensure(edits, "没有位号变更")
    mode = call("mode","query")["mode"]
    ensure(mode in ("HALF_OFFLINE","OFFLINE"), "需要本地工程模式")
    out.mkdir(parents=True,exist_ok=False)
    baseline = validate_page(paths[0],sch,page)
    expected = None
    common = dict(schematicName=sch,pageName=page,pageId=info[0][2])
    for i, stage in enumerate(("base","left","right","write","reopen")):
        print(stage,flush=True)
        n = i if i < 3 else 0
        orig = paths[n]
        copy = out / (stage if i<3 else "candidate") / orig.parent.name / orig.name
        if stage != "reopen":
            shutil.copytree(orig.parent,copy.parent)
            ensure(inventory(copy.parent)==info[n][3], "输入在复制期间变化")
        refs = proposed if stage=="reopen" else info[n][0]
        data = snapshot(copy,{**common,"objects":refs,"edits":edits if stage=="write" else {}})
        record(out, stage+"-export", data)
        current = export_signature(data,proposed if i>=3 else refs)
        if expected is None:
            expected = current
        ensure(current == expected, f"{stage} 元件、网络或 BOM 的非位号内容有变化")
        if stage == "write":
            ensure(data["disk"]["ok"] and data["sync"]["ok"], "写入同步未完成")
        if i>=3:
            actual, semantics, _, _ = inspect_project(copy,sch,page)
            ensure(actual==proposed and semantics==info[0][1], "回读工程与预期不符")
    ensure(all(inventory(p.parent)==j[3] for p,j in zip(paths,info)), "源工程内容发生变化")
    final = validate_page(copy,sch,page)
    (out/"validation.json").write_text(json.dumps({"base":baseline,"reopen":final},
                                                  ensure_ascii=False,indent=2),encoding="utf8")
    ensure(final["problems"] == baseline["problems"], "格式检查诊断变化，需人工核对")
    summary = dict(status="verified",scope="single-page-designators",mode=mode,
                   edits={base[k]:v for k,v in edits.items()},components=len(base),
                   pins=len(expected[2]),unnamed_pins=sum(not v for v in expected[2].values()),
                   bom_rows=len(expected[3]),source_unchanged=True,format_summary=final["summary"],
                   project=copy.relative_to(out).as_posix())
    (out/"verified.json").write_text(json.dumps(summary,indent=2),encoding="utf8")
    return summary


def main():
    parser = argparse.ArgumentParser(description="专业版单页位号合并，仅读写本地副本")
    for name in ("base","left","right"):
        parser.add_argument(name,type=Path)
    parser.add_argument("--schematic",required=True)
    parser.add_argument("--page",required=True)
    parser.add_argument("--out",required=True,type=Path)
    args = parser.parse_args()
    try:
        print(run([args.base,args.left,args.right],args.out,args.schematic,args.page))
    except (ValueError,RuntimeError,KeyError,TypeError,OSError,subprocess.SubprocessError) as e:
        print(f"未通过，禁止采用候选工程。{e}",file=sys.stderr)
        return 1
    return 0


if __name__=="__main__":
    sys.exit(main())
