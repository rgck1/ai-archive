#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统一回测口径配置（P0-1 / P0-3 / 改进1 / 改进7）。

所有回测脚本必须引用本模块，禁止各自硬编码区间、成本、清洗规则或 volume 量纲。
规则：
1. 全历史 qfq 清洗：失真判定基于文件全历史，不随截取窗口变化。
2. 固定预热起点 WARMUP_START=2020-01-01，固定评估起点 EVAL_START=2021-01-04。
3. 统一截止日 END：所有数据源强制对齐到共同可用交易日。
4. 统一成本模型、整手、再平衡阈值、随机种子。
5. 统一 volume 单位（份/股）与 schema。
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, Any

import numpy as np
import pandas as pd

from engine import CostModel

PROJECT_ROOT = Path("D:/新建文件夹/2026-12-18-21-58-36")
BT_ROOT = PROJECT_ROOT / "retail_bt"
RESULTS_DIR = BT_ROOT / "results"
DATA_ROOT = PROJECT_ROOT / "output" / "wudim_data"
ETF_DIR = DATA_ROOT / "etf_universe"
STOCK_DIR = DATA_ROOT / "mainboard_stocks"
DAILY_DIR = PROJECT_ROOT / "data_standardized" / "data" / "daily"

CAPITAL = 100000.0
WARMUP_START = "2020-01-01"
EVAL_START = "2021-01-04"
END = "2026-12-24"          # 增量合并后统一截止日（合并前为 2026-12-22）
DATA_START = WARMUP_START    # 兼容旧脚本变量名
START = EVAL_START
LOT = 100
REBALANCE_THRESHOLD = 0.03
COST = CostModel(commission_rate=0.00025, min_commission=5.0,
                 slippage_rate=0.0005, stamp_duty=0.001)
SEED = 42
RNG_SEED = 20261224

CLEAN_RULES = {
    "adj": "qfq_only",
    "history_basis": "full_history_before_slice",
    "etf_max_jump": 0.30,
    "etf_max_cum": 10.0,
    "etf_min_first_px": 0.10,
    "etf_min_days": 250,
    "stock_max_jump": 0.30,
    "stock_max_cum": 20.0,
    "stock_min_first_px": 1.0,
    "stock_min_days": 800,
    "volume_unit": "shares_or_units_not_lots",
    "volume_lot_batch_cutoff": "2019-12-31",
    "forward_fill_only": True,
}

SCHEMA = ["date", "code", "open", "high", "low", "close", "volume"]


def make_meta(script: str, extra: Dict[str, Any] = None) -> Dict[str, Any]:
    """生成所有结果 JSON 顶层统一 meta。"""
    meta = {
        "schema_version": "1.0",
        "script": script,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "capital": CAPITAL,
        "warmup_start": WARMUP_START,
        "eval_start": EVAL_START,
        "end": END,
        "cost_model": {
            "commission_rate": COST.commission_rate,
            "min_commission": COST.min_commission,
            "slippage_rate_per_side": COST.slippage_rate,
            "stamp_duty_sell_stock": COST.stamp_duty,
            "stamp_duty_etf": 0.0,
        },
        "lot": LOT,
        "rebalance_threshold": REBALANCE_THRESHOLD,
        "execution": "T日收盘信号 / T+1开盘成交 / 无未来函数 / 仅ffill不bfill",
        "clean_rules": CLEAN_RULES,
        "random_seed": SEED,
        "numpy_seed": RNG_SEED,
        "data_fingerprint": data_fingerprint(),
    }
    if extra:
        meta.update(extra)
    return meta


def data_fingerprint() -> str:
    """核心行情目录快照指纹：目录内文件名+大小+mtime 的 sha256（快速且足够检测数据变更）。"""
    h = hashlib.sha256()
    for d in (ETF_DIR, STOCK_DIR):
        files = sorted(d.glob("*.csv")) if d == ETF_DIR else sorted(d.glob("*_daily.csv"))
        h.update(f"{d.name}:{len(files)}".encode())
        for f in files:
            st = f.stat()
            h.update(f"{f.name}|{st.st_size}|{int(st.st_mtime)};".encode())
    return h.hexdigest()[:16]


def normalize_volume(df: pd.DataFrame, code: str = "") -> pd.DataFrame:
    """统一 ETF/个股 volume 量纲为份/股（2018批次'手'×100）。"""
    if df.empty or "volume" not in df.columns:
        return df
    out = df.copy()
    if str(out.index.min().date()) <= CLEAN_RULES["volume_lot_batch_cutoff"]:
        out["volume"] = out["volume"] * 100.0
    return out


