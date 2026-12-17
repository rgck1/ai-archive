#!/usr/bin/env python3
"""批量拉取腾讯实时行情，输出统一字段表。纯标准库实现。"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from typing import Any, Dict, List, Optional


def norm_code(raw: str) -> Optional[str]:
    s = raw.strip().lower()
    if re.fullmatch(r"(sh|sz|bj)\d{6}", s):
        return s
    digits = re.sub(r"\D", "", s)
    if len(digits) != 6:
        return None
    if digits[0] in "69":
        return "sh" + digits
    if digits[0] in "0123":
        return "sz" + digits
    if digits[0] in "48":
        return "bj" + digits
    return "sh" + digits


def session_of(ts: str) -> str:
    if len(ts) < 12 or not ts.isdigit():
        return "未知"
    minutes = int(ts[8:10]) * 60 + int(ts[10:12])
    if minutes < 9 * 60 + 30:
        return "盘前"
    if 11 * 60 + 30 <= minutes < 13 * 60:
        return "午间休市"
    if minutes <= 15 * 60:
        return "盘中"
    return "盘后"


def as_float(value: str) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def fetch(codes: List[str], timeout: float = 8.0) -> List[Dict[str, Any]]:
    url = "http://qt.gtimg.cn/q=" + ",".join(codes)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    text = urllib.request.urlopen(req, timeout=timeout).read().decode("gbk", "replace")

    rows: List[Dict[str, Any]] = []
    for seg in text.split(";"):
        seg = seg.strip()
        if not seg.startswith("v_") or "=" not in seg:
            continue
        key, val = seg.split("=", 1)
        code = key[2:]
        parts = val.strip().strip('"').split("~")
        if len(parts) < 38:
            continue

        ts = parts[30] if len(parts) > 30 else ""
        price = as_float(parts[3])
        prev = as_float(parts[4])
        volume = as_float(parts[6]) or as_float(parts[36]) or 0.0
        status = "正常"
        if volume == 0 and price is not None and prev is not None and abs(price - prev) < 1e-9:
            status = "停牌/无成交"

        rows.append(
            {
                "code": code,
                "name": parts[1],
                "market": code[:2].upper(),
                "status": status,
                "session": session_of(ts),
                "price": price,
                "change": as_float(parts[31]),
                "pct_chg": as_float(parts[32]),
                "open": as_float(parts[5]),
                "preclose": prev,
                "high": as_float(parts[33]),
                "low": as_float(parts[34]),
                "volume_hand": volume,
                "amount_wan": as_float(parts[37]),
                "turnover_pct": as_float(parts[38]) if len(parts) > 38 else None,
                "volume_ratio": as_float(parts[49]) if len(parts) > 49 else None,
                "amplitude_pct": as_float(parts[43]) if len(parts) > 43 else None,
                "quote_time": ts,
                "source": "腾讯实时行情 qt.gtimg.cn",
                "adjust": "不复权快照",
            }
        )
    return rows


def fmt(value: Optional[float], digits: int = 3) -> str:
    return "-" if value is None else f"{value:.{digits}f}"


def print_table(rows: List[Dict[str, Any]]) -> None:
    headers = ["代码", "名称", "状态", "现价", "涨跌幅%", "成交量(手)", "成交额(万)", "换手%", "量比", "数据时间"]
    print("\t".join(headers))
    for r in rows:
        print(
            "\t".join(
                [
                    r["code"],
                    r["name"],
                    r["status"],
                    fmt(r["price"], 2),
                    fmt(r["pct_chg"], 2),
                    fmt(r["volume_hand"], 0),
                    fmt(r["amount_wan"], 0),
                    fmt(r["turnover_pct"], 2),
                    fmt(r["volume_ratio"], 2),
                    r["quote_time"],
                ]
            )
        )


def main() -> int:
    ap = argparse.ArgumentParser(description="批量拉取腾讯实时行情")
    ap.add_argument("codes", nargs="+", help="代码列表，如 600000 sh600000 510300")
    ap.add_argument("--json", dest="json_path", help="将完整字段写入 JSON 文件")
    ap.add_argument("--timeout", type=float, default=8.0, help="请求超时秒数")
    args = ap.parse_args()

    normalized: List[str] = []
    seen = set()
    for raw in args.codes:
        code = norm_code(raw)
        if code is None:
            print(f"跳过无法识别的代码: {raw}", file=sys.stderr)
            continue
        if code not in seen:
            seen.add(code)
            normalized.append(code)
    if not normalized:
        print("没有可查询的代码", file=sys.stderr)
        return 2

    try:
        rows = fetch(normalized, args.timeout)
    except Exception as exc:  # noqa: BLE001 - 明确告知取数失败
        print(f"取数失败: {exc}", file=sys.stderr)
        return 1

    got = {r["code"] for r in rows}
    for code in normalized:
        if code not in got:
            rows.append(
                {
                    "code": code,
                    "name": "取数失败",
                    "market": code[:2].upper(),
                    "status": "取数失败",
                    "session": "未知",
                    "price": None,
                    "change": None,
                    "pct_chg": None,
                    "open": None,
                    "preclose": None,
                    "high": None,
                    "low": None,
                    "volume_hand": None,
                    "amount_wan": None,
                    "turnover_pct": None,
                    "volume_ratio": None,
                    "amplitude_pct": None,
                    "quote_time": "",
                    "source": "腾讯实时行情 qt.gtimg.cn",
                    "adjust": "不复权快照",
                }
            )

    if args.json_path:
        with open(args.json_path, "w", encoding="utf-8") as fh:
            json.dump(rows, fh, ensure_ascii=False, indent=2)
        print(f"已写入 {args.json_path}")
    print_table(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
