#!/usr/bin/env python3
"""等权 / 波动率倒数 / 目标波动三种研究权重模拟。纯标准库实现。"""
from __future__ import annotations

import argparse
import csv
import math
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
    ap = argparse.ArgumentParser(description="组合权重研究模拟")
    ap.add_argument("--csv", required=True, help="资产 CSV：code,name,volatility；年化百分比口径")
    ap.add_argument("--method", choices=["equal", "inv_vol", "target_vol"], default="equal")
    ap.add_argument("--target", type=float, default=10.0, help="目标波动（年化%%），仅 target_vol 使用")
    ap.add_argument("--out", help="输出 CSV 路径")
    args = ap.parse_args()

    assets: List[Dict[str, Any]] = []
    try:
        with open(args.csv, "r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            header = reader.fieldnames or []
            missing_cols = [c for c in ("code", "volatility") if c not in header]
            if missing_cols:
                print(f"缺少必需列: {', '.join(missing_cols)}；当前表头: {header}", file=sys.stderr)
                return 2
            for raw in reader:
                assets.append({
                    "code": (raw.get("code") or "").strip(),
                    "name": (raw.get("name") or "").strip(),
                    "vol": fnum(raw.get("volatility")),
                })
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        print(f"读取失败: {exc}", file=sys.stderr)
        return 1
    if not assets:
        print("资产列表为空", file=sys.stderr)
        return 2

    missing = [a["code"] for a in assets if a["vol"] is None or a["vol"] <= 0]
    n = len(assets)
    if args.method == "equal":
        weights = [1.0 / n] * n
        cash = 0.0
    else:
        if missing:
            weights = [1.0 / n] * n
            cash = 0.0
            fallback = True
        else:
            inv = [1.0 / a["vol"] for a in assets]
            s = sum(inv)
            weights = [x / s for x in inv]
            cash = 0.0
            fallback = False
            if args.method == "target_vol":
                port_vol = math.sqrt(sum((w * a["vol"]) ** 2 for w, a in zip(weights, assets)))
                scale = args.target / port_vol if port_vol > 0 else 0
                if scale > 1:
                    scale = 1.0
                weights = [w * scale for w in weights]
                cash = 1.0 - sum(weights)

    fields = ["code", "name", "weight_pct", "volatility_pct", "method", "note"]
    if args.out:
        with open(args.out, "w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            for a, w in zip(assets, weights):
                writer.writerow({
                    "code": a["code"], "name": a["name"], "weight_pct": round(w * 100, 4),
                    "volatility_pct": a["vol"] if a["vol"] is not None else "",
                    "method": args.method, "note": "研究模拟，非配置建议",
                })
        print(f"已写入 {args.out}")

    print(f"# 方法 {args.method}；资产 {n} 只；现金比例 {cash*100:.2f}%")
    for a, w in zip(assets, weights):
        print(f"{a['code']}\t{a['name']}\t{w*100:.2f}%\t波动 {a['vol'] if a['vol'] is not None else '缺失'}")
    if missing and args.method != "equal":
        print(f"# 波动缺失 {len(missing)} 只，已回退等权: {', '.join(missing)}", file=sys.stderr)
    elif missing:
        print(f"# 波动缺失 {len(missing)} 只，等权方法不受影响: {', '.join(missing)}", file=sys.stderr)
    print("# 假设：零相关、无交易成本、无个股上限；结果仅作研究模拟", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