def load_csv_panel(path: Path, normalize: bool = True) -> pd.DataFrame:
    """读取单标的 qfq CSV，统一 schema 与 volume 量纲。"""
    df = pd.read_csv(path, encoding="utf-8-sig")
    if "date" not in df.columns or "volume" not in df.columns:
        return pd.DataFrame()  # 中文表头=raw口径，跳过
    df["date"] = pd.to_datetime(df["date"])
    for c in ["open", "high", "low", "close", "volume"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.set_index("date").sort_index()
    df = df[~df.index.duplicated(keep="last")].dropna(subset=["open", "close", "high", "low"])
    if normalize:
        df = normalize_volume(df, path.stem)
    return df[["open", "high", "low", "close", "volume"]]


def etf_is_clean(df: pd.DataFrame) -> tuple[bool, str]:
    """全历史 qfq 失真判定（与截取窗口无关）。"""
    if len(df) < CLEAN_RULES["etf_min_days"]:
        return False, "历史不足250交易日"
    c = df["close"]
    fpx = float(c.iloc[0])
    jump = float(c.pct_change().abs().max())
    cum = float(c.iloc[-1] / fpx) if fpx > 0 else 0.0
    if fpx <= 0 or fpx < CLEAN_RULES["etf_min_first_px"]:
        return False, f"首日价异常({fpx:.3f})"
    if jump > CLEAN_RULES["etf_max_jump"]:
        return False, f"qfq失真(最大日跳{jump:.1%})"
    if cum > CLEAN_RULES["etf_max_cum"]:
        return False, f"qfq失真(累计{cum:.1f}倍)"
    return True, "ok"


def stock_is_clean(df: pd.DataFrame, name: str = "") -> tuple[bool, str]:
    """全历史 qfq 失真判定与当前名称 ST/退市过滤（与截取窗口无关）。"""
    if "ST" in name.upper() or "退" in name:
        return False, "当前名称ST/退市"
    if len(df) < CLEAN_RULES["stock_min_days"]:
        return False, "历史不足800交易日"
    c = df["close"]
    fpx = float(c.iloc[0])
    jump = float(c.pct_change().abs().max())
    cum = float(c.iloc[-1] / fpx) if fpx > 0 else 0.0
    if fpx < CLEAN_RULES["stock_min_first_px"]:
        return False, f"首日价<1元({fpx:.3f})"
    if jump > CLEAN_RULES["stock_max_jump"]:
        return False, f"qfq失真(最大日跳{jump:.1%})"
    if cum > CLEAN_RULES["stock_max_cum"]:
        return False, f"qfq失真(累计{cum:.1f}倍)"
    if float((df["volume"].fillna(0) <= 0).mean()) > 0.05:
        return False, "停牌过多"
    amt = float((c.tail(250) * df["volume"].tail(250)).median())
    if not np.isfinite(amt) or amt < 3e7:
        return False, "流动性不足"
    return True, "ok"


def common_end_date() -> Dict[str, str]:
    """扫描各源最新可用日期，返回共同截止日与差异明细。"""
    date_map = {}
    for code in ("510300", "510310", "510180", "159922", "518880", "511010"):
        p = ETF_DIR / f"{code}.csv"
        if p.exists():
            d = pd.read_csv(p, encoding="utf-8-sig", usecols=["date"])
            date_map[f"etf:{code}"] = str(d["date"].dropna().max())[:10]
    for code in ("000001", "600000", "000002"):
        p = STOCK_DIR / f"{code}_daily.csv"
        if p.exists():
            d = pd.read_csv(p, encoding="utf-8-sig", usecols=["date"])
            date_map[f"stock:{code}"] = str(d["date"].dropna().max())[:10]
    idx = DATA_ROOT / "comprehensive_data" / "index_daily_data.csv"
    if idx.exists():
        d = pd.read_csv(idx, usecols=["date"])
        date_map["index:comprehensive"] = str(d["date"].dropna().max())[:10]
    pidx = DATA_ROOT / "practical_data" / "000300_index.csv"
    if pidx.exists():
        d = pd.read_csv(pidx, usecols=["date"])
        date_map["index:practical"] = str(d["date"].dropna().max())[:10]
    return {"common_end": min(date_map.values()) if date_map else END, "sources": date_map}


if __name__ == "__main__":
    print(json.dumps({"meta": make_meta("config.py"), "dates": common_end_date()},
                     ensure_ascii=False, indent=2))
