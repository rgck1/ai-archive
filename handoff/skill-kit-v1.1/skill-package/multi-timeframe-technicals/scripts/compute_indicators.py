#!/usr/bin/env python3
"""按日/周/月/分钟计算技术指标表。纯标准库实现。"""
from __future__ import annotations

import argparse
import csv
import re
import statistics
import sys
from datetime import datetime
from typing import Any, Dict, List, Optional

REQUIRED = ("date", "open", "high", "low", "close", "volume")
OUTPUT_COLS = [
    "date", "close",
    "MA5", "MA10", "MA20", "MA60",
    "EMA12", "EMA26", "DIF", "DEA", "MACD_HIST",
    "RSI14", "BOLL_MID", "BOLL_UP", "BOLL_LOW", "ATR14",
    "freq", "adjust",
]


def norm_date(value: str) -> str:
    s = value.strip()
    if ":" in s:
        return s.replace("T", " ")
    digits = re.sub(r"\D", "", s)
    if len(digits) == 8:
        return f"{digits[:4]}-{digits[4:6]}-{digits[6:]}"
    return s


def read_rows(path: str) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        headers = {h.strip().lower(): h for h in (reader.fieldnames or [])}
        missing = [c for c in REQUIRED if c not in headers]
        if missing:
            raise ValueError(f"CSV 缺少字段: {', '.join(missing)}")
        for raw in reader:
            try:
                row = {
                    "date": norm_date(raw[headers["date"]]),
                    "open": float(raw[headers["open"]]),
                    "high": float(raw[headers["high"]]),
                    "low": float(raw[headers["low"]]),
                    "close": float(raw[headers["close"]]),
                    "volume": float(raw[headers["volume"]]),
                }
            except (TypeError, ValueError):
                continue
            rows.append(row)
    rows.sort(key=lambda r: r["date"])
    if not rows:
        raise ValueError("没有可计算的有效行")
    return rows


def resample(rows: List[Dict[str, Any]], freq: str) -> List[Dict[str, Any]]:
    if freq in ("daily", "minute"):
        return rows
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for row in rows:
        day = row["date"][:10]
        dt = datetime.strptime(day, "%Y-%m-%d").date()
        if freq == "weekly":
            iso = dt.isocalendar()
            key = f"{iso.year}-W{iso.week:02d}"
        elif freq == "monthly":
            key = day[:7]
        else:
            raise ValueError(f"未知周期: {freq}")
        groups.setdefault(key, []).append(row)
    out: List[Dict[str, Any]] = []
    for key in sorted(groups):
        g = groups[key]
        out.append({
            "date": key,
            "open": g[0]["open"],
            "high": max(x["high"] for x in g),
            "low": min(x["low"] for x in g),
            "close": g[-1]["close"],
            "volume": sum(x["volume"] for x in g),
        })
    return out


def sma(values: List[float], n: int) -> List[Optional[float]]:
    out: List[Optional[float]] = []
    run = 0.0
    for i, v in enumerate(values):
        run += v
        if i >= n:
            run -= values[i - n]
        out.append(run / n if i >= n - 1 else None)
    return out


def ema(values: List[float], n: int) -> List[float]:
    alpha = 2.0 / (n + 1)
    out: List[float] = []
    prev: Optional[float] = None
    for v in values:
        prev = v if prev is None else alpha * v + (1 - alpha) * prev
        out.append(prev)
    return out


def rsi(values: List[float], n: int = 14) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(values)
    if len(values) <= n:
        return out
    gains = [max(values[i] - values[i - 1], 0.0) for i in range(1, len(values))]
    losses = [max(values[i - 1] - values[i], 0.0) for i in range(1, len(values))]
    avg_gain = sum(gains[:n]) / n
    avg_loss = sum(losses[:n]) / n

    def to_rsi(g: float, l: float) -> float:
        return 100.0 if l == 0 else 100.0 - 100.0 / (1.0 + g / l)

    out[n] = to_rsi(avg_gain, avg_loss)
    for i in range(n + 1, len(values)):
        avg_gain = (avg_gain * (n - 1) + gains[i - 1]) / n
        avg_loss = (avg_loss * (n - 1) + losses[i - 1]) / n
        out[i] = to_rsi(avg_gain, avg_loss)
    return out


