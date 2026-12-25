#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ETF筛选方案 E3_3000万_反追高|M25_T3 的参数邻域、样本内外与成本稳健性检验"""
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from engine import Backtester, CostModel, calc_metrics
from screen_and_backtest import (DATA_START, START, END, CAP, load_etf_universe,
                                 build_matrices, month_ends, rolling_amt, rolling_vol,
                                 low_corr_filter, make_screened_weights,
                                 score_momentum, evaluate)

OUT = Path(__file__).parent / "results"


def screen_e3(C, V, i, dev_cap=0.30, ret_cap=0.50):
    if i < 250:
        return np.array([], dtype=int)
    amt = rolling_amt(C, V, i, 60)
    vol = rolling_vol(C, i, 60)
    px = C[i]
    valid = (px > 0) & np.isfinite(amt) & np.isfinite(vol) & (vol >= 0.015) & (amt >= 3e7)
    valid &= (V[i - 59:i + 1] > 0).sum(axis=0) >= 40
    ma60 = np.nanmean(C[i - 59:i + 1], axis=0)
    valid &= (px / ma60 - 1 <= dev_cap) & (px / C[i - 60] - 1 <= ret_cap)
    idx = np.where(valid)[0]
    win = C[i - 120:i + 1]
    ret = win[1:] / win[:-1] - 1
    order = sorted(idx.tolist(), key=lambda j: -amt[j])
    return np.array(low_corr_filter(ret, None, order, 0.97), dtype=int)


def main():
    panel = load_etf_universe(DATA_START, END)
    cal = sorted(set().union(*[set(d.index.astype(str)) for d in panel.values()]))
    eval_cal = [d for d in cal if d >= START]
    codes, C, O, V, H, L = build_matrices(panel, cal)
    rb = set(month_ends(cal))
    bt = Backtester(panel, capital=CAP, calendar=eval_cal, is_etf=True)
    res = {}

    # 1) 反追高阈值 x TopN x 动量窗口
    grid = {}
    for dev, rc in [(0.20, 0.40), (0.25, 0.45), (0.30, 0.50), (0.40, 0.60), (9.0, 9.0)]:
        sid = {i: screen_e3(C, V, i, dev, rc) for i in range(250, len(cal)) if cal[i] in rb}
        tag = f"dev{dev:.2f}_ret{rc:.2f}"
        row = {}
        for win, topn in [(20, 3), (25, 1), (25, 3), (25, 5), (30, 3)]:
            w, _ = make_screened_weights(codes, C, V, H, cal, rb,
                                         lambda i, d=sid: d.get(i, np.array([], dtype=int)),
                                         lambda i, ix, ww=win: score_momentum(C, i, ix, ww),
                                         topn, abs_filter=True)
            m, _ = evaluate(bt, w, "grid")
            key = f"W{win}_T{topn}"
            row[key] = {"total_return": m["total_return"], "max_drawdown": m["max_drawdown"],
                        "annual_return": m["annual_return"]}
        grid[tag] = row
    res["参数邻域"] = grid
    print("参数邻域 W25_T3:", {k: v["W25_T3"]["total_return"] for k, v in grid.items()})

    # 2) 核心方案样本内外 / 成本 / 剔除最佳年
    sid = {i: screen_e3(C, V, i, 0.30, 0.50) for i in range(250, len(cal)) if cal[i] in rb}
    w, _ = make_screened_weights(codes, C, V, H, cal, rb,
                                 lambda i: sid.get(i, np.array([], dtype=int)),
                                 lambda i, ix: score_momentum(C, i, ix, 25),
                                 3, abs_filter=True)
    r = bt.run(w, "core")
    eq, tr = r["equity"], r["trades"]
    for label, ps, pe in [("样本内2021-2023", START, "2023-12-31"),
                          ("样本外2024-2026", "2024-01-01", END)]:
        e = eq.loc[ps:pe].copy()
        e["equity"] = e["equity"] / e["equity"].iloc[0] * CAP
        t = tr[(tr["date"] >= ps) & (tr["date"] <= pe)] if not tr.empty else tr
        m = calc_metrics(e, t, CAP)
        res[label] = {k: m[k] for k in ("total_return", "annual_return", "max_drawdown",
                                        "sharpe", "win_rate", "round_trips")}
    yearly = {y: round(float(g.iloc[-1] / g.iloc[0] - 1), 4)
              for y, g in eq["equity"].groupby(eq.index.str[:4])}
    res["年度收益"] = yearly
    dr = eq["equity"].pct_change().fillna(0)
    drop = {}
    for y in sorted(yearly, key=lambda x: -yearly[x])[:2]:
        d = dr.copy(); d[eq.index.str[:4] == y] = 0
        drop[f"剔除{y}年"] = round(float((1 + d).cumprod().iloc[-1] - 1), 4)
    res["剔除最佳年"] = drop
    cs = {}
    for slip in (0.0005, 0.001, 0.002, 0.003):
        b = Backtester(panel, capital=CAP, cost=CostModel(slippage_rate=slip),
                       calendar=eval_cal, is_etf=True)
        m, _ = evaluate(b, w, "cost")
        cs[f"单边滑点{slip:.2%}"] = {k: m[k] for k in ("total_return", "max_drawdown", "round_trips")}
    res["成本敏感性"] = cs
    print("样本内外:", {k: v["total_return"] for k, v in res.items() if k.startswith("样本")},
          "剔除最佳年:", drop, "成本:", {k: v["total_return"] for k, v in cs.items()})
    (OUT / "screened_etf_robustness_report.json").write_text(
        json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print("已保存:", OUT / "screened_etf_robustness_report.json")


if __name__ == "__main__":
    main()
