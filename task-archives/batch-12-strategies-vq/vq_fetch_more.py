#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补拉 原油商品轮动 所需 3 只 LOF：501018 南方原油 / 160416 石油基金 / 161129 原油LOF易方达
不复权 OHLCV + 后复权收盘 → vq_data/{code}.csv（与原有文件同格式）"""
import time
from pathlib import Path

import akshare as ak
import pandas as pd

OUT = Path(__file__).parent / "vq_data"
CODES = open("_oil2/need_codes.txt").read().strip().split(",")


def sym(code):
    return ("sh" if code[0] == "5" else "sz") + code


def fetch(code, adjust, tries=4):
    last = None
    for i in range(tries):
        try:
            df = ak.stock_zh_a_hist_tx(symbol=sym(code), start_date="20050101",
                                       end_date="20261231", adjust=adjust)
            if df is not None and len(df) > 0:
                return df
        except Exception as e:  # noqa
            last = e
        time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"{code} {adjust} failed: {last}")


for c in CODES:
    raw = fetch(c, "")
    h = fetch(c, "hfq")
    raw["date"] = pd.to_datetime(raw["date"]).dt.strftime("%Y-%m-%d")
    h["date"] = pd.to_datetime(h["date"]).dt.strftime("%Y-%m-%d")
    m = raw.merge(h[["date", "close"]].rename(columns={"close": "adj_close"}), on="date", how="left")
    keep = ["date", "open", "high", "low", "close", "volume", "amount", "adj_close"]
    m = m[keep].copy()
    m = m.dropna(subset=["open", "close"]).reset_index(drop=True)
    miss = m["adj_close"].isna()
    if miss.any():
        ratios = (m["adj_close"] / m["close"]).ffill().bfill()
        m["adj_close"] = m["adj_close"].fillna(m["close"] * ratios)
    dst = OUT / f"{c}.csv"
    m.to_csv(dst, index=False, encoding="utf-8-sig")
    ch = (m.adj_close / m.close).pct_change().abs()
    print(c, "rows", len(m), m.date.iloc[0], "~", m.date.iloc[-1],
          "miss_filled", int(miss.sum()), "ratio_last", round(m.adj_close.iloc[-1] / m.close.iloc[-1], 3),
          "jumps>5%", int((ch > 0.05).sum()), flush=True)
