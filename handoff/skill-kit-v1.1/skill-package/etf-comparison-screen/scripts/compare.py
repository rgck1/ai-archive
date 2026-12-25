#!/usr/bin/env python3
"""按客观字段对 ETF 主表排序，缺失字段单独标注。纯标准库实现。"""
from __future__ import annotations

import argparse
import csv
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

METRICS = {
    "net_asset_latest_yi": ("净资产(亿元)", "net_asset_latest_yi", False),
    "vol_avg_20d": ("20日均成交额", "vol_avg_20d", False),
    "premium_abs": ("折溢价绝对值%", "premium_discount_pct", True),
    "ann_vol_60d_pct": ("年化波动%", "ann_vol_60d_pct", False),
    "syl_1y": ("1年收益%", "syl_1y", False),
    "syl_3y": ("3年收益%", "syl_3y", False),
    "fee_rate": ("费率", "fee_rate", False),
    "holder_inst_pct": ("机构持有%", "holder_inst_pct", False),
}


def fnum(value: Optional[str]) -> Optional[float]:
    try:
        v = float(str(value).strip())
        return None if math.isnan(v) else v
    except (TypeError, ValueError):
        return None


def main() -> int:
    ap = argparse.ArgumentParser(description="ETF 客观字段横向排序")
    ap.add_argument("--csv", required=True, help="ETF 底稿主表 CSV")
    ap.add_argument("--sort", choices=list(METRICS), default="net_asset_latest_yi")
    ap.add_argument("--codes", help="只比较指定代码，逗号分隔")
    ap.add_argument("--top", type=int, default=0, help="只显示前 N 行，0 表示全部")
    ap.add_argument("--out", help="输出 CSV 路径")
    args = ap.parse_args()

    wanted = None
    if args.codes:
        wanted = {c.strip() for c in args.codes.split(",") if c.strip()}

    label, source_col, use_abs = METRICS[args.sort]
    rows: List[Dict[str, Any]] = []
    missing_sort = 0
    try:
        with open(args.csv, "r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            header = reader.fieldnames or []
            if "code" not in header or source_col not in header:
                need = [c for c in ("code", source_col) if c not in header]
                print(f"缺少必需列: {', '.join(need)}；当前表头: {header}", file=sys.stderr)
                return 2
            for raw in reader:
                code = (raw.get("code") or "").strip()
                if wanted and code not in wanted:
                    continue
                value = fnum(raw.get(source_col))
                if value is None:
                    missing_sort += 1
                    sort_value = None
                else:
                    sort_value = abs(value) if use_abs else value
                missing_fields = [k for k in ("fee_rate", "net_asset_latest_yi", "premium_discount_pct")
                                  if fnum(raw.get(k)) is None]
                rows.append({
                    "code": code,
                    "name": raw.get("name") or raw.get("fund_name_full") or "",
                    "sort_value": sort_value,
                    "net_asset_yi": fnum(raw.get("net_asset_latest_yi")),
                    "vol_avg_20d": fnum(raw.get("vol_avg_20d")),
                    "premium_pct": fnum(raw.get("premium_discount_pct")),
                    "ann_vol_pct": fnum(raw.get("ann_vol_60d_pct")),
                    "fee_rate": fnum(raw.get("fee_rate")),
                    "theme": raw.get("name") or "",
                    "missing_fields": ";".join(missing_fields) or "无",
                    "nav_date": raw.get("latest_nav_date") or "",
                })
    except Exception as exc:  # noqa: BLE001
        print(f"读取失败: {exc}", file=sys.stderr)
        return 1

    if not rows:
        print("无有效数据行（文件为空，或 --codes 过滤后无匹配）", file=sys.stderr)
        return 2

    rows.sort(key=lambda r: (r["sort_value"] is None, -(r["sort_value"] or 0)))
    shown = rows[: args.top] if args.top > 0 else rows

    out_fields = ["rank", "code", "name", "sort_value", "net_asset_yi", "vol_avg_20d",
                  "premium_pct", "ann_vol_pct", "fee_rate", "missing_fields", "nav_date"]
    if args.out:
        with open(args.out, "w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=out_fields)
            writer.writeheader()
            for i, r in enumerate(shown, 1):
                writer.writerow({"rank": i, **r})
        print(f"已写入 {args.out}")

    print(f"# 排序字段: {label}（{args.sort}）；总行数 {len(rows)}；排序字段缺失 {missing_sort} 只")
    print("\t".join(out_fields))
    for i, r in enumerate(shown, 1):
        print("\t".join(str(x) if x is not None else "-" for x in [i] + [r[f] for f in out_fields[1:]]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
