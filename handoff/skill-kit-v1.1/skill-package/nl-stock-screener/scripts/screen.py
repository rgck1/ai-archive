#!/usr/bin/env python3
"""在底稿 CSV 上安全求值中文/英文条件表达式，输出股票池。纯标准库实现。"""
from __future__ import annotations

import argparse
import ast
import csv
import re
import sys
from pathlib import Path
from typing import Any, Dict, List

ALIASES: Dict[str, str] = {
    "pe_ttm": "pe_ttm", "PE": "pe_ttm", "pe": "pe_ttm", "市盈率": "pe_ttm",
    "pb_mrq": "pb_mrq", "PB": "pb_mrq", "pb": "pb_mrq", "市净率": "pb_mrq",
    "roe_pct": "roe_pct", "ROE": "roe_pct", "roe": "roe_pct", "净资产收益率": "roe_pct",
    "revenue_yoy_pct": "revenue_yoy_pct", "营收增速": "revenue_yoy_pct", "营业收入增速": "revenue_yoy_pct",
    "netprofit_yoy_pct": "netprofit_yoy_pct", "净利润增速": "netprofit_yoy_pct",
    "dividend_yield_pct": "dividend_yield_pct", "股息率": "dividend_yield_pct",
    "total_mcap_yi": "total_mcap_yi", "总市值": "total_mcap_yi", "市值": "total_mcap_yi",
    "ann_vol_60d_pct": "ann_vol_60d_pct", "波动率": "ann_vol_60d_pct", "年化波动率": "ann_vol_60d_pct",
    "vol_ratio_5_20": "vol_ratio_5_20", "量比": "vol_ratio_5_20",
    "holder_num_chg_pct": "holder_num_chg_pct", "股东户数变化": "holder_num_chg_pct",
    "debt_asset_ratio": "debt_asset_ratio", "资产负债率": "debt_asset_ratio",
    "gross_margin_pct": "gross_margin_pct", "毛利率": "gross_margin_pct",
    "ret_20d_pct": "ret_20d_pct", "20日涨跌幅": "ret_20d_pct",
    "code": "code", "代码": "code", "name": "name", "名称": "name",
}

ALLOWED_NODES = (
    ast.Expression, ast.BoolOp, ast.BinOp, ast.UnaryOp, ast.Compare,
    ast.Name, ast.Load, ast.Constant, ast.And, ast.Or, ast.Not,
    ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE,
    ast.Add, ast.Sub, ast.Mult, ast.Div, ast.USub, ast.UAdd,
)


def normalize(expr: str) -> str:
    expr = expr.replace("且", " and ").replace("或", " or ")
    expr = expr.replace("&&", " and ").replace("||", " or ")
    for src in sorted(ALIASES, key=len, reverse=True):
        expr = re.sub(rf"(?<![A-Za-z0-9_]){re.escape(src)}(?![A-Za-z0-9_])", ALIASES[src], expr)
    return expr


def parse(expr: str) -> ast.Expression:
    tree = ast.parse(expr, mode="eval")
    for node in ast.walk(tree):
        if not isinstance(node, ALLOWED_NODES):
            raise ValueError(f"表达式含不允许的语法节点: {type(node).__name__}")
    return tree


def fields_of(tree: ast.Expression) -> List[str]:
    return sorted({n.id for n in ast.walk(tree) if isinstance(n, ast.Name)})


def to_number(value: str) -> Any:
    s = (value or "").strip()
    if s == "":
        return None
    try:
        return float(s)
    except ValueError:
        return s


def main() -> int:
    ap = argparse.ArgumentParser(description="按条件表达式筛选股票池")
    ap.add_argument("--csv", required=True, help="底稿 CSV 路径")
    ap.add_argument("--expr", required=True, help='条件表达式，如 "PE>0 and PE<20 and ROE>10"')
    ap.add_argument("--out", help="输出 CSV 路径")
    ap.add_argument("--limit", type=int, default=200, help="最多输出条数")
    args = ap.parse_args()

    try:
        expr = normalize(args.expr)
        tree = parse(expr)
        fields = fields_of(tree)
        if not fields:
            raise ValueError("表达式未引用任何字段")
        code = compile(tree, "<expr>", "eval")
    except Exception as exc:  # noqa: BLE001
        print(f"表达式无效: {exc}", file=sys.stderr)
        return 2

    rows: List[Dict[str, Any]] = []
    missing = 0
    try:
        with open(args.csv, "r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            header = reader.fieldnames or []
            if not header:
                print("CSV 为空或无表头", file=sys.stderr)
                return 2
            unknown = [f for f in fields if f not in header and f not in ("code", "name")]
            if unknown:
                print(f"CSV 缺少表达式引用的字段: {', '.join(unknown)}；当前表头: {header}", file=sys.stderr)
                return 2
            for raw in reader:
                env = {k: (v if k in ("code", "name") else to_number(v)) for k, v in raw.items()}
                if any(env.get(f) is None for f in fields):
                    missing += 1
                    continue
                try:
                    hit = eval(code, {"__builtins__": {}}, env)  # noqa: S307 - AST 白名单已校验
                except Exception:  # noqa: BLE001 - 类型不兼容视为未命中
                    continue
                if hit:
                    rows.append({f: env[f] for f in ["code", "name"] + [x for x in fields if x not in ("code", "name")]})
    except Exception as exc:  # noqa: BLE001
        print(f"读取 CSV 失败: {exc}", file=sys.stderr)
        return 1

    rows = rows[: args.limit]
    out_fields = ["code", "name"] + [f for f in fields if f not in ("code", "name")]
    if args.out:
        with open(args.out, "w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=out_fields)
            writer.writeheader()
            writer.writerows(rows)
        print(f"已写入 {args.out}")
    print("\t".join(out_fields))
    for row in rows:
        print("\t".join(str(row.get(f, "")) for f in out_fields))
    print(f"# 命中 {len(rows)} 只；字段缺失跳过 {missing} 只；归一化表达式: {expr}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
