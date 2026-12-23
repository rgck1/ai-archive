#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地历史行情加载器：仅使用前复权 qfq 口径，避免口径混用"""

import pandas as pd
import numpy as np
from pathlib import Path
from typing import Dict, List

ROOT = Path("D:/新建文件夹/2026-12-18-21-58-36/output/wudim_data/etf_universe")

# 人工精选核心ETF池（公开资料常见、流动性好、本地有qfq长历史）
# 覆盖：A股宽基 / 跨境 / 商品 / 债券货币 / 行业主题，避免同质化
CORE_POOL = {
    "510300": "沪深300ETF",
    "510310": "沪深300ETF易方达",
    "510330": "沪深300ETF华夏",
    "510180": "上证180ETF",
    "159922": "中证500ETF",
    "159902": "中小板ETF",
    "159903": "深证成指ETF",
    "159905": "深红利ETF",
    "159941": "纳指ETF",
    "159920": "恒生ETF",
    "510900": "H股ETF",
    "513100": "纳指ETF国泰",
    "513500": "标普500ETF",
    "518880": "黄金ETF",
    "159934": "黄金ETF易方达",
    "159937": "黄金ETF博时",
    "511010": "国债ETF",
    "511880": "银华日利",
    "511220": "城投债ETF",
    "512000": "券商ETF",
    "512660": "军工ETF",
    "159928": "消费ETF",
    "159938": "医药ETF",
    "159939": "信息技术ETF",
    "515790": "光伏ETF",
    "516160": "新能源ETF",
    "159611": "电力ETF",
}

# 动量轮动池：去除同质重复（同指数只留一只），只留流动性足够、跨方向分散的资产
ROTATION_POOL = {
    "510300": "沪深300ETF",
    "159922": "中证500ETF",
    "159905": "深红利ETF",
    "159941": "纳指ETF",
    "159920": "恒生ETF",
    "513500": "标普500ETF",
    "518880": "黄金ETF",
    "511010": "国债ETF",
    "512000": "券商ETF",
    "512660": "军工ETF",
    "159928": "消费ETF",
    "159939": "信息技术ETF",
    "515790": "光伏ETF",
    "516160": "新能源ETF",
    "159611": "电力ETF",
}


def load_etf(code: str) -> pd.DataFrame:
    p = ROOT / f"{code}.csv"
    if not p.exists():
        return pd.DataFrame()
    df = pd.read_csv(p, encoding="utf-8-sig")
    if "date" not in df.columns:  # 中文表头=raw口径，跳过
        return pd.DataFrame()
    df["date"] = pd.to_datetime(df["date"])
    for col in ["open", "high", "low", "close", "volume"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.set_index("date").sort_index()
    df = df[~df.index.duplicated(keep="last")]
    return df[["open", "high", "low", "close", "volume"]].dropna(subset=["open", "close"])


def load_panel(codes: Dict[str, str] = None, start: str = "2019-01-01", end: str = "2026-12-22",
               exclude_suspect: bool = True) -> Dict[str, pd.DataFrame]:
    """加载面板并按 _shared/pitfalls.md 剔除前复权失真标的"""
    codes = codes or CORE_POOL
    panel, rejected = {}, {}
    for c in codes:
        df = load_etf(c)
        if df.empty:
            continue
        df = df.loc[start:end]
        if len(df) < 250:  # 至少约1年
            rejected[c] = "历史不足250交易日"
            continue
        if exclude_suspect:
            first_px = float(df["close"].iloc[0])
            max_jump = float(df["close"].pct_change().abs().max())
            cum = float(df["close"].iloc[-1] / first_px)
            # 剔除数据断层/异常放大：单日跳变>30%、累计>10倍、或首日价<0.5且累计>3倍
            if max_jump > 0.30 or cum > 10 or (first_px < 0.5 and cum > 3):
                rejected[c] = f"qfq失真(首日{first_px:.3f},最大日跳{max_jump:.1%},累计{cum:.1f}倍)"
                continue
        panel[c] = df
    if rejected:
        print("[数据清洗] 剔除异常标的:", rejected)
    return panel


def common_calendar(panel: Dict[str, pd.DataFrame], min_codes: int = 1) -> List[str]:
    counts = pd.concat([pd.Series(1, index=df.index) for df in panel.values()], axis=1).fillna(0).sum(axis=1)
    return [d.strftime("%Y-%m-%d") for d in counts[counts >= min_codes].index]
