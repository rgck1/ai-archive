#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""每日同步快照 -> 回测 qfq 历史库增量合并器（P0-2 / P0-3 / 待确认2,9）。

关键发现（已实测）：新浪 hq.sinajs.cn 当日快照 date 字段为"同步日"，行情实为上一交易日收盘；
腾讯前复权日 K 接口可提供精确 qfq 增量，且与本地历史库 2026-12-22 逐字段一致。

规则：
1. 默认 --source tencent：按历史库每只标的代码拉取 beg..end 的 qfq 日线，
   只追加 date > 历史库 max(date) 的交易日，绝不覆盖历史行。
2. volume 量纲自动对齐：用历史库最后 20 日中位 volume 与源在历史库最后交易日的 volume
   计算比例（接近 100 则 ×100，接近 1 则 ×1），保证与文件既有量纲连续。
3. 校验：日期递增、OHLC 逻辑、涨跌幅不超过涨跌停阈值、价格与前收盘连续。
4. 生成逐文件回滚日志，异常不影响其它标的。
5. P0-4 除权漂移防护：合并前对比历史库最后5个重叠交易日与源同日收盘价比例；
   比例离散度>2% 判为源不同步并拒收；整体偏离1超1% 判为 qfq 基准漂移（除权/复权刷新），
   备份原文件后按原区间分段全历史重拉（腾讯 qfq 单次上限640条，按2年分段拼接）。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import requests

ROOT = Path("D:/新建文件夹/2026-12-18-21-58-36")
HIST = ROOT / "output" / "wudim_data"
ETF_DIR = HIST / "etf_universe"
STOCK_DIR = HIST / "mainboard_stocks"
DAILY = ROOT / "data_standardized" / "data" / "daily"
LOG_DIR = ROOT / "logs" / "data"
MERGE_LOG = LOG_DIR / "incremental_merge.log"
ROLLBACK_DIR = ROOT / "data_cleanup" / "merge_rollback"
TENCENT_URL = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
SINA_KLINE_URL = "https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData"
SINA_HEADERS = {"Referer": "https://finance.sina.com.cn", "User-Agent": "Mozilla/5.0"}


def log(msg: str) -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} - {msg}"
    print(line, flush=True)
    with MERGE_LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def sina_symbol(code: str) -> str:
    code = str(code).zfill(6)
    return ("sh" if code[0] in ("5", "6") or code.startswith("11") else "sz") + code


def fetch_qfq(code: str, beg: str, end: str, retries: int = 3,
              source: str = "tencent", count: int = 10) -> Optional[List[list]]:
    """返回统一格式 [date, open, close, high, low, volume] 的前复权日线。"""
    sym = sina_symbol(code)
    for att in range(retries):
        try:
            if source == "sina":
                r = requests.get(SINA_KLINE_URL, params={"symbol": sym, "scale": 240,
                                                         "ma": "no", "datalen": 6},
                                 headers=SINA_HEADERS, timeout=12)
                if r.status_code != 200:
                    continue
                js = r.json()
                if not isinstance(js, list):
                    return None
                rows = [[x["day"], x["open"], x["close"], x["high"], x["low"], x["volume"]]
                        for x in js if beg[:10] <= str(x["day"])[:10] <= end[:10]]
                return rows or None
            params = {"param": f"{sym},day,{beg},{end},{count},qfq"}
            r = requests.get(TENCENT_URL, params=params, timeout=12)
            if r.status_code != 200:
                continue
            d = r.json().get("data", {})
            if not isinstance(d, dict):
                continue
            rows = d.get(sym, {}).get("qfqday") or d.get(sym, {}).get("day")
            if rows:
                return rows
            return None
        except Exception:
            time.sleep(0.3 * (att + 1))
    return None


def fetch_qfq_full(code: str, beg: str, end: str) -> Optional[List[list]]:
    """P0-4：腾讯 qfq 单次最大 640 条，按 2 年一段拼接完整历史（区间与原文件对齐）。"""
    cur = pd.Timestamp(beg[:10])
    last = pd.Timestamp(end[:10])
    merged: Dict[str, list] = {}
    while cur <= last:
        seg_end = min(cur + timedelta(days=730), last)
        rows = fetch_qfq(code, cur.strftime("%Y-%m-%d"), seg_end.strftime("%Y-%m-%d"),
                         count=640, source="tencent")
        if rows:
            for r in rows:
                merged[str(r[0])[:10]] = r
        cur = seg_end + timedelta(days=1)
    return [merged[k] for k in sorted(merged)] if merged else None


