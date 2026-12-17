#!/usr/bin/env python3
"""只读扫描目录：统计文件类型/数量/大小，按大小分组做哈希识别重复内容。

不修改任何被扫描文件；仅写出 JSON 报告（--out）。
用法:
    python scan_storage.py --root <目录> [--out storage_scan.json]
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import sys


def ext_of(fn: str) -> str:
    low = fn.lower()
    if low.endswith("_d_qfq.csv"):
        return "csv_qfq"
    if low.endswith("_d_raw.csv"):
        return "csv_raw"
    if low.endswith("_d_hfq.csv"):
        return "csv_hfq"
    if low.endswith(".csv"):
        return "csv_other"
    if low.endswith(".html"):
        return "html"
    if low.endswith(".py"):
        return "py"
    if low.endswith(".json"):
        return "json"
    if low.endswith(".log"):
        return "log"
    if low.endswith(".txt"):
        return "txt"
    if low.endswith(".md"):
        return "md"
    if low.endswith(".gz"):
        return "gz"
    return "other"


def md5(path: str, chunk: int = 1 << 20) -> str:
    h = hashlib.md5()
    with open(path, "rb") as fh:
        while True:
            b = fh.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def mb(n: int) -> float:
    return round(n / 1024 / 1024, 2)


def main() -> int:
    ap = argparse.ArgumentParser(description="只读存储扫描（不修改任何文件）")
    ap.add_argument("--root", default=".", help="待扫描目录（只读）")
    ap.add_argument("--out", default="", help="JSON 报告输出路径，默认 <root>/storage_scan.json")
    ap.add_argument("--no-dup-hash", action="store_true", help="跳过重复文件哈希（大目录更快）")
    ap.add_argument("--quiet", action="store_true", help="只写 JSON，不打印明细")
    args = ap.parse_args()

    root = os.path.abspath(args.root)
    if not os.path.isdir(root):
        print(f"目录不存在: {root}", file=sys.stderr)
        return 2
    out_path = os.path.abspath(args.out) if args.out else os.path.join(root, "storage_scan.json")

    files = []
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in (".git", "__pycache__")]
        for fn in fns:
            fp = os.path.join(dp, fn)
            try:
                sz = os.path.getsize(fp)
                rel = os.path.relpath(fp, root)
                top = rel.split(os.sep)[0] if os.sep in rel else "(root)"
                files.append({"rel": rel, "top": top, "size": sz, "ext": ext_of(fn), "abs": fp})
            except OSError:
                continue

    if not files:
        print("目录内没有文件，未生成报告", file=sys.stderr)
        return 2

    top_stat = collections.defaultdict(lambda: {"count": 0, "size": 0, "types": collections.Counter()})
    ext_stat = collections.defaultdict(lambda: {"count": 0, "size": 0})
    for f in files:
        t = top_stat[f["top"]]
        t["count"] += 1
        t["size"] += f["size"]
        t["types"][f["ext"]] += 1
        e = ext_stat[f["ext"]]
        e["count"] += 1
        e["size"] += f["size"]

    dups = []
    checked = 0
    if not args.no_dup_hash:
        size_groups = collections.defaultdict(list)
        for f in files:
            if f["size"] > 0:
                size_groups[f["size"]].append(f)
        hash_groups = collections.defaultdict(list)
        for sz, grp in size_groups.items():
            if len(grp) < 2:
                continue
            for f in grp:
                try:
                    f["md5"] = md5(f["abs"])
                    checked += 1
                except OSError:
                    f["md5"] = None
                hash_groups[(sz, f["md5"])].append(f)
        for (sz, h), grp in hash_groups.items():
            if len(grp) < 2 or h is None:
                continue
            dups.append({
                "size_each": sz, "count": len(grp), "md5": h,
                "wasted": sz * (len(grp) - 1),
                "paths": sorted(x["rel"] for x in grp),
            })
        dups.sort(key=lambda x: -x["wasted"])

    big = sorted(files, key=lambda x: -x["size"])[:30]
    report = {
        "root": root,
        "total_files": len(files),
        "total_size": sum(f["size"] for f in files),
        "top_dirs": [{"dir": k, "count": v["count"], "size": v["size"], "types": dict(v["types"])}
                     for k, v in sorted(top_stat.items(), key=lambda x: -x[1]["size"])],
        "ext_stat": [{"ext": k, "count": v["count"], "size": v["size"]}
                     for k, v in sorted(ext_stat.items(), key=lambda x: -x[1]["size"])],
        "dup_groups": len(dups),
        "dup_wasted_total": sum(d["wasted"] for d in dups),
        "dups": dups[:50],
        "big_files": [{"rel": f["rel"], "size": f["size"]} for f in big],
        "hashed_files": checked,
    }

    try:
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=2)
    except OSError as exc:
        print(f"写出报告失败: {exc}", file=sys.stderr)
        return 1

    if not args.quiet:
        print("total files", report["total_files"], "total MB", mb(report["total_size"]), "hashed", checked)
        print("=== TOP DIRS ===")
        for d in report["top_dirs"][:20]:
            print("%-26s %6d files  %9.2f MB  %s" % (d["dir"], d["count"], mb(d["size"]), d["types"]))
        print("=== EXT ===")
        for e in report["ext_stat"][:20]:
            print("%-12s %6d files  %9.2f MB" % (e["ext"], e["count"], mb(e["size"])))
        print("=== DUPS groups", report["dup_groups"], "wasted MB", mb(report["dup_wasted_total"]), "===")
        for d in report["dups"][:25]:
            print("wasted %.2fMB x%d  %s" % (mb(d["wasted"]), d["count"], d["paths"][0][:90]))
        print("=== BIG FILES ===")
        for b in report["big_files"][:15]:
            print("%9.2f MB  %s" % (mb(b["size"]), b["rel"]))
    print(f"已写入 {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
