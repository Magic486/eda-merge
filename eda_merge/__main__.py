"""Command-line driver. Report directories are created exclusively."""
import argparse
import json
import sys
from pathlib import Path

from .core import InputError, load, project, review
from .report import render


def analyze(base, left, right, rules):
    report = review(base, left, right, rules)
    report["alternatives"] = []
    if any(i["kind"] == "combination" for i in report["issues"]):
        # Re-run the entire review after reverting ONE deletion at a time.
        for stage in ("left", "right"):
            for change in report["changes"][stage]:
                if change["field"] != "component" or change["to"] is not None:
                    continue
                uid = change["id"]
                branches = {"left": left, "right": right}
                branches[stage] = {**branches[stage], uid: base[uid]}
                test = review(base, branches["left"], branches["right"], rules)
                if test["status"] == "pass":
                    report["alternatives"].append({"stage": stage, "id": uid, "ref": change["ref"]})
    return report


def main(argv=None):
    p = argparse.ArgumentParser(description="EDA Merge · 三方网表预演")
    for name in ("base", "left", "right", "rules"):
        p.add_argument(name, type=Path)
    p.add_argument("--out", type=Path, help="新建目录保存 report.json 和 report.html")
    args = p.parse_args(argv)
    try:
        data = [project(load(path)) for path in (args.base, args.left, args.right)]
        report = analyze(*data, load(args.rules))
        raw = json.dumps(report, ensure_ascii=False, indent=2)
        if args.out:
            html = render(report)
            args.out.mkdir(parents=True, exist_ok=False)
            (args.out/"report.json").write_text(raw+"\n", encoding="utf-8")
            (args.out/"report.html").write_text(html, encoding="utf-8")
            print(report["status"], args.out/"report.html")
        else:
            print(raw)
        return 1 if report["status"] == "blocked" else 0
    except (OSError, ValueError, RecursionError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
