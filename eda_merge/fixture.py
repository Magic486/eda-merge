"""Build an original and two designator branches from a supplied sample copy."""
import argparse
from pathlib import Path
import shutil

from .client import call, snapshot
from .native import inspect_project, inventory, ensure, record, validate_refs, export_signature


def build(seed, out, schematic, page, edits):
    seed = seed.resolve(strict=True)
    out = out.resolve()
    ensure(not out.is_relative_to(seed.parent), "样例输出不能位于原工程内")
    ensure(call("mode","query")["mode"] in ("HALF_OFFLINE","OFFLINE"), "需要本地工程模式")
    before, _, page_id, hashes = inspect_project(seed,schematic,page)
    ensure(len(edits)==2, "需要两条修改")
    config = dict(schematicName=schematic,pageName=page,pageId=page_id,objects=before)
    stages = {"base":{}}
    for stage, edit in zip(("left","right"), edits):
        old, sep, new = edit.partition("=")
        ensure(sep and old in before.values() and new!=old, "修改格式如 R1=R11，需要正确原位号")
        pid = next(k for k,v in before.items() if v==old)
        stages[stage] = {pid:new}
        validate_refs({**before, pid:new})
    out.mkdir(parents=True,exist_ok=False)
    for stage, updates in stages.items():
        print(stage,flush=True)
        target = out/stage/seed.parent.name/seed.name
        shutil.copytree(seed.parent,target.parent)
        ensure(inventory(target.parent)==hashes, "来源发生变化")
        data = snapshot(target,{**config,"edits":updates})
        record(out, stage+"-export",data)
        refs = {**before,**updates}
        export_signature(data,refs)
        ensure(inspect_project(target,schematic,page)[0]==refs, "位号未落盘")
    ensure(inventory(seed.parent)==hashes,"原始样例发生变化")


if __name__=="__main__":
    p = argparse.ArgumentParser(description="复制本地工程，通过专业版构造两份真实位号改版")
    p.add_argument("seed",type=Path)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--schematic",required=True)
    p.add_argument("--page",required=True)
    p.add_argument("--left",required=True)
    p.add_argument("--right",required=True)
    a = p.parse_args()
    build(a.seed,a.out,a.schematic,a.page,[a.left,a.right])
