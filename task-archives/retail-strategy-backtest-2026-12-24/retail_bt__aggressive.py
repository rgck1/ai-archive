#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""激进方案对照回测（同一10万元、无杠杆、T+1开盘、真实成本口径）
目的：量化"愿意承受更大损失"能换来多少收益弹性，以及一年翻倍的滚动概率。
"""
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from data import load_panel, CORE_POOL
from engine import Backtester, CostModel, calc_metrics
from strategies import momentum_rotation, dual_momentum_top1, monthly_reversal, _momentum_score, _cal

OUT = Path(__file__).parent / "results"
START, END = "2019-01-01", "2026-12-22"

# 高波动/高弹性子集（均在清洗后的22只内，不含债券与货币）
HIGH_BETA = ["512000", "159939", "515790", "159611", "159902",
             "159903", "159922", "159920", "510900", "518880"]


def reversal_weekly(panel, pool=None, window=5, topn=1, **kw):
    """短周期反转周频：买过去window日跌得最多的TopN，100%仓位"""
    pool = pool or [c for c in panel if c not in ("511010", "511220", "511880")]
    codes = [c for c in pool if c in panel]
    cal = _cal(panel)
    rebal = {d for i, d in enumerate(cal[:-1])
             if pd.Timestamp(cal[i + 1]).dayofweek <= pd.Timestamp(d).dayofweek}
    out, cur = {}, None
    for d in cal:
        if d not in rebal:
            out[d] = None
            continue
        sc = {}
        for c in codes:
            s = panel[c]["close"].astype(float)
            if d not in s.index.astype(str):
                continue
            tail = s.loc[:d].tail(window + 1)
            if len(tail) >= window + 1:
                sc[c] = -(tail.iloc[-1] / tail.iloc[0] - 1)
        best = sorted(sc.items(), key=lambda x: -x[1])[:topn]
        target = {c: 1.0 / len(best) for c, _ in best}
        out[d] = target if target != cur else None
        cur = target
    return out


def yearly_returns(eq):
    e = eq["equity"]
    return {y: round(float(g.iloc[-1] / g.iloc[0] - 1), 4)
            for y, g in e.groupby(e.index.str[:4])}


def rolling_1y_stats(eq):
    """滚动252交易日收益分布：衡量'任意一年翻倍'的历史频率"""
    e = eq["equity"]
    r = e / e.shift(252) - 1
    r = r.dropna()
    if r.empty:
        return {}
    return {
        "windows": len(r),
        "pct_ge_100": round(float((r >= 1.0).mean()), 4),
        "pct_ge_50": round(float((r >= 0.5).mean()), 4),
        "pct_le_minus_30": round(float((r <= -0.3).mean()), 4),
        "best_1y": round(float(r.max()), 4),
        "median_1y": round(float(r.median()), 4),
        "worst_1y": round(float(r.min()), 4),
    }


def tail_stats(eq):
    r = eq["equity"].pct_change().dropna()
    var95, var99 = float(r.quantile(0.05)), float(r.quantile(0.01))
    return {
        "daily_var95": round(var95, 4),
        "daily_cvar95": round(float(r[r <= var95].mean()), 4),
        "daily_var99": round(var99, 4),
        "daily_cvar99": round(float(r[r <= var99].mean()), 4),
        "skew": round(float(r.skew()), 3),
        "kurtosis": round(float(r.kurtosis()), 3),
    }


def main():
    panel = load_panel(CORE_POOL, start=START, end=END)
    cal = sorted(set().union(*[set(df.index.astype(str)) for df in panel.values()]))
    cost = CostModel()

    variants = {
        "A0_动量25日月频Top1_基准": momentum_rotation(panel, window=25, freq="M", topn=1),
        "G1_全池动量15日周频Top1": momentum_rotation(panel, window=15, freq="W", topn=1),
        "G2_全池动量10日周频Top1": momentum_rotation(panel, window=10, freq="W", topn=1),
        "G3_高弹性池动量15日周频Top1": lambda p, **k: momentum_rotation(
            p, pool=HIGH_BETA, window=15, freq="W", topn=1, **k),
        "G4_高弹性池动量25日月频Top1": lambda p, **k: momentum_rotation(
            p, pool=HIGH_BETA, window=25, freq="M", topn=1, **k),
        "G5_短反转5日周频Top1": lambda p, **k: reversal_weekly(p, window=5, topn=1, **k),
        "G6_短反转10日周频Top1": lambda p, **k: reversal_weekly(p, window=10, topn=1, **k),
        "G7_双动量日频止损8%": dual_momentum_top1,
        "G8_双动量日频止损15%": lambda p, **k: dual_momentum_top1(p, stop_dd=0.15, **k),
    }

    report = {}
    curves = {}
    for name, fn in variants.items():
        w = fn(panel) if callable(fn) else fn
        bt = Backtester(panel, capital=100000.0, cost=cost, calendar=cal).run(w, name)
        m = calc_metrics(bt["equity"], bt["trades"], 100000.0)
        m["yearly"] = yearly_returns(bt["equity"])
        m["rolling_1y"] = rolling_1y_stats(bt["equity"])
        m["tail"] = tail_stats(bt["equity"])
        report[name] = m
        curves[name] = bt["equity"]["equity"]
        print(f"{name:28s} 总收益={m['total_return']:7.2%} 年化={m['annual_return']:7.2%} "
              f"最大回撤={m['max_drawdown']:7.2%} 胜率={m['win_rate']} 回合={m['round_trips']} "
              f"1Y翻倍频率={m['rolling_1y']['pct_ge_100']:.2%}")

    # 理论杠杆测算（仅风险数学示意，10万元散户不满足融资融券50万门槛，不可合规实施）
    base = curves["A0_动量25日月频Top1_基准"]
    r = base.pct_change().dropna()
    for lev in (1.5, 2.0):
        fin = 0.06 / 252 * (lev - 1) * lev
        e = (1 + r * lev - fin).cumprod() * 100000.0
        e = pd.concat([pd.Series([100000.0], index=[base.index[0]]), e])
        eq = pd.DataFrame({"equity": e, "position_value": e * lev, "cash": e * (1 - lev)})
        m = calc_metrics(eq, pd.DataFrame(), 100000.0)
        m["rolling_1y"] = rolling_1y_stats(eq)
        m["tail"] = tail_stats(eq)
        report[f"THEORY_{lev}x杠杆_不可合规实施"] = m

    (OUT / "aggressive_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    pd.DataFrame(curves).to_csv(OUT / "aggressive_equity_curves.csv", encoding="utf-8-sig")
    print("\n已保存:", OUT / "aggressive_report.json")


if __name__ == "__main__":
    main()
