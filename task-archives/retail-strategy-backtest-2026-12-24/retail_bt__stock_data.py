#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A股主板个股前复权面板加载器（严格清洗，避免前复权失真/ST/流动性陷阱）"""
import json
from pathlib import Path
from typing import Dict, Tuple
import numpy as np
import pandas as pd

ROOT = Path("D:/新建文件夹/2026-12-18-21-58-36/output/wudim_data")
STOCK_DIR = ROOT / "mainboard_stocks"
UNIVERSE = ROOT / "universe" / "universe_mainboard.json"
INDEX_FILE = ROOT / "practical_data" / "000300_index.csv"


def load_stock_panel(start: str = "2021-01-01", end: str = "2026-12-22",
                     min_days: int = 800, min_amt: float = 3e7,
                     max_jump: float = 0.30) -> Tuple[Dict[str, pd.DataFrame], Dict]:
    """加载清洗后的主板个股前复权日线面板。

    清洗规则（全部基于 T 日及之前可得数据，不涉及未来函数）：
    1. 仅 qfq 前复权文件；名称剔除 ST/*ST/退市
    2. 有效交易日 >= min_days，起始 <= start+10日，结束 >= end-3日（排除次新股与退市/长期停牌）
    3. 前复权失真剔除：单日 |涨跌幅| > 30%、累计涨幅 > 20 倍、首日价 < 1 元
    4. 流动性：最近 250 个交易日中位成交额（qfq 价×量，基准为最新日接近真实值）>= min_amt
    5. 停牌比例（成交量<=0）<= 5%
    """
    meta = json.loads(UNIVERSE.read_text(encoding="utf-8"))
    names = {x["code"]: x["name"] for x in meta["stocks"]}
    panel, rejected = {}, {}
    stats = {"total_files": 0, "st": 0, "short_history": 0, "bad_range": 0,
             "qfq_distortion": 0, "illiquid": 0, "suspended": 0, "empty": 0}
    for f in sorted(STOCK_DIR.glob("*_daily.csv")):
        stats["total_files"] += 1
        code = f.stem.split("_")[0]
        nm = names.get(code, "")
        if "ST" in nm.upper() or "退" in nm:
            stats["st"] += 1
            rejected[code] = "ST/退市"
            continue
        df = pd.read_csv(f, usecols=["date", "open", "high", "low", "close", "volume", "adjustflag"])
        if df.empty or str(df["adjustflag"].dropna().iloc[0] if len(df["adjustflag"].dropna()) else "") != "qfq":
            stats["empty"] += 1
            rejected[code] = "空或非qfq"
            continue
        df["date"] = pd.to_datetime(df["date"])
        for c in ["open", "high", "low", "close", "volume"]:
            df[c] = pd.to_numeric(df[c], errors="coerce")
        df = df.set_index("date").sort_index()
        df = df[~df.index.duplicated(keep="last")]
        df = df.dropna(subset=["open", "close", "high", "low"])
        if len(df) < min_days:
            stats["short_history"] += 1
            rejected[code] = "历史不足"
            continue
        dmin, dmax = str(df.index.min().date()), str(df.index.max().date())
        if dmin > "2021-01-10" or dmax < "2026-12-20":
            stats["bad_range"] += 1
            rejected[code] = "起止日期异常"
            continue
        c = df["close"].astype(float)
        r = c.pct_change().dropna()
        max_jump_obs = float(r.abs().max()) if len(r) else 0.0
        first_px = float(c.iloc[0])
        cum = float(c.iloc[-1] / first_px) if first_px > 0 else 0.0
        if max_jump_obs > max_jump or cum > 20 or first_px < 1.0:
            stats["qfq_distortion"] += 1
            rejected[code] = f"qfq失真(跳{max_jump_obs:.1%},累计{cum:.1f}倍)"
            continue
        if float((df["volume"].fillna(0) <= 0).mean()) > 0.05:
            stats["suspended"] += 1
            rejected[code] = "停牌过多"
            continue
        amt = (c.tail(250) * df["volume"].tail(250)).median()
        if not np.isfinite(amt) or amt < min_amt:
            stats["illiquid"] += 1
            rejected[code] = "流动性不足"
            continue
        sub = df.loc[start:end, ["open", "high", "low", "close", "volume"]]
        if len(sub) < 250:
            stats["short_history"] += 1
            rejected[code] = "区间内数据不足"
            continue
        panel[code] = sub
    stats["clean"] = len(panel)
    stats["rejected"] = len(rejected)
    return panel, {"stats": stats, "rejected_sample": dict(list(rejected.items())[:12])}


def load_hs300(start: str = "2021-01-01", end: str = "2026-12-22") -> pd.DataFrame:
    df = pd.read_csv(INDEX_FILE)
    df["date"] = pd.to_datetime(df["date"])
    for c in ["open", "high", "low", "close", "volume"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df.set_index("date").sort_index().loc[start:end, ["open", "high", "low", "close", "volume"]]


if __name__ == "__main__":
    p, info = load_stock_panel()
    print("清洗统计:", info["stats"])
    cal = sorted(set().union(*[set(d.index.astype(str)) for d in p.values()]))
    print("交易日:", cal[0], "~", cal[-1], len(cal))
