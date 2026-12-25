#!/usr/bin/env python3
"""按选股/择时、行业、风格维度汇总交易贡献。纯标准库实现。"""
from __future__ import annotations

import argparse
import csv
import json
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


def group_sum(rows: List[Dict[str, Any]], key: str, metric: str) -> Dict[str, float]:
    out: Dict[str, float] = {}
    for r in rows:
        name = (r.get(key) or "").strip()
        if not name:
            continue
        value = r.get(metric)
        if value is None:
            continue
        out[name] = out.get(name, 0.0) + value
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="策略收益归因（简化汇总）")
    ap.add_argument("--trades", required=True, help="交易明细 CSV")
    ap.add_argument("--out", help="输出 JSON 路径")
    args = ap.parse_args()

    rows: List[Dict[str, Any]] = []
    try:
        with open(args.trades, "r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            fields = set(reader.fieldnames or [])
            metric = "pnl" if "pnl" in fields else ("return_pct" if "return_pct" in fields else "")
            if not metric:
                print("交易表需含 pnl 或 return_pct 字段", file=sys.stderr)
                return 1
            for raw in reader:
                rows.append({
                    "code": (raw.get("code") or "").strip(),
                    "source": (raw.get("source") or "").strip(),
                    "industry": (raw.get("industry") or "").strip(),
                    "style": (raw.get("style") or "").strip(),
                    metric: fnum(raw.get(metric)),
                })
    except Exception as exc:  # noqa: BLE001
        print(f"读取失败: {exc}", file=sys.stderr)
        return 1

    result: Dict[str, Any] = {
        "metric": metric,
        "sample_count": len(rows),
        "assumptions": [
            "本表为事后汇总，不等于因果归因",
            "使用 pnl 时为金额贡献；使用 return_pct 时为收益率之和近似",
            "未包含交易成本以外的基准与交互项分解",
        ],
        "by_source": group_sum(rows, "source", metric) if any(r["source"] for r in rows) else "未计算",
        "by_industry": group_sum(rows, "industry", metric) if any(r["industry"] for r in rows) else "未计算",
        "by_style": group_sum(rows, "style", metric) if any(r["style"] for r in rows) else "未计算",
    }

    if args.out:
        Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"已写入 {args.out}")

    print(f"# 样本 {len(rows)} 笔；口径 {metric}（{'金额' if metric == 'pnl' else '收益率之和近似'}）")
    for key in ("by_source", "by_industry", "by_style"):
        value = result[key]
        if value == "未计算":
            print(f"{key}: 未计算（字段缺失）")
        else:
            print(f"{key}: " + "; ".join(f"{k}={v:.4f}" for k, v in sorted(value.items(), key=lambda x: -x[1])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