def boll(values: List[float], n: int = 20, k: float = 2.0):
    mid = sma(values, n)
    upper: List[Optional[float]] = [None] * len(values)
    lower: List[Optional[float]] = [None] * len(values)
    for i in range(n - 1, len(values)):
        sd = statistics.pstdev(values[i - n + 1:i + 1])
        upper[i] = mid[i] + k * sd
        lower[i] = mid[i] - k * sd
    return mid, upper, lower


def atr(rows: List[Dict[str, Any]], n: int = 14) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(rows)
    trs: List[float] = []
    prev_close: Optional[float] = None
    for row in rows:
        if prev_close is None:
            tr = row["high"] - row["low"]
        else:
            tr = max(
                row["high"] - row["low"],
                abs(row["high"] - prev_close),
                abs(row["low"] - prev_close),
            )
        trs.append(tr)
        prev_close = row["close"]
    if len(trs) < n:
        return out
    avg = sum(trs[:n]) / n
    out[n - 1] = avg
    for i in range(n, len(trs)):
        avg = (avg * (n - 1) + trs[i]) / n
        out[i] = avg
    return out


def compute(rows: List[Dict[str, Any]], freq: str, adjust: str) -> List[Dict[str, Any]]:
    closes = [r["close"] for r in rows]
    ma5, ma10, ma20, ma60 = sma(closes, 5), sma(closes, 10), sma(closes, 20), sma(closes, 60)
    e12, e26 = ema(closes, 12), ema(closes, 26)
    dif = [a - b for a, b in zip(e12, e26)]
    dea = ema(dif, 9)
    hist = [2 * (a - b) for a, b in zip(dif, dea)]
    rsi14 = rsi(closes, 14)
    boll_mid, boll_up, boll_low = boll(closes, 20, 2.0)
    atr14 = atr(rows, 14)

    out = []
    for i, row in enumerate(rows):
        out.append({
            "date": row["date"],
            "close": row["close"],
            "MA5": ma5[i], "MA10": ma10[i], "MA20": ma20[i], "MA60": ma60[i],
            "EMA12": e12[i], "EMA26": e26[i], "DIF": dif[i], "DEA": dea[i],
            "MACD_HIST": hist[i], "RSI14": rsi14[i],
            "BOLL_MID": boll_mid[i], "BOLL_UP": boll_up[i], "BOLL_LOW": boll_low[i],
            "ATR14": atr14[i], "freq": freq, "adjust": adjust,
        })
    return out


def fmt(value: Optional[float]) -> str:
    return "-" if value is None else f"{value:.4f}"


def main() -> int:
    ap = argparse.ArgumentParser(description="按周期计算 OHLCV 技术指标")
    ap.add_argument("csv_path", help="输入 CSV，需含 date,open,high,low,close,volume")
    ap.add_argument("--freq", choices=["daily", "weekly", "monthly", "minute"], default="daily")
    ap.add_argument("--adjust", default="unknown", help="复权口径标签，如 qfq/raw/hfq")
    ap.add_argument("--out", help="输出 CSV 路径；不填则打印到 stdout")
    args = ap.parse_args()

    try:
        rows = read_rows(args.csv_path)
        sampled = resample(rows, args.freq)
        result = compute(sampled, args.freq, args.adjust)
    except Exception as exc:  # noqa: BLE001
        print(f"计算失败: {exc}", file=sys.stderr)
        return 1

    if args.out:
        with open(args.out, "w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=OUTPUT_COLS)
            writer.writeheader()
            for row in result:
                writer.writerow({k: fmt(v) if isinstance(v, float) or v is None else v for k, v in row.items()})
        print(f"已写入 {args.out}（{len(result)} 行，区间 {result[0]['date']} ~ {result[-1]['date']}）")
    else:
        print("\t".join(OUTPUT_COLS))
        for row in result:
            print("\t".join(fmt(row[c]) if isinstance(row[c], float) or row[c] is None else str(row[c]) for c in OUTPUT_COLS))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
