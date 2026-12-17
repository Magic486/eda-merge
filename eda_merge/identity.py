"""Read-only identity probe for the line-oriented .esch2 SCH_PAGE subset."""
import argparse
import json
import sys
from pathlib import Path

from .core import InputError, require_string


def extract(text):
    page = None
    pages = set()
    parts, attrs = {}, {}
    tombstones = 0
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        head, sep, data = line.partition("||")
        if not sep:
            raise InputError(f"第 {number} 行缺少分隔符")
        h = json.loads(head)
        if not isinstance(h, dict):
            raise InputError(f"第 {number} 行头部错误")
        kind = h.get("type")
        if kind != "DOCHEAD" and (not page or kind not in ("COMPONENT","ATTR")):
            continue
        obj = json.loads(data.removesuffix("|") or "null")
        if obj is not None and not isinstance(obj,dict):
            raise InputError(f"第 {number} 行不是对象")
        if kind == "DOCHEAD":
            page = None
            if obj and obj.get("docType") == "SCH_PAGE":
                page = require_string(obj.get("uuid"), "图页 UUID")
                if page in pages:
                    raise InputError("图页 UUID 重复")
                pages.add(page)
        elif kind == "COMPONENT":
            identity = (page, require_string(h.get("id"), "元件图元 ID"))
            if not obj or not obj.get("partId"):
                tombstones += 1
                parts.pop(identity, None)
            elif identity in parts:
                raise InputError("同页图元 ID 重复")
            else:
                parts[identity] = obj["partId"]
        elif obj and obj.get("key") in ("Designator","Unique ID"):
            key = (page,obj.get("parentId"))
            entry = attrs.setdefault(key,{})
            if obj["key"] in entry:
                raise InputError("同一图元存在重复的身份属性")
            entry[obj["key"]] = obj.get("value")
    if not pages:
        raise InputError("未找到 SCH_PAGE")
    # Frame symbols often have no Designator. Report omissions explicitly.
    rows = {k: {"ref":attrs[k]["Designator"],"uid":attrs[k].get("Unique ID"),"part":v}
            for k,v in parts.items() if "Designator" in attrs.get(k,{})}
    stats = {"pages":len(pages),"components_with_designator_field":len(rows),
             "empty_uid":sum(not row["uid"] for row in rows.values()),
             "unassigned_ref":sum(not row["ref"] for row in rows.values()),
             "without_designator_field":len(parts)-len(rows),"empty_records":tombstones}
    return rows, stats


def compare(before, after):
    a, sa = extract(before)
    b, sb = extract(after)
    common = sorted(a.keys() & b.keys())
    return {"before":sa,"after":sb,"shared_page_object_ids":len(common),
            "only_before":[a[k]["ref"] for k in sorted(a.keys()-b.keys())],
            "only_after":[b[k]["ref"] for k in sorted(b.keys()-a.keys())],
            "changes":[{"page":p,"object":o,"before":a[p,o],"after":b[p,o]}
                       for p,o in common if a[p,o] != b[p,o]]}


def main():
    parser = argparse.ArgumentParser(description="只读核对两个 .esch2 的图页及图元身份")
    parser.add_argument("before",type=Path)
    parser.add_argument("after",type=Path)
    args = parser.parse_args()
    try:
        result = compare(*(f.read_text(encoding="utf-8-sig") for f in (args.before,args.after)))
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, TypeError, OSError, RecursionError) as exc:
        print(f"error: {exc}",file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