def overlap_drift(df: pd.DataFrame, rows: List[list], tail_days: int = 5) -> Dict:
    """P0-4：对比历史库最后若干交易日与源同日收盘价比例，检测 qfq 基准漂移。

    返回 {"status": "ok"|"overlap_mismatch"|"full_refresh", "median_ratio": float,
          "spread": float, "n": int}
    - 重叠比例离散度 > 2%：源与历史不同步，保守拒收；
    - 重叠比例中位数偏离 1 超过 1%：整体 qfq 基准漂移（除权/复权刷新），需全历史重拉。
    """
    hist = {str(d)[:10]: float(c) for d, c in zip(df["date"].tail(tail_days),
                                                 pd.to_numeric(df["close"].tail(tail_days), errors="coerce"))
            if pd.notna(c) and float(c) > 0}
    src = {str(r[0])[:10]: float(r[2]) for r in rows
           if str(r[0])[:10] in hist and pd.notna(float(r[2])) and float(r[2]) > 0}
    common = sorted(set(hist) & set(src))
    if len(common) < 2:
        return {"status": "ok", "median_ratio": 1.0, "spread": 0.0, "n": len(common)}
    ratios = np.array([src[d] / hist[d] for d in common], dtype=float)
    med = float(np.median(ratios))
    spread = float((ratios.max() - ratios.min()) / med) if med > 0 else 1.0
    if spread > 0.02:
        return {"status": "overlap_mismatch", "median_ratio": round(med, 6),
                "spread": round(spread, 6), "n": len(common)}
    if abs(med - 1.0) > 0.01:
        return {"status": "full_refresh", "median_ratio": round(med, 6),
                "spread": round(spread, 6), "n": len(common)}
    return {"status": "ok", "median_ratio": round(med, 6),
            "spread": round(spread, 6), "n": len(common)}


def refresh_full_history(kind: str, code: str, hist_path: Path, cols: List[str],
                         drift: Dict, dry_run: bool = False) -> Tuple[Dict, Optional[Dict]]:
    """P0-4：qfq 基准漂移时备份原文件并按原区间全历史重拉，原子替换。"""
    if dry_run:
        return {"code": code, "status": "would_full_refresh", "drift": drift}, None
    df = pd.read_csv(hist_path, encoding="utf-8-sig")
    orig_start, orig_end = str(df["date"].min())[:10], str(df["date"].max())[:10]
    rows = fetch_qfq_full(code, orig_start, datetime.now().strftime("%Y-%m-%d"))
    if not rows:
        return {"code": code, "status": "full_refresh_failed", "reason": "remote_no_data"}, None
    # 量纲对齐：用原文件最后20日中位 volume 与源同日 volume 比值
    src_map = {str(r[0])[:10]: float(r[5]) for r in rows}
    overlap = [(str(d)[:10], float(v)) for d, v in zip(df["date"].tail(20),
               pd.to_numeric(df["volume"].tail(20), errors="coerce"))
               if pd.notna(v) and v > 0 and str(d)[:10] in src_map and src_map[str(d)[:10]] > 0]
    vol_mult = 1.0
    if overlap:
        ratios = [hv / src_map[d] for d, hv in overlap]
        med = float(np.median(ratios))
        if 50 <= med <= 200:
            vol_mult = 100.0
        elif 0.005 <= med <= 0.02:
            vol_mult = 0.01
        elif 0.5 <= med <= 2.0:
            vol_mult = 1.0
    code_val = df.iloc[-1]["code"] if "code" in df.columns else code
    recs = []
    prev_close = np.nan
    for r in rows:
        try:
            d, op, cl, hi, lo = str(r[0])[:10], float(r[1]), float(r[2]), float(r[3]), float(r[4])
            vol = float(r[5]) * vol_mult
        except (ValueError, IndexError):
            continue
        if not all(np.isfinite(x) and x > 0 for x in (op, cl, hi, lo)):
            continue
        pct = (cl / prev_close - 1) * 100 if np.isfinite(prev_close) and prev_close > 0 else 0.0
        recs.append({"date": d, "code": code_val, "open": round(op, 4), "close": round(cl, 4),
                     "high": round(hi, 4), "low": round(lo, 4), "volume": round(vol, 2),
                     "pctChg": round(pct, 4), "preclose": round(prev_close, 4) if np.isfinite(prev_close) else "",
                     "adjustflag": "qfq"})
        prev_close = cl
    if not recs:
        return {"code": code, "status": "full_refresh_failed", "reason": "no_valid_rows"}, None
    ROLLBACK_DIR.mkdir(parents=True, exist_ok=True)
    backup = ROLLBACK_DIR / f"pre_refresh_{code}_{datetime.now():%Y%m%d_%H%M%S}.csv"
    shutil.copy2(hist_path, backup)
    out = pd.DataFrame(recs)[cols]
    tmp = hist_path.with_suffix(hist_path.suffix + ".tmp")
    out.to_csv(tmp, index=False, encoding="utf-8-sig")
    os.replace(tmp, hist_path)
    return ({"code": code, "status": "full_refresh", "drift": drift,
             "rows_before": len(df), "rows_after": len(out),
             "orig_start": orig_start, "orig_end": orig_end, "vol_mult": vol_mult,
             "backup": str(backup)},
            {"path": str(hist_path), "backup": str(backup), "full_refresh": True})


