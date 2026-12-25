#!/usr/bin/env python3
"""按时间窗口匹配行情异动与候选事件。纯标准库实现，不做因果推断。"""
from __future__ import annotations

import argparse
import csv
import math
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional


def fnum(value: Optional[str]) -> Optional[float]:
    try:
        v = float(str(value).strip())
        return None if math.isnan(v) else v
    except (TypeError, ValueError):
        return None


def pdate(value: Optional[str]) -> Optional[datetime]:
    s = (value or "").strip()[:10]
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y%m%d"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description="行情异动与事件候选匹配")
    ap.add_argument("--events", required=True, help="事件 CSV：date,title,source；可选 time,code,url")
    ap.add_argument("--quotes", required=True, help="行情 CSV：date,code,pct_chg")
    ap.add_argument("--threshold", type=float, default=3.0, help="异动涨跌幅绝对值阈值 %%")
    ap.add_argument("--window", type=int, default=1, help="前后天数窗口")
    ap.add_argument("--out", help="输出 CSV 路径")
    args = ap.parse_args()

    events: List[Dict[str, Any]] = []
    try:
        with open(args.events, "r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            header = reader.fieldnames or []
            if "date" not in header or "title" not in header:
                need = [c for c in ("date", "title") if c not in header]
                print(f"事件文件缺少必需列: {', '.join(need)}；当前表头: {header}", file=sys.stderr)
                return 2
            for raw in reader:
                d = pdate(raw.get("date"))
                if d is None:
                    continue
                events.append({
                    "date": d, "code": (raw.get("code") or "").strip(),
                    "title": (raw.get("title") or "").strip(),
                    "source": (raw.get("source") or "").strip(),
                    "time": (raw.get("time") or "").strip(),
                    "url": (raw.get("url") or "待补充").strip(),
                })
    except Exception as exc:  # noqa: BLE001
        print(f"读取事件失败: {exc}", file=sys.stderr)
        return 1
    if not events:
        print("事件文件无有效记录（date 无法解析或文件为空）", file=sys.stderr)
        return 2

    rows: List[Dict[str, Any]] = []
    try:
        with open(args.quotes, "r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            header = reader.fieldnames or []
            missing_cols = [c for c in ("date", "code", "pct_chg") if c not in header]
            if missing_cols:
                print(f"行情文件缺少必需列: {', '.join(missing_cols)}；当前表头: {header}", file=sys.stderr)
                return 2
            quotes_n = 0
            for raw in reader:
                quotes_n += 1
                d = pdate(raw.get("date"))
                pct = fnum(raw.get("pct_chg"))
                code = (raw.get("code") or "").strip()
                if d is None or pct is None or abs(pct) < args.threshold:
                    continue
                candidates: List[Dict[str, Any]] = []
                for ev in events:
                    if ev["code"] and code and ev["code"] != code:
                        continue
                    delta = abs((ev["date"] - d).days)
                    if delta > args.window:
                        continue
                    confidence = "中" if delta == 0 else "低"
                    candidates.append({
                        "code": code, "quote_date": d.date().isoformat(), "pct_chg": pct,
                        "event_date": ev["date"].date().isoformat(), "event_time": ev["time"],
                        "event_title": ev["title"], "event_source": ev["source"],
                        "url": ev["url"], "confidence": confidence,
                        "note": "时间接近，可能相关；归因属推测，需核实原文",
                    })
                if candidates:
                    rows.extend(candidates)
                else:
                    rows.append({
                        "code": code, "quote_date": d.date().isoformat(), "pct_chg": pct,
                        "event_date": "", "event_time": "", "event_title": "无候选事件",
                        "event_source": "", "url": "", "confidence": "无",
                        "note": "窗口内未找到事件，不得编造原因",
                    })
    except Exception as exc:  # noqa: BLE001
        print(f"读取行情失败: {exc}", file=sys.stderr)
        return 1
    if quotes_n == 0:
        print("行情文件为空（无数据行）", file=sys.stderr)
        return 2

    fields = ["code", "quote_date", "pct_chg", "event_date", "event_time", "event_title",
              "event_source", "url", "confidence", "note"]
    if args.out:
        with open(args.out, "w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        print(f"已写入 {args.out}，异动 {len(rows)} 条")

    print("\t".join(fields))
    for r in rows:
        print("\t".join(str(r[f]) for f in fields))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
