#!/usr/bin/env python3
"""TWAP/VWAP 拆单参数计划。纯标准库实现，不接交易接口。"""
from __future__ import annotations

import argparse
import csv
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

DEFAULT_VWAP = [0.14, 0.11, 0.09, 0.08, 0.09, 0.11, 0.13, 0.15]
DEFAULT_TIMES = ["09:45", "10:15", "10:45", "11:15", "13:15", "13:45", "14:15", "14:45"]


def fnum(value: Optional[str]) -> Optional[float]:
    try:
        v = float(str(value).strip())
        return None if math.isnan(v) else v
    except (TypeError, ValueError):
        return None


def main() -> int:
    ap = argparse.ArgumentParser(description="算法拆单参数计算")
    ap.add_argument("--quantity", type=int, required=True, help="总股数")
    ap.add_argument("--price", type=float, required=True, help="参考价")
    ap.add_argument("--volume", type=float, required=True, help="日均成交量（股）")
    ap.add_argument("--participation", type=float, default=0.05, help="参与率上限，如 0.05")
    ap.add_argument("--method", choices=["twap", "vwap"], default="twap")
    ap.add_argument("--slices", type=int, default=8, help="每日切片数")
    ap.add_argument("--profile", help="自定义日内权重 CSV：time,weight")
    ap.add_argument("--out", help="输出 CSV 路径")
    args = ap.parse_args()

    if args.quantity <= 0 or args.price <= 0 or args.volume <= 0 or args.participation <= 0:
        print("quantity/price/volume/participation 必须为正", file=sys.stderr)
        return 2

    times = DEFAULT_TIMES[: args.slices]
    if len(times) < args.slices:
        times += [f"档{i+1}" for i in range(len(times), args.slices)]
    if args.method == "twap":
        weights = [1.0 / args.slices] * args.slices
    else:
        if args.profile:
            try:
                with open(args.profile, "r", encoding="utf-8-sig", newline="") as fh:
                    prof = [(r.get("time", ""), fnum(r.get("weight")) or 0.0) for r in csv.DictReader(fh)]
                times = [t for t, _ in prof][: args.slices]
                weights = [w for _, w in prof][: args.slices]
            except Exception as exc:  # noqa: BLE001
                print(f"读取权重失败，使用默认: {exc}", file=sys.stderr)
                weights = DEFAULT_VWAP[:]
        else:
            weights = DEFAULT_VWAP[:]
        weights = (weights + [weights[-1]] * args.slices)[: args.slices]
        total_w = sum(weights)
        weights = [w / total_w for w in weights]

    daily_capacity = args.volume * args.participation
    days = max(1, math.ceil(args.quantity / daily_capacity))
    per_day = args.quantity / days
    low, high = args.price * 0.999, args.price * 1.001

    plan: List[Dict[str, Any]] = []
    allocated = 0
    for day in range(1, days + 1):
        day_target = args.quantity - allocated if day == days else min(args.quantity - allocated, int(per_day))
        day_rows: List[Dict[str, Any]] = []
        for i in range(args.slices):
            raw = day_target * weights[i]
            shares = int(raw // 100) * 100
            day_rows.append({
                "day": day,
                "slice": i + 1,
                "time": times[i],
                "weight_pct": round(weights[i] * 100, 2),
                "shares": shares,
                "limit_low": round(low, 4),
                "limit_high": round(high, 4),
                "note": "限价区间仅为参考带，非报价建议",
            })
        remainder = day_target - sum(r["shares"] for r in day_rows)
        if day_rows:
            day_rows[-1]["shares"] += int(remainder // 100) * 100
            day_rows[-1]["note"] += "；承接整手余数"
        allocated += sum(r["shares"] for r in day_rows)
        plan.extend(day_rows)

    fields = ["day", "slice", "time", "weight_pct", "shares", "limit_low", "limit_high", "note"]
    if args.out:
        with open(args.out, "w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            writer.writerows(plan)
        print(f"已写入 {args.out}")

    print("\t".join(fields))
    for r in plan:
        print("\t".join(str(r[f]) for f in fields))
    print(f"# 总量 {args.quantity}；日容量上限约 {daily_capacity:.0f} 股；需 {days} 日；方法 {args.method}")
    print("# 仅参数计算，不接交易接口，不构成执行建议", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
