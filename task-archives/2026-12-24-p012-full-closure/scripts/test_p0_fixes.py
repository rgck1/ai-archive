#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P0-1/P0-2 引擎修复的单元验收：去前视成交额参与率 + ST/新股/板块涨跌停。"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from engine import Backtester, board_limit_pct


def make_panel(code: str, n: int = 30, close: float = 10.0,
               hist_vol: float = 1e6, last_vol: float = 1e6) -> pd.DataFrame:
    dates = pd.bdate_range("2026-01-05", periods=n)
    vol = np.full(n, hist_vol, dtype=float)
    vol[-1] = last_vol
    return pd.DataFrame({
        "open": close, "high": close * 1.001, "low": close * 0.999,
        "close": close, "volume": vol,
    }, index=pd.Index(dates, name="date"))


def day_open(bt: Backtester, code: str, t: str, nxt: str, side: str,
             amt: float = 50000.0) -> bool:
    return bt._can_trade(code, t, nxt, side, amt)


def main():
    ok = True

    # P0-1a：历史均额充足、T+1 全天额极小 -> 旧口径会误拒，新口径应允许
    p = make_panel("510300", hist_vol=1e6, last_vol=1.0)
    bt = Backtester({"510300": p}, strict_matching=True, min_amount_ratio=100.0)
    t, nxt = bt.calendar[-2], bt.calendar[-1]
    r = day_open(bt, "510300", t, nxt, "BUY")
    print(f"[P0-1a] 历史均额1e7/T+1额10元/委托5万 -> 允许={r} (期望 True)")
    ok &= (r is True)

    # P0-1b：历史均额极小、T+1 全天额很大 -> 旧口径会误放，新口径应拒单
    p = make_panel("510300", hist_vol=1.0, last_vol=1e6)
    bt = Backtester({"510300": p}, strict_matching=True, min_amount_ratio=100.0)
    t, nxt = bt.calendar[-2], bt.calendar[-1]
    r = day_open(bt, "510300", t, nxt, "BUY")
    print(f"[P0-1b] 历史均额10元/T+1额1e7/委托5万 -> 允许={r} (期望 False)")
    ok &= (r is False)

    # P0-2a：板块/ST/新股规则表
    cases = [
        ("510300", True, False, None, 0.10),
        ("600000", False, False, None, 0.10),
        ("600000", False, True, None, 0.05),
        ("300001", False, True, None, 0.20),
        ("688001", False, True, None, 0.20),
        ("830001", False, False, None, 0.30),
        ("600000", False, True, 3, None),
        ("600000", False, False, 5, None),
        ("600000", False, False, 6, 0.10),
    ]
    for code, is_etf, is_st, ld, exp in cases:
        got = board_limit_pct(code, is_etf=is_etf, is_st=is_st, list_days=ld)
        print(f"[P0-2a] {code} etf={is_etf} st={is_st} list_days={ld} -> {got} (期望 {exp})")
        ok &= (got == exp)

    # P0-2b：ST 主板 5% 涨跌停实战拒单
    for open_px, expect in ((10.45, True), (10.52, False), (9.55, True), (9.48, False)):
        p = make_panel("600000", close=10.0)
        p.iloc[-1, p.columns.get_loc("open")] = open_px
        bt = Backtester({"600000": p}, strict_matching=True,
                        current_st_codes={"600000"}, is_etf=False)
        t, nxt = bt.calendar[-2], bt.calendar[-1]
        side = "BUY" if open_px > 10 else "SELL"
        r = day_open(bt, "600000", t, nxt, side)
        print(f"[P0-2b] ST主板 open={open_px} {side} -> 允许={r} (期望 {expect})")
        ok &= (r is expect)

    # P0-2c：新股上市第 3 日（无涨跌幅限制）+9% 不拒买
    p = make_panel("600000", close=10.0)
    p.iloc[-1, p.columns.get_loc("open")] = 10.90
    bt = Backtester({"600000": p}, strict_matching=True, is_etf=False,
                    listing_dates={"600000": "2026-01-05"})
    t, nxt = bt.calendar[-2], bt.calendar[-1]
    r = day_open(bt, "600000", t, nxt, "BUY")
    print(f"[P0-2c] 新股第3日 open=10.90 BUY -> 允许={r} (期望 True)")
    ok &= (r is True)

    print("\nP0_FIX_TEST:", "ALL_OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
