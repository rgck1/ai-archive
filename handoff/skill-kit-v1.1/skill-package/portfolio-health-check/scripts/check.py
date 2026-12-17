#!/usr/bin/env python3
"""本地持仓风险自查：集中度、HHI、回撤与波动。纯标准库实现。"""
from __future__ import annotations

import argparse
import csv
import json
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


def read_holdings(path: str) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        for raw in csv.DictReader(fh):
            mv = fnum(raw.get("market_value"))
            if mv is None:
                shares, price = fnum(raw.get("shares")), fnum(raw.get("price"))
                mv = shares * price if shares is not None and price is not None else None
            if mv is None or mv <= 0:
                continue
            rows.append({
                "code": (raw.get("code") or "").strip(),
                "name": (raw.get("name") or "").strip(),
                "industry": (raw.get("industry") or "").strip(),
                "mv": mv,
            })
    if not rows:
        raise ValueError("没有有效持仓市值，需提供 market_value 或 shares+price")
    return rows


def read_history(path: str) -> List[float]:
    pairs: List[tuple] = []
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        for raw in csv.DictReader(fh):
            v = fnum(raw.get("value"))
            if v is not None and v > 0:
                pairs.append(((raw.get("date") or "").strip(), v))
    pairs.sort(key=lambda x: x[0])
    return [v for _, v in pairs]


def risk_from_history(values: List[float]) -> Dict[str, Any]:
    if len(values) < 2:
        return {"max_drawdown": None, "ann_vol_pct": None, "current_drawdown": None, "dd_pct_rank": None}
    rets = [values[i] / values[i - 1] - 1 for i in range(1, len(values))]
    peak = values[0]
    dds: List[float] = []
    for v in values:
        peak = max(peak, v)
        dds.append(v / peak - 1)
    current = dds[-1]
    rank = sum(1 for d in dds if d <= current) / len(dds) * 100
    return {
        "max_drawdown": min(dds),
        "ann_vol_pct": statistics.pstdev(rets) * math.sqrt(242) * 100,
        "current_drawdown": current,
        "dd_pct_rank": rank,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="持仓风险自查")
    ap.add_argument("--holdings", required=True, help="持仓 CSV：code,name,market_value 或 shares,price")
    ap.add_argument("--history", help="组合净值 CSV：date,value（可选）")
    ap.add_argument("--out", help="输出 JSON 路径")
    args = ap.parse_args()

    try:
        rows = read_holdings(args.holdings)
    except Exception as exc:  # noqa: BLE001
        print(f"读取持仓失败: {exc}", file=sys.stderr)
        return 1

    total = sum(r["mv"] for r in rows)
    for r in rows:
        r["weight"] = r["mv"] / total
    rows.sort(key=lambda r: r["weight"], reverse=True)
    weights = [r["weight"] for r in rows]
    hhi = sum(w * w for w in weights)

    industries: Dict[str, float] = {}
    has_industry = any(r["industry"] for r in rows)
    if has_industry:
        for r in rows:
            if r["industry"]:
                industries[r["industry"]] = industries.get(r["industry"], 0) + r["weight"]
        top_industry = max(industries.items(), key=lambda x: x[1]) if industries else ("未标注", None)
    else:
        top_industry = ("未计算", None)

    risk = {"max_drawdown": None, "ann_vol_pct": None, "current_drawdown": None, "dd_pct_rank": None}
    history_status = "未提供"
    if args.history:
        try:
            values = read_history(args.history)
            risk = risk_from_history(values)
            history_status = f"已提供 {len(values)} 点" if len(values) >= 2 else "点数不足"
        except Exception as exc:  # noqa: BLE001
            history_status = f"读取失败: {exc}"

    result = {
        "total_market_value": total,
        "holding_count": len(rows),
        "top1_weight": weights[0],
        "top3_weight": sum(weights[:3]),
        "hhi": hhi,
        "effective_holdings": 1 / hhi if hhi > 0 else None,
        "top1_name": rows[0]["name"] or rows[0]["code"],
        "top_industry": top_industry[0],
        "top_industry_weight": top_industry[1],
        "history_status": history_status,
        **risk,
        "holdings": rows,
    }

    if args.out:
        Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"已写入 {args.out}")

    print(f"# 持仓 {len(rows)} 只，总市值 {total:.2f}，HHI {hhi:.4f}，有效持仓 {result['effective_holdings']:.2f}")
    print(f"第一大: {result['top1_name']} {result['top1_weight']:.2%}；前三权重 {result['top3_weight']:.2%}")
    print(f"行业集中度: {top_industry[0]} {('%.2f%%' % (top_industry[1] * 100)) if top_industry[1] is not None else '未计算'}")
    print(f"净值序列: {history_status}；最大回撤 {risk['max_drawdown'] if risk['max_drawdown'] is None else format(risk['max_drawdown'], '.4f')}；年化波动 {risk['ann_vol_pct'] if risk['ann_vol_pct'] is None else format(risk['ann_vol_pct'], '.2f')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
