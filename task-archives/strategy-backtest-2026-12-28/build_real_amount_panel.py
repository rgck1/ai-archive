#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
在既有 2817 只清洗池面板（hotmoney_panel_cache.pkl）上挂载 CSV 中已回补的真实成交额 amount。
严格保持股票池、交易日、OHLC、volume、pctChg 完全不变，仅新增 amount 列。
输出：hotmoney_panel_cache_real_amt.pkl（由 USE_REAL_AMOUNT=1 启用）
"""
from __future__ import annotations
import os, glob, time
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
BASE = ROOT / "hotmoney_panel_cache.pkl"
OUT = ROOT / "hotmoney_panel_cache_real_amt.pkl"
STOCK_DIR = ROOT / "output" / "wudim_data" / "mainboard_stocks"


def main():
    t0 = time.time()
    p = pd.read_pickle(BASE)
    codes = set(p["code"].astype(str))
    print(f"[base] {p.shape} codes={len(codes)}", flush=True)

    fs = [f for f in sorted(STOCK_DIR.glob("*_daily.csv")) if f.stem.split("_")[0] in codes]
    parts = []
    for f in fs:
        d = pd.read_csv(f, usecols=["date", "amount"])
        d["code"] = f.stem.split("_")[0]
        d["amount"] = pd.to_numeric(d["amount"], errors="coerce")
        parts.append(d)
    amt = pd.concat(parts, ignore_index=True)
    amt["date"] = pd.to_datetime(amt["date"], errors="coerce")
    amt = amt.dropna(subset=["date"])
    print(f"[csv] {len(amt)} rows from {len(fs)} files", flush=True)

    p = p.merge(amt[["date", "code", "amount"]], on=["date", "code"], how="left")
    ev = p[(p["date"] >= "2021-01-04") & (p["date"] <= "2026-12-24")]
    print(f"[real] rows={len(p)} eval={len(ev)} non-null={ev['amount'].notna().sum()} "
          f"rate={ev['amount'].notna().mean():.6f}", flush=True)
    ok = ev.dropna(subset=["amount"])
    proxy = ok["close"] * ok["volume"]
    r = proxy / ok["amount"].replace(0, np.nan)
    print("[ratio] proxy/real median=%.4f p10=%.4f p25=%.4f p90=%.4f | "
          "pass 3e7 real=%.2f%% proxy=%.2f%% | pass 5e7 real=%.2f%% proxy=%.2f%%" % (
              r.median(), r.quantile(.10), r.quantile(.25), r.quantile(.90),
              100 * (ok["amount"] >= 3e7).mean(), 100 * (proxy >= 3e7).mean(),
              100 * (ok["amount"] >= 5e7).mean(), 100 * (proxy >= 5e7).mean()), flush=True)
    tmp = OUT.with_suffix(".tmp")
    p.to_pickle(tmp)
    os.replace(tmp, OUT)
    print(f"[done] {OUT} ({OUT.stat().st_size/1e6:.1f} MB) elapsed={time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
