"""No project writes. Net names are scoped to each input snapshot."""
import json
from collections import defaultdict, deque
from pathlib import Path

ABSENT = object()


class InputError(ValueError):
    pass


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InputError(f"重复 JSON 键 {key}")
        result[key] = value
    return result


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=_unique,
                      parse_constant=lambda v: fail(f"非法数字 {v}"))


def fail(message):
    raise InputError(message)


def require_string(x, label):
    if not isinstance(x, str) or not x.strip() or x != x.strip():
        fail(f"{label} 必须是非空字符串且首尾无空格")
    return x


def project(data):
    """Subset: stable Unique ID, scalar properties, numbered pins with named nets."""
    if not isinstance(data, dict) or not isinstance(data.get("components"), dict):
        fail("缺少 components 对象")
    result = {}
    for key, c in data["components"].items():
        if not isinstance(c, dict) or not isinstance(c.get("props"), dict):
            fail(f"{key} 缺少 props")
        props = c["props"]
        uid = require_string(props.get("Unique ID"), f"{key} 的 Unique ID")
        if uid in result:
            fail(f"重复 Unique ID {uid}")
        ref = require_string(props.get("Designator"), f"{key} 的 Designator")
        if "?" in ref:
            fail(f"{ref} 尚未分配位号")
        if any(not isinstance(p, str) or not isinstance(v, str) for p, v in props.items()):
            fail(f"{ref} 暂只接受字符串属性")
        pins = c.get("pinInfoMap")
        if not isinstance(pins, dict) or not pins:
            fail(f"{ref} 缺少引脚信息")
        nets = {}
        for p, pin in pins.items():
            if not isinstance(pin, dict):
                fail(f"{ref} 引脚格式错误")
            no = require_string(pin.get("number"), f"{ref}.{p} 的 number")
            if no in nets:
                fail(f"{ref} 重复引脚 {no}")
            nets[no] = require_string(pin.get("net"), f"{ref}.{no} 的 net")
        result[uid] = {"props": props, "pins": nets}
    return result


def references(snapshot):
    by_ref = defaultdict(list)
    for uid, part in snapshot.items():
        by_ref[part["props"]["Designator"].casefold()].append(uid)
    return by_ref


def delta(base, branch):
    changes = []
    for uid in sorted(base.keys() | branch.keys()):
        a, b = base.get(uid), branch.get(uid)
        if a == b:
            continue
        ref = (a or b)["props"]["Designator"]
        if a is None or b is None:
            changes.append({"id": uid, "ref": ref, "field": "component",
                            "from": ref if a else None, "to": ref if b else None})
            continue
        for section in ("props", "pins"):
            for key in sorted(a[section].keys() | b[section].keys()):
                old, new = a[section].get(key), b[section].get(key)
                if old != new:
                    changes.append({"id": uid, "ref": ref, "field": f"{section}.{key}",
                                    "from": old, "to": new})
    return changes


def merge(base, left, right):
    """Withhold the entire candidate if even one divergent edit is unresolved."""
    conflicts = []

    def reconcile(a, l, r, path):
        if l == r or a == r:
            return l
        if a == l:
            return r
        if all(isinstance(x, dict) for x in (a, l, r)):
            result = {}
            for key in sorted(a.keys() | l.keys() | r.keys()):
                v = reconcile(a.get(key, ABSENT), l.get(key, ABSENT),
                              r.get(key, ABSENT), path + [key])
                if v is not ABSENT:
                    result[key] = v
            return result
        kind = "divergent"
        if len(path) == 1 and any(v is ABSENT for v in (a, l, r)):
            kind = "add_add" if a is ABSENT else "delete_edit"
        values = [None if v is ABSENT else v for v in (a, l, r)]
        conflicts.append({"kind": kind, "path": path, "values": values})
        return ABSENT

    result = reconcile(base, left, right, [])
    return (None if conflicts else result), conflicts


