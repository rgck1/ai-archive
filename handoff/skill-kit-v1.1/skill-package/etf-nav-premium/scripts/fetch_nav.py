#!/usr/bin/env python3
"""拉取 ETF 单位净值/累计净值与场内价，计算折溢价率。纯标准库实现。"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

UA = {"User-Agent": "Mozilla/5.0"}
NAV_HOSTS = ("http://fund.eastmoney.com", "https://fund.eastmoney.com")
QUOTE_URL = "http://qt.gtimg.cn/q="


def http_get(url: str, timeout: float, encoding: str = "utf-8") -> str:
    req = urllib.request.Request(url, headers=UA)
    return urllib.request.urlopen(req, timeout=timeout).read().decode(encoding, "replace")


def fetch_fund_js(code: str, timeout: float) -> str:
    last: Optional[Exception] = None
    for host in NAV_HOSTS:
        try:
            return http_get(f"{host}/pingzhongdata/{code}.js", timeout)
        except Exception as exc:  # noqa: BLE001
            last = exc
    raise RuntimeError(f"净值接口不可用: {last}")


def parse_var(text: str, name: str) -> Optional[str]:
    pattern = r"var\s+" + re.escape(name) + r"\s*=\s*(\[.*?\]|\"[^\"]*\")\s*;"
    match = re.search(pattern, text, re.S)
    return match.group(1) if match else None


def ms_to_date(ms: Any) -> Optional[str]:
    try:
        return datetime.fromtimestamp(float(ms) / 1000, tz=timezone.utc).date().isoformat()
    except (TypeError, ValueError, OSError):
        return None


def quote_prefix(code: str) -> str:
    return "sh" if code[0] in "569" else "sz"


def fetch_quote(code: str, timeout: float) -> Dict[str, Any]:
    symbol = quote_prefix(code) + code
    text = http_get(QUOTE_URL + symbol, timeout, encoding="gbk")
    for seg in text.split(";"):
        seg = seg.strip()
        if not seg.startswith("v_") or "=" not in seg:
            continue
        key, val = seg.split("=", 1)
        if key[2:] != symbol:
            continue
        parts = val.strip().strip('"').split("~")
        if len(parts) < 32:
            break
        try:
            price = float(parts[3])
        except ValueError:
            price = None
        return {"price": price, "time": parts[30], "source": "腾讯实时行情 qt.gtimg.cn"}
    return {"price": None, "time": "", "source": "腾讯实时行情 qt.gtimg.cn"}


def fetch_one(code: str, timeout: float) -> Dict[str, Any]:
    row: Dict[str, Any] = {
        "code": code,
        "fund_name": "待核实",
        "nav_date": None,
        "unit_nav": None,
        "cumulative_nav": None,
        "quote_time": "",
        "quote_date": None,
        "price": None,
        "premium_pct": None,
        "alignment": "待核实",
        "status": "待核实",
        "nav_source": "东方财富 pingzhongdata",
        "price_source": "腾讯实时行情",
        "note": "",
    }
    try:
        js = fetch_fund_js(code, timeout)
        name_raw = parse_var(js, "fS_name")
        if name_raw:
            row["fund_name"] = name_raw.strip('"')
        net_raw = parse_var(js, "Data_netWorthTrend")
        ac_raw = parse_var(js, "Data_ACWorthTrend")
        net = json.loads(net_raw) if net_raw else []
        ac = json.loads(ac_raw) if ac_raw else []
        if net:
            last = net[-1]
            row["unit_nav"] = float(last.get("y")) if last.get("y") is not None else None
            row["nav_date"] = ms_to_date(last.get("x"))
        if ac:
            last_ac = ac[-1]
            if isinstance(last_ac, (list, tuple)) and len(last_ac) >= 2:
                row["cumulative_nav"] = float(last_ac[1])
                if not row["nav_date"]:
                    row["nav_date"] = ms_to_date(last_ac[0])
    except Exception as exc:  # noqa: BLE001
        row["note"] = f"净值取数失败: {exc}"

    try:
        quote = fetch_quote(code, timeout)
        row["price"] = quote["price"]
        row["quote_time"] = quote["time"]
        row["quote_date"] = quote["time"][:8] if len(quote["time"]) >= 8 else None
        if row["quote_date"] and len(row["quote_date"]) == 8:
            row["quote_date"] = f"{row['quote_date'][:4]}-{row['quote_date'][4:6]}-{row['quote_date'][6:]}"
    except Exception as exc:  # noqa: BLE001
        row["note"] = (row["note"] + "；" if row["note"] else "") + f"行情取数失败: {exc}"

    if row["unit_nav"] and row["price"] and row["unit_nav"] > 0:
        row["premium_pct"] = (row["price"] - row["unit_nav"]) / row["unit_nav"] * 100
        if row["nav_date"] and row["quote_date"]:
            row["alignment"] = "同日" if row["nav_date"] == row["quote_date"] else "跨日近似（净值T+1）"
        else:
            row["alignment"] = "日期缺失（近似）"
        row["status"] = "正常"
    else:
        row["alignment"] = "待核实"
        row["status"] = "待核实"
    return row


def fmt(value: Optional[float], digits: int = 4) -> str:
    return "-" if value is None else f"{value:.{digits}f}"


def print_table(rows: List[Dict[str, Any]]) -> None:
    headers = ["代码", "名称", "净值日期", "单位净值", "累计净值", "场内价", "折溢价%", "对齐", "状态"]
    print("\t".join(headers))
    for r in rows:
        print("\t".join([
            r["code"], r["fund_name"], r["nav_date"] or "-", fmt(r["unit_nav"]), fmt(r["cumulative_nav"]),
            fmt(r["price"]), fmt(r["premium_pct"]), r["alignment"], r["status"],
        ]))


def main() -> int:
    ap = argparse.ArgumentParser(description="ETF 净值与折溢价查询")
    ap.add_argument("codes", nargs="+", help="ETF 基金代码，如 510300 159919")
    ap.add_argument("--json", dest="json_path", help="将完整结果写入 JSON 文件")
    ap.add_argument("--timeout", type=float, default=8.0)
    args = ap.parse_args()

    codes = []
    for raw in args.codes:
        digits = re.sub(r"\D", "", raw)
        if len(digits) == 6 and digits not in codes:
            codes.append(digits)
        else:
            print(f"跳过无效代码: {raw}", file=sys.stderr)
    if not codes:
        print("没有有效代码", file=sys.stderr)
        return 2

    rows = [fetch_one(code, args.timeout) for code in codes]
    if args.json_path:
        with open(args.json_path, "w", encoding="utf-8") as fh:
            json.dump(rows, fh, ensure_ascii=False, indent=2)
        print(f"已写入 {args.json_path}")
    print_table(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
