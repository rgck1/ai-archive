#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
公开策略复现（参数取公开资料常用值，不做大规模参数搜索）
所有信号仅用 T 日及之前数据，T+1 开盘成交
"""

import numpy as np
import pandas as pd
from typing import Dict

from data import ROTATION_POOL


def _cal(panel) -> list:
    return sorted(set().union(*[set(df.index.astype(str)) for df in panel.values()]))


def _aligned(panel, code, col="close", asof=None):
    s = panel[code][col].astype(float)
    return s.loc[:asof] if asof is not None else s


def buy_hold(panel, main="510300", **kw):
    cal = _cal(panel)
    return {d: ({main: 1.0} if i == 0 else None) for i, d in enumerate(cal)}


def rebalance_5050(panel, stock="510300", bond="511010", **kw):
    """股债 50/50 年度再平衡（每年首个交易日调回）"""
    cal = _cal(panel)
    out, prev_year = {}, None
    for d in cal:
        y = d[:4]
        if y != prev_year:
            out[d] = {stock: 0.5, bond: 0.5}
            prev_year = y
        else:
            out[d] = None
    return out


def ma_cross(panel, code="510300", short=20, long=60, cash_bond=None, **kw):
    """双均线金叉买/死叉卖；cash_bond 非空时空仓期持债"""
    s = _aligned(panel, code)
    state = (s.rolling(short).mean() > s.rolling(long).mean()).astype(int)
    out, prev = {}, None
    for d, st in state.items():
        ds = str(d)
        if pd.isna(st):
            out[ds] = None
            continue
        if st != prev:
            out[ds] = ({code: 1.0} if st == 1 else ({cash_bond: 1.0} if cash_bond else {}))
            prev = st
        else:
            out[ds] = None
    return out


def donchian_breakout(panel, code="510300", n=20, **kw):
    """唐奇安突破：使用前一日 hh/ll 避免未来函数"""
    df = panel[code]
    hh_prev = df["high"].rolling(n).max().shift(1)
    ll_prev = df["low"].rolling(n).min().shift(1)
    c = df["close"]
    state, out = 0, {}
    for i, d in enumerate(df.index):
        ds = str(d)
        if pd.isna(hh_prev.iloc[i]) or pd.isna(ll_prev.iloc[i]):
            out[ds] = None
            continue
        if c.iloc[i] > hh_prev.iloc[i]:
            new = 1
        elif c.iloc[i] < ll_prev.iloc[i]:
            new = 0
        else:
            new = state
        if new != state:
            out[ds] = {code: 1.0} if new == 1 else {}
            state = new
        else:
            out[ds] = None
    return out


def grid_static(panel, code="510300", step=0.05, n_grids=10, **kw):
    """静态等距网格：初始半仓，每跌一格买一格、每涨一格卖一格（收盘触发，次日开盘成交）"""
    df = panel[code]
    c = df["close"]
    cal = df.index.astype(str).tolist()
    level = n_grids // 2
    anchor = float(c.iloc[0])
    out = {}
    for i, d in enumerate(cal):
        px = float(c.iloc[i])
        if i == 0:
            out[d] = {code: level / n_grids}
            continue
        new_level = level
        while px <= anchor * (1 - step) and new_level < n_grids:
            new_level += 1
            anchor *= (1 - step)
        while px >= anchor * (1 + step) and new_level > 0:
            new_level -= 1
            anchor *= (1 + step)
        if new_level != level:
            out[d] = {code: new_level / n_grids}
            level = new_level
        else:
            out[d] = None
    return out


def _momentum_score(panel, code, window=25, weighted=False, asof=None):
    c = _aligned(panel, code, "close", asof=asof).tail(window + 1)
    if len(c) < window + 1:
        return np.nan
    if not weighted:
        return c.iloc[-1] / c.iloc[0] - 1
    r = c.pct_change().dropna().values
    w = np.linspace(1, 2, len(r))
    x = np.arange(len(r), dtype=float)
    mean_x = np.average(x, weights=w)
    mean_y = np.average(r, weights=w)
    slope = np.sum(w * (x - mean_x) * (r - mean_y)) / np.sum(w * (x - mean_x) ** 2)
    return slope * np.sqrt(len(r))


def momentum_rotation(panel, pool=None, window=25, freq="M", topn=1,
                      abs_filter=True, weighted=False, **kw):
    """ETF动量轮动：定期按动量打分选TopN，绝对动量<=0时空仓"""
    pool = pool or ROTATION_POOL
    codes = [c for c in pool if c in panel]
    cal = _cal(panel)
    rebal_days = set()
    for i, d in enumerate(cal[:-1]):
        nxt = cal[i + 1]
        if freq == "M" and d[:7] != nxt[:7]:
            rebal_days.add(d)
        elif freq == "W" and pd.Timestamp(nxt).dayofweek <= pd.Timestamp(d).dayofweek:
            rebal_days.add(d)
    out, cur = {}, None
    for d in cal:
        if d not in rebal_days:
            out[d] = None
            continue
        scores = {}
        for c in codes:
            if d not in panel[c].index.astype(str):
                continue
            sc = _momentum_score(panel, c, window=window, weighted=weighted, asof=d)
            if np.isfinite(sc):
                scores[c] = sc
        ranked = sorted(scores.items(), key=lambda x: -x[1])
        chosen = [c for c, s in ranked[:topn] if (not abs_filter or s > 0)]
        target = {c: 1.0 / len(chosen) for c in chosen}
        if target != cur:
            out[d] = target
            cur = target
        else:
            out[d] = None
    return out


def dual_momentum_top1(panel, pool=None, window=25, stop_dd=0.08, min_hold=1, **kw):
    """加权动量Top1+绝对动量过滤+高点回撤止损（日频检查，最短持有1日）"""
    pool = pool or ROTATION_POOL
    codes = [c for c in pool if c in panel]
    cal = _cal(panel)
    cur, hold_days, peak = None, 0, 0.0
    out = {}
    for d in cal:
        scores = {}
        for c in codes:
            if d not in panel[c].index.astype(str):
                continue
            sc = _momentum_score(panel, c, window=window, weighted=True, asof=d)
            if np.isfinite(sc):
                scores[c] = sc
        ranked = sorted(scores.items(), key=lambda x: -x[1])
        best = ranked[0] if ranked and ranked[0][1] > 0 else None
        if cur:
            c0 = list(cur.keys())[0]
            s0 = panel[c0]["close"].loc[:d]
            px = float(s0.iloc[-1]) if len(s0) else np.nan
            peak = max(peak, px)
            stop = np.isfinite(px) and px < peak * (1 - stop_dd)
        else:
            stop = False
        if stop or (best and (not cur or best[0] not in cur)) or (best is None and cur):
            target = {best[0]: 1.0} if (best and not stop) else {}
            if hold_days >= min_hold:
                out[d] = target
                cur = target
                hold_days = 0
                peak = float(panel[best[0]]["close"].loc[:d].iloc[-1]) if best else 0.0
            else:
                out[d] = None
        else:
            out[d] = None
        hold_days += 1
    return out


def monthly_reversal(panel, pool=None, window=20, topn=3, **kw):
    """对照：月度短期反转（A股1-20日常见反转效应）"""
    pool = pool or ROTATION_POOL
    codes = [c for c in pool if c in panel]
    cal = _cal(panel)
    rebal = {d for i, d in enumerate(cal[:-1]) if d[:7] != cal[i + 1][:7]}
    out, cur = {}, None
    for d in cal:
        if d not in rebal:
            out[d] = None
            continue
        sc = {}
        for c in codes:
            s = _aligned(panel, c, "close", asof=d)
            if len(s) >= window + 1:
                sc[c] = -(s.iloc[-1] / s.iloc[-window - 1] - 1)
        best = sorted(sc.items(), key=lambda x: -x[1])[:topn]
        target = {c: 1.0 / len(best) for c, _ in best}
        if target != cur:
            out[d] = target
            cur = target
        else:
            out[d] = None
    return out


STRATEGIES = {
    "基准_沪深300买入持有": buy_hold,
    "股债50/50年度再平衡": rebalance_5050,
    "双均线MA20/60持币": lambda p, **k: ma_cross(p, cash_bond=None, **k),
    "双均线MA20/60空仓持债": lambda p, **k: ma_cross(p, cash_bond="511010", **k),
    "唐奇安20日突破": donchian_breakout,
    "沪深300静态网格5%": grid_static,
    "ETF动量Top1_25日月频": lambda p, **k: momentum_rotation(p, window=25, freq="M", weighted=False, **k),
    "ETF动量Top1_25日周频": lambda p, **k: momentum_rotation(p, window=25, freq="W", weighted=False, **k),
    "ETF加权动量Top1_25日周频": lambda p, **k: momentum_rotation(p, window=25, freq="W", weighted=True, **k),
    "ETF双动量Top1_25日止损8%": dual_momentum_top1,
    "ETF短期反转Top3_20日月频": monthly_reversal,
}