def compile_rules(base, rules):
    """Bind all names against the ancestor. A reused designator is not a new bridge."""
    if not isinstance(rules, dict) or set(rules) != {"bridges", "checks"}:
        fail("规则必须且只能包含 bridges 和 checks")
    refs = references(base)
    if any(len(ids) != 1 for ids in refs.values()):
        fail("原版含重复位号，不能绑定规则")

    def bind(ref):
        ids = refs.get(require_string(ref, "位号").casefold())
        if not ids:
            fail(f"原版没有 {ref}")
        return ids[0]

    def endpoint(label):
        ref, sep, pin = require_string(label, "端点").rpartition(".")
        if not sep or pin not in base[bind(ref)]["pins"]:
            fail(f"未知端点 {label}")
        return bind(ref), pin

    if not isinstance(rules["bridges"], list):
        fail("bridges 应为数组")
    bridges = []
    for pair in rules["bridges"]:
        if not isinstance(pair, list) or len(pair) != 2:
            fail("桥接需要两个端点")
        a, b = map(endpoint, pair)
        if a[0] != b[0] or a == b:
            fail("只允许同一元件的两个不同引脚桥接")
        bridges.append((a[0], a[1], b[1]))

    if not isinstance(rules["checks"], list) or not rules["checks"]:
        fail("至少需要一条连接或隔离规则")
    checks = []
    for spec in rules["checks"]:
        if not isinstance(spec, dict) or set(spec) != {"from", "to", "expect"}:
            fail("每条规则必须包含 from、to、expect")
        if spec["expect"] not in ("connected", "isolated"):
            fail("expect 应为 connected 或 isolated")
        a, b = endpoint(spec["from"]), endpoint(spec["to"])
        if a == b:
            fail("检查端点不能相同")
        checks.append((spec, a, b))
    return bridges, checks


def route(graph, src, dst):
    queue = deque([src])
    parents = {src: None}
    while queue:
        node = queue.popleft()
        if node == dst:
            path = [node]
            while parents[node]:
                node, ref = parents[node]
                path.extend([ref, node])
            return path[::-1]
        for nxt, ref in graph[node]:
            if nxt not in parents:
                parents[nxt] = (node, ref)
                queue.append(nxt)
    return []


def inspect(snapshot, base, rules):
    bridges, checks = rules
    graph = defaultdict(list)
    uncertain = []
    for uid, a, b in bridges:
        part = snapshot.get(uid)
        if part is None:
            continue
        ref = part["props"]["Designator"]
        # A changed part or footprint needs a fresh human bridge declaration.
        if (set(base[uid]["pins"]) != set(part["pins"]) or
                any(base[uid]["props"].get(k) != part["props"].get(k)
                for k in (base[uid]["props"].keys() | part["props"].keys()) - {"Designator"})
                or a not in part["pins"] or b not in part["pins"]):
            uncertain.append(ref)
            continue
        x, y = part["pins"][a], part["pins"][b]
        graph[x].append((y, ref))
        graph[y].append((x, ref))
    results = []
    for spec, (u, p), (v, q) in checks:
        src = snapshot.get(u, {}).get("pins", {}).get(p)
        dst = snapshot.get(v, {}).get("pins", {}).get(q)
        record = dict(spec, path=[], status="unknown")
        if not src or not dst:
            record["reason"] = "缺少被检查的端点"
        elif uncertain:
            record["reason"] = "需重新确认桥接 " + ", ".join(uncertain)
        else:
            record["path"] = route(graph, src, dst)
            ok = bool(record["path"]) == (spec["expect"] == "connected")
            record["status"] = "pass" if ok else "fail"
        results.append(record)
    return results


def review(base, left, right, specs):
    rules = compile_rules(base, specs)
    snapshots = {"base": base, "left": left, "right": right}
    candidate, issues = merge(base, left, right)
    if candidate is not None:
        snapshots["merged"] = candidate
    checks = {}
    for name, snap in snapshots.items():
        for ref, ids in references(snap).items():
            if len(ids) > 1:
                issues.append({"kind": "duplicate_ref", "stage": name, "ref": ref, "ids": ids})
        if name != "base":
            # Accept stable identities only. A removed part reappearing under a new
            # id with the same designator cannot be distinguished from re-export.
            replaced = set(base) - set(snap)
            new = set(snap) - set(base)
            if replaced and new:
                issues.append({"kind": "ambiguous_identity", "stage": name,
                               "removed": sorted(replaced), "added": sorted(new)})
        checks[name] = inspect(snap, base, rules)
        for i, c in enumerate(checks[name]):
            if c["status"] == "pass":
                continue
            combined = (name == "merged" and c["status"] == "fail" and
                        all(checks[x][i]["status"] == "pass" for x in ("base","left","right")))
            issues.append({"kind": "combination" if combined else c["status"],
                           "stage": name, "check": i})
    return {"status": "blocked" if issues else "pass", "issues": issues,
            "changes": {"left": delta(base, left), "right": delta(base, right)},
            "checks": checks, "projection": None if issues else candidate}