def merge_one(kind: str, code: str, hist_path: Path, beg: str, end: str,
              dry_run: bool = False, source: str = "tencent") -> Tuple[Dict, Optional[Dict]]:
    """返回 (状态, 回滚记录或None)。"""
    try:
        df = pd.read_csv(hist_path, encoding="utf-8-sig")
        if "date" not in df.columns:
            return {"code": code, "status": "non_standard_header"}, None
    except Exception as e:
        return {"code": code, "status": f"read_error:{type(e).__name__}"}, None

    df["date"] = df["date"].astype(str).str[:10]
    last_date = str(df["date"].max())
    rows = fetch_qfq(code, beg, end, source=source)
    if not rows:
        return {"code": code, "status": "remote_no_data", "last": last_date}, None

    # P0-4：qfq 基准漂移检测（仅对比历史库已有的重叠交易日）
    drift = overlap_drift(df, rows)
    if drift["status"] == "overlap_mismatch":
        return {"code": code, "status": "overlap_mismatch_rejected", "drift": drift}, None
    if drift["status"] == "full_refresh":
        return refresh_full_history(kind, code, hist_path, list(df.columns), drift, dry_run)

    new_rows = [r for r in rows if str(r[0])[:10] > last_date]
    if not new_rows:
        return {"code": code, "status": "up_to_date", "last": last_date}, None

    # 量纲自动对齐：以历史库最后20日中位 volume / 源在 last_date 的 volume 判定倍数
    src_on_last = [r for r in rows if str(r[0])[:10] == last_date]
    hist_v = pd.to_numeric(df["volume"].tail(20), errors="coerce").median()
    vol_mult = 1.0
    if src_on_last and np.isfinite(hist_v) and hist_v > 0:
        try:
            src_v = float(src_on_last[0][5])
            ratio = hist_v / src_v if src_v > 0 else 1.0
            if 50 <= ratio <= 200:
                vol_mult = 100.0
            elif 0.005 <= ratio <= 0.02:
                vol_mult = 0.01
            elif 0.5 <= ratio <= 2.0:
                vol_mult = 1.0
            else:
                vol_mult = 1.0  # 保守默认，记录于报告
        except (ValueError, IndexError):
            pass
    elif kind == "stock":
        vol_mult = 100.0

    cols = list(df.columns)
    prev_close = float(pd.to_numeric(df.iloc[-1]["close"], errors="coerce"))
    code_val = df.iloc[-1]["code"] if "code" in df.columns else code
    added, rb = [], []
    limit = 0.11 if kind == "etf" or code[0] in ("0", "3", "6") else 0.21
    for r in new_rows:
        try:
            d = str(r[0])[:10]
            op, cl, hi, lo = float(r[1]), float(r[2]), float(r[3]), float(r[4])
            vol = float(r[5]) * vol_mult
        except (ValueError, IndexError):
            continue
        if not all(np.isfinite(x) and x > 0 for x in (op, cl, hi, lo)):
            continue
        if not (lo <= min(op, cl) + 1e-6 and hi >= max(op, cl) - 1e-6):
            continue
        pct = (cl / prev_close - 1) * 100 if prev_close > 0 else 0.0
        if abs(pct / 100) > limit:
            return {"code": code, "status": "price_jump_rejected", "date": d,
                    "pct": round(pct, 2)}, None
        new_row = {
            "date": d, "code": code_val,
            "open": round(op, 4), "close": round(cl, 4),
            "high": round(hi, 4), "low": round(lo, 4),
            "volume": round(vol, 2), "pctChg": round(pct, 4),
            "preclose": round(prev_close, 4), "adjustflag": "qfq",
        }
        row = {c: new_row.get(c, "") for c in cols}
        added.append(row)
        rb.append({"path": str(hist_path), "row": row})
        prev_close = cl

    if not added:
        return {"code": code, "status": "no_valid_rows"}, None
    if dry_run:
        return {"code": code, "status": "would_append", "dates": [x["date"] for x in added],
                "vol_mult": vol_mult}, None
    with hist_path.open("a", encoding="utf-8", newline="") as f:
        f.write(pd.DataFrame(added)[cols].to_csv(index=False, header=False))
    return {"code": code, "status": "appended", "dates": [x["date"] for x in added],
            "vol_mult": vol_mult}, {"path": str(hist_path), "rows": rb}


