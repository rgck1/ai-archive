#!/usr/bin/env python3
"""多因子标准化、方向调整、行业中性化与综合打分。纯标准库实现。"""
from __future__ import annotations

import argparse
import csv
import math
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional


def fnum(value: Optional[str]) -> Optional[float]:
    try:
        v = float(str(value).strip())
        return None if math.isnan(v) else v
    except (TypeError, ValueError):
        return None


def main() -> int:
    ap = argparse.ArgumentParser(description="多因子打分与行业中性化")
    ap.add_argument("--csv", required=True, help="股票横截面 CSV")
    ap.add_argument("--factors", required=True, help="因子列，逗号分隔")
    ap.add_argument("--direction", default="", help="如 pe_ttm:-1,roe_pct:1；默认全为 1")
    ap.add_argument("--industry", help="行业列名，提供则做行业内 demean")
    ap.add_argument("--winsor", type=float, default=0, help="z 值截尾阈值，如 3；0 表示不截尾")
    ap.add_argument("--out", help="输出 CSV 路径")
    args = ap.parse_args()

    factors = [f.strip() for f in args.factors.split(",") if f.strip()]
    directions: Dict[str, float] = {}
    for part in args.direction.split(","):
        if ":" in part:
            k, v = part.split(":", 1)
            try:
                directions[k.strip()] = float(v)
            except ValueError:
                directions[k.strip()] = 1.0
    for f in factors:
        directions.setdefault(f, 1.0)

    try:
        with open(args.csv, "r", encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.DictReader(fh))
    except Exception as exc:  # noqa: BLE001
        print(f"读取失败: {exc}", file=sys.stderr)
        return 1
    if not rows:
        print("CSV 为空", file=sys.stderr)
        return 1

    missing_cols = [f for f in factors if f not in (rows[0].keys())]
    if missing_cols:
        print(f"缺少因子列: {', '.join(missing_cols)}", file=sys.stderr)
        return 1

    values: Dict[str, List[float]] = {f: [] for f in factors}
    for r in rows:
        for f in factors:
            v = fnum(r.get(f))
            values[f].append(v if v is not None else float("nan"))

    zvals: Dict[str, List[Optional[float]]] = {}
    missing_counts: Dict[str, int] = {}
    for f in factors:
        valid = [x for x in values[f] if not math.isnan(x)]
        missing_counts[f] = len(rows) - len(valid)
        mean = statistics.fmean(valid) if valid else 0.0
        sd = statistics.pstdev(valid) if len(valid) > 1 else 0.0
        zs: List[Optional[float]] = []
        for x in values[f]:
            if math.isnan(x):
                zs.append(None)
                continue
            z = 0.0 if sd == 0 else (x - mean) / sd
            if args.winsor > 0:
                z = max(-args.winsor, min(args.winsor, z))
            zs.append(z)
        zvals[f] = zs

    if args.industry and args.industry in rows[0]:
        groups: Dict[str, List[int]] = {}
        for i, r in enumerate(rows):
            g = (r.get(args.industry) or "未标注").strip()
            groups.setdefault(g, []).append(i)
        for f in factors:
            for idxs in groups.values():
                zs = [zvals[f][i] for i in idxs if zvals[f][i] is not None]
                if not zs:
                    continue
                gm = statistics.fmean(zs)
                for i in idxs:
                    if zvals[f][i] is not None:
                        zvals[f][i] -= gm

    out_rows: List[Dict[str, Any]] = []
    for i, r in enumerate(rows):
        parts = []
        record: Dict[str, Any] = {"code": (r.get("code") or "").strip(), "name": (r.get("name") or "").strip()}
        for f in factors:
            z = zvals[f][i]
            adjusted = 0.0 if z is None else z * directions[f]
            record[f"z_{f}"] = adjusted
            parts.append(adjusted)
        record["missing_count"] = sum(1 for f in factors if zvals[f][i] is None)
        record["score"] = statistics.fmean(parts) if parts else 0.0
        out_rows.append(record)

    out_rows.sort(key=lambda x: x["score"], reverse=True)
    for rank, record in enumerate(out_rows, 1):
        record["rank"] = rank

    fields = ["rank", "code", "name", "score", "missing_count"] + [f"z_{f}" for f in factors]
    if args.out:
        with open(args.out, "w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            writer.writerows(out_rows)
        print(f"已写入 {args.out}")

    print("\t".join(fields))
    for record in out_rows[:20]:
        print("\t".join(str(record[f]) for f in fields))
    print(f"# 因子数 {len(factors)}；股票数 {len(rows)}；缺失: " +
          "; ".join(f"{k}={v}" for k, v in missing_counts.items()), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
