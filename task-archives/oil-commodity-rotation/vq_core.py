#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""VQ 数据集装载 + 按 VQ 口径的净值回放驱动（每日循环与 vibe_quant/backtest.py 对齐）"""
import csv
import math
from datetime import date, datetime
from pathlib import Path
from statistics import fmean, pstdev

import pandas as pd

import vq_exec
from vq_exec import Portfolio, signal_dates

DATA = Path(__file__).parent / "vq_data"
_cache = {}


def load_rows(code):
    """返回 {date: row dict}（row: open/high/low/close/adj_close/volume/amount/board）"""
    if code in _cache:
        return _cache[code]
    fp = DATA / f"{code}.csv"
    if not fp.exists():
        raise FileNotFoundError(f"缺数据 {code}")
    df = pd.read_csv(fp)
    rows = {}
    for r in df.itertuples(index=False):
        d = date.fromisoformat(str(r.date))
        rows[d] = {
            "open": float(r.open), "high": float(r.high), "low": float(r.low), "close": float(r.close),
            "volume": float(r.volume), "amount": float(r.amount),
            # 腾讯前复权最新一日偶发为空：以不复权收盘补（最新日复权比例≈1）
            "adj_close": float(r.close) if pd.isna(r.adj_close) else float(r.adj_close), "board": "etf",
        }
    _cache[code] = rows
    return rows


def calendar(codes):
    days = set()
    for c in codes:
        days.update(load_rows(c).keys())
    return sorted(days)


def adj_close_frame(codes, days):
    """信号用前复权收盘矩阵（对齐交易日历，缺行为 NaN）"""
    idx = pd.to_datetime(days)
    cols = {}
    for c in codes:
        rows = load_rows(c)
        v = [rows[d]["adj_close"] if d in rows else None for d in days]
        cols[c] = pd.to_numeric(pd.Series(v, index=idx), errors="coerce")
    return pd.DataFrame(cols)


def raw_close_frame(codes, days):
    idx = pd.to_datetime(days)
    cols = {}
    for c in codes:
        rows = load_rows(c)
        v = [rows[d]["close"] if d in rows else None for d in days]
        cols[c] = pd.to_numeric(pd.Series(v, index=idx), errors="coerce")
    return pd.DataFrame(cols)


def run_schedule(codes, schedule, start=None, end=None, capital=100_000, slots=None,
                 commission=0.0003, min_fee=5.0, stamp=0.0, slippage=0.0005, retry_sells=False,
                 band=vq_exec.ETF_BAND, lot_step=100, volume_cap=True):
    """schedule: list of (signal_date str, exec_date str, weights dict)
    返回 dict(summary, curve, trades, unfilled, warnings)
    """
    days = calendar(codes)
    if start:
        days = [d for d in days if d >= date.fromisoformat(str(start))]
    if end:
        days = [d for d in days if d <= date.fromisoformat(str(end))]
    # 需要执行日前一交易日做锚点：在截断前保留一天
    all_days = calendar(codes)
    first_day = days[0]
    if first_day in all_days and all_days.index(first_day) > 0:
        anchor = all_days[all_days.index(first_day) - 1]
    else:
        anchor = first_day
    loop_days = [d for d in all_days if anchor <= d <= days[-1]]

    sched = {}
    for sig, ex, w in schedule:
        ex_d = date.fromisoformat(str(ex))
        if ex_d < days[0] or ex_d > days[-1]:
            continue
        if ex_d not in loop_days:
            # 记录日非交易日（数据缺失）→ 顺延到下一个交易日
            nxt = [d for d in loop_days if d >= ex_d]
            if not nxt:
                continue
            ex_d = nxt[0]
        sig_d = date.fromisoformat(str(sig))
        sched[ex_d] = (sig_d, w)

    maxhold = slots or max([len(w) for _, _, w in schedule] + [1]) + 2
    book = Portfolio(capital=capital, slots=maxhold, commission=commission, min_fee=min_fee,
                     stamp=stamp, slippage=slippage, band=band, lot_step=lot_step, volume_cap=volume_cap)
    capital_u = book.cash
    curve = [{"date": anchor, "nav": 1.0, "equity": capital_u / book.unit, "cash": capital_u / book.unit,
              "drawdown": 0.0}]
    latest = {}
    peak = 1.0
    held = []
    rebalances = 0
    for i, d in enumerate(loop_days):
        prev_d = loop_days[i - 1] if i > 0 else None
        current = {c: load_rows(c)[d] for c in codes if d in load_rows(c)}
        # 上一交易日（或最近有成交的交易日）的行情作为 previous
        if prev_d is None:
            previous = {}
        else:
            previous = latest
        # 份额折算/分红：用最近一次成交的行情作比较
        book.adjust_shares(current, latest)
        if d in sched:
            sig_d, w = sched[d]
            book.allocate(d, sig_d, w, current, previous)
            rebalances += 1
        elif retry_sells and book.pending:
            book.retry_sells(d, current, previous)
        equity = book.mark(current, previous, set(book.positions))
        for c, row in current.items():
            if row["volume"] > 0:
                latest[c] = row
        held.append(len(book.positions))
        if d < days[0]:
            # 锚点日不入曲线（仅作为起点）
            continue
        nav = equity / capital_u
        peak = max(peak, nav)
        curve.append({"date": d, "nav": nav, "equity": equity / book.unit, "cash": book.cash / book.unit,
                      "drawdown": nav / peak - 1})

    summary = summarize(book, curve, held, capital_u)
    summary["rebalances"] = rebalances
    return {"summary": summary, "curve": curve, "trades": book.trades, "unfilled": book.unfilled,
            "warnings": sorted(book.warnings), "positions": dict(book.positions)}


def summarize(book, curve, held, capital_u):
    """与 vibe_quant/backtest.py:_summary 相同公式"""
    initial, final = curve[0]["equity"], curve[-1]["equity"]
    navs = [r["nav"] for r in curve]
    daily = [cur / pri - 1 if pri else 0.0 for pri, cur in zip(navs, navs[1:])]
    spread = pstdev(daily) if len(daily) > 1 else 0.0
    nav = navs[-1]
    try:
        annual = nav ** (252 / len(daily)) - 1 if daily else None
    except (OverflowError, ZeroDivisionError):
        annual = None
    drawdown = min(r["drawdown"] for r in curve)
    equity_by_day = {r["date"]: r["equity"] for r in curve}
    solvent = all(r["equity"] > 0 for r in curve)
    turnover = sum(t["amount"] / 2 / equity_by_day[t["date"]] for t in book.trades) if solvent else None
    n_trade_days = len([t for t in book.trades])
    return {
        "total_return": nav - 1, "annual_return": annual, "max_drawdown": drawdown,
        "volatility": spread * math.sqrt(252) if spread else 0.0,
        "sharpe": math.sqrt(252) * fmean(daily) / spread if len(daily) > 1 and spread else None,
        "fees": book.fees / book.unit, "trade_count": len(book.trades),
        "calmar": (annual / -drawdown) if (annual is not None and drawdown) else None,
        "annual_turnover": (turnover * 252 / len(daily)) if (solvent and turnover is not None and daily) else None,
        "average_holdings": fmean(held) if held else 0.0,
        "average_cash": fmean(r["cash"] / r["equity"] for r in curve[1:]) if (solvent and len(curve) > 1) else None,
        "days": len(curve) - 1, "start": str(curve[0]["date"]), "end": str(curve[-1]["date"]),
    }