def main():
    ap = argparse.ArgumentParser(description="每日 qfq 增量合并器")
    ap.add_argument("--beg", default="2026-12-22", help="拉取起始日（含）")
    ap.add_argument("--end", default="2026-12-24", help="拉取结束日（含）")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int, default=0, help="调试：最多处理N只")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--scope", choices=("all", "core"), default="all")
    ap.add_argument("--source", choices=("tencent", "sina"), default="tencent")
    ap.add_argument("--only-stale", action="store_true", help="仅处理最新日期 < end 的文件")
    args = ap.parse_args()

    def last_date_of(path: Path) -> str:
        with path.open("rb") as fh:
            fh.seek(0, 2)
            sz = fh.tell()
            fh.seek(max(0, sz - 600))
            tail = fh.read().decode("utf-8-sig", errors="ignore").strip().splitlines()[-1]
        return tail.split(",")[0].strip("\ufeff")[:10]

    tasks: List[Tuple[str, str, Path]] = []
    for kind, d in (("stock", STOCK_DIR), ("etf", ETF_DIR)):
        for f in sorted(d.glob("*_daily.csv" if kind == "stock" else "*.csv")):
            code = f.stem.split("_")[0] if kind == "stock" else f.stem
            if not code.isdigit():
                continue
            if args.only_stale:
                try:
                    if last_date_of(f) >= args.end[:10]:
                        continue
                except Exception:
                    continue
            tasks.append((kind, code, f))
    if args.scope == "core":
        import sys
        sys.path.insert(0, str(ROOT / "retail_bt"))
        from data import CORE_POOL
        keep = set(CORE_POOL)
        tasks = [t for t in tasks if t[1] in keep]
    if args.limit:
        tasks = tasks[:args.limit]

    log(f"开始合并: {len(tasks)} 只, 拉取区间 {args.beg}..{args.end}, dry_run={args.dry_run}")
    counts: Dict[str, int] = {}
    rollback_records: List[Dict] = []
    drift_events: List[Dict] = []
    appended_dates = set()
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(merge_one, k, c, p, args.beg, args.end, args.dry_run, args.source): (k, c)
                for k, c, p in tasks}
        done = 0
        for fut in as_completed(futs):
            done += 1
            try:
                res, rb = fut.result()
            except Exception as e:
                res, rb = {"code": futs[fut][1], "status": f"exception:{type(e).__name__}"}, None
            st = res["status"]
            counts[st] = counts.get(st, 0) + 1
            if rb:
                rollback_records.append(rb)
            if "drift" in res:
                drift_events.append({"code": futs[fut][1], "status": st, "drift": res["drift"]})
            for d in res.get("dates", []):
                appended_dates.add(d)
            if done % 500 == 0:
                log(f"进度 {done}/{len(tasks)}: {counts}")

    report = {"generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
              "beg": args.beg, "end": args.end, "dry_run": args.dry_run,
              "scope": args.scope, "source": args.source, "total": len(tasks),
              "counts": counts, "appended_dates": sorted(appended_dates),
              "drift_events": drift_events}
    if rollback_records and not args.dry_run:
        ROLLBACK_DIR.mkdir(parents=True, exist_ok=True)
        rb_file = ROLLBACK_DIR / f"rollback_{datetime.now():%Y%m%d_%H%M%S}.json"
        rb_file.write_text(json.dumps(rollback_records, ensure_ascii=False, default=str), encoding="utf-8")
        report["rollback_file"] = str(rb_file)
    (LOG_DIR / "incremental_merge_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"合并完成: {counts}; 新增交易日 {sorted(appended_dates)}")
    return report


if __name__ == "__main__":
    main()
