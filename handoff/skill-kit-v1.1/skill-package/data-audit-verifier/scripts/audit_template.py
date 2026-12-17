#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""全量数据核查骨架：数量/口径/表头/字段取值分布扫描。
按需扩展，输出到 audit_report.json；原始文件只读。"""
import os, csv, glob, json, hashlib, sys
from collections import Counter, defaultdict

def scan_header_variants(files, limit=None):
    variants = defaultdict(lambda: {"count": 0, "header": None})
    for f in (files[:limit] if limit else files):
        with open(f, encoding="utf-8-sig") as fh:
            h = tuple(next(csv.reader(fh)))
        variants[h]["count"] += 1
        variants[h]["header"] = list(h)
    return [{"ncol": len(h), "count": v["count"], "header": v["header"]}
            for h, v in variants.items()]

def scan_field_values(files, fields, limit=None):
    """逐行统计字段取值：非空数、非零数、min/max、取值分布。"""
    stat = {f: {"nonempty": 0, "nonzero": 0, "min": None, "max": None,
                "top": Counter()} for f in fields}
    for f in (files[:limit] if limit else files):
        with open(f, encoding="utf-8-sig") as fh:
            for row in csv.DictReader(fh):
                for k in fields:
                    v = (row.get(k) or "").strip()
                    s = stat[k]
                    if v == "":
                        continue
                    s["nonempty"] += 1
                    try:
                        x = float(v)
                        if x != 0: s["nonzero"] += 1
                        s["min"] = x if s["min"] is None else min(s["min"], x)
                        s["max"] = x if s["max"] is None else max(s["max"], x)
                    except ValueError:
                        pass
                    s["top"][v[:40]] += 1
    for k in stat:
        stat[k]["top"] = stat[k]["top"].most_common(5)
    return stat

def find_duplicates(files):
    """同尺寸分组后哈希，识别完全重复文件。"""
    by_size = defaultdict(list)
    for f in files:
        by_size[os.path.getsize(f)].append(f)
    dups = []
    for size, group in by_size.items():
        if len(group) < 2: continue
        by_hash = defaultdict(list)
        for f in group:
            with open(f, "rb") as fh:
                by_hash[hashlib.sha256(fh.read()).hexdigest()].append(f)
        for paths in by_hash.values():
            if len(paths) > 1:
                dups.append({"size": size, "count": len(paths),
                             "wasted": size * (len(paths) - 1), "paths": paths})
    return sorted(dups, key=lambda x: -x["wasted"])

def main() -> int:
    import argparse
    ap = argparse.ArgumentParser(description="全量数据核查骨架：只读扫描目录下 CSV（不修改原文件）")
    ap.add_argument("--root", default=".", help="待核查目录（只读）")
    ap.add_argument("--out", default="audit_report.json", help="审计结果 JSON 输出路径")
    args = ap.parse_args()

    root = os.path.abspath(args.root)
    if not os.path.isdir(root):
        print(f"目录不存在: {root}", file=sys.stderr)
        return 2
    files = [p for d, _, fs in os.walk(root) for p in
             (os.path.join(d, f) for f in fs) if p.endswith(".csv")]
    if not files:
        print("目录内未找到 CSV 文件", file=sys.stderr)
        return 2
    result = {
        "root": root, "file_count": len(files),
        "header_variants": scan_header_variants(files),
        "dups": find_duplicates(files),
    }
    try:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
    except OSError as exc:
        print(f"写出失败: {exc}", file=sys.stderr)
        return 1
    print("[audit] 扫描", len(files), "个 CSV；重复组", len(result["dups"]), "→", args.out)
    print("[audit] 交付前务必按三分法补写：已确认 / 需更正 / 无法确认。")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
