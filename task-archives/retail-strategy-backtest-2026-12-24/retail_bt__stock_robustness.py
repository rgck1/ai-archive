#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""个股激进策略稳健性检验：参数邻域、成本敏感性、池子扰动、分年度、样本内外"""
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from engine import Backtester, CostModel, calc_metrics
from stock_data import load_stock_panel
from stock_aggressive import build_matrix, make_weights, extra_risk
from aggressive import yearly_returns, rolling_1y_stats

OUT = Path(__file__).parent / "results"
START, END = "2021-01-04", "2026-12-22"
CAP = 100000.0


def run_one(bt, w, sub=None):
    r = bt.run(w, "tmp")
    eq, tr = r["equity"], r["trades"]
    if sub:
        eq = eq.loc[sub[0]:sub[1]].copy()
        eq["equity"] = eq["equity"] / eq["equity"].iloc[0] * CAP
        tr = tr[(tr["date"] >= sub[0]) & (tr["date"] <= sub[1])] if not tr.empty else tr
    return eq, tr


def summarize(eq, tr):
    m = calc_metrics(eq, tr, CAP)
    m["rolling_1y"] = rolling_1y_stats(eq)
    return m


def main():
    panel, info = load_stock_panel(START, END)
    cal = sorted(set().union(*[set(d.index.astype(str)) for d in panel.values()]))
    close, vol = build_matrix(panel, cal)
    rng = np.random.default_rng(20261224)

    res = {"meta": {"start": START, "end": END, "clean": info["stats"]["clean"]}}

    # 1) 参数邻域：窗口 x TopN
    grid = {}
    bt0 = Backtester(panel, capital=CAP, calendar=cal, is_etf=False)
    for win in (15, 18, 20, 22, 25, 30):
        for topn in (1, 2, 3):
            w = make_weights(close, vol, cal, win, "M", topn, abs_filter=False, mode="reversal")
            eq, tr = run_one(bt0, w)
            m = summarize(eq, tr)
            grid[f"W{win}_T{topn}"] = {"total_return": m["total_return"],
                                      "annual_return": m["annual_return"],
                                      "max_drawdown": m["max_drawdown"],
                                      "pct_ge_100": m["rolling_1y"]["pct_ge_100"]}
    res["param_grid"] = grid
    print("参数邻域 W20:", {k: v["total_return"] for k, v in grid.items() if k.startswith("W20")})

    # 2) 核心策略 S11 成本敏感性
    w11 = make_weights(close, vol, cal, 20, "M", 1, abs_filter=False, mode="reversal")
    cost_sens = {}
    for slip in (0.0005, 0.001, 0.002, 0.003):
        bt = Backtester(panel, capital=CAP, cost=CostModel(slippage_rate=slip),
                        calendar=cal, is_etf=False)
        eq, tr = run_one(bt, w11)
        cost_sens[f"单边滑点{slip:.2%}"] = summarize(eq, tr)
    res["cost_sensitivity"] = cost_sens
    print("成本敏感性:", {k: v["total_return"] for k, v in cost_sens.items()})

    # 3) S11 分年度、剔除最佳年份、样本内外
    eq11, tr11 = run_one(bt0, w11)
    yearly = yearly_returns(eq11)
    eq_dr = eq11["equity"].pct_change().fillna(0)
    drop_best = {}
    for y in sorted(yearly, key=lambda x: -yearly[x])[:2]:
        mask = eq11.index.str[:4] == y
        dr = eq_dr.copy()
        dr[mask] = 0.0
        drop_best[f"剔除{y}年"] = round(float((1 + dr).cumprod().iloc[-1] - 1), 4)
    res["yearly"] = yearly
    res["drop_best_years"] = drop_best
    res["in_sample_2021_2023"] = summarize(*run_one(bt0, w11, (START, "2023-12-31")))
    res["out_sample_2024_2026"] = summarize(*run_one(bt0, w11, ("2024-01-01", END)))
    print("分年度:", yearly, "剔除最佳年:", drop_best)

    # 4) 随机池子扰动（各抽 800/1200 只，各 20 次）
    codes = sorted(panel.keys())
    perturb = {}
    for n in (800, 1200):
        vals, dds = [], []
        for _ in range(20):
            sub = set(rng.choice(codes, size=n, replace=False).tolist())
            sub_panel = {c: panel[c] for c in sub}
            b = Backtester(sub_panel, capital=CAP, calendar=cal, is_etf=False)
            wsub = make_weights(close[list(sub)], vol[list(sub)], cal, 20, "M", 1,
                                abs_filter=False, mode="reversal")
            e, t = run_one(b, wsub)
            m = calc_metrics(e, t, CAP)
            vals.append(m["total_return"])
            dds.append(m["max_drawdown"])
        perturb[f"随机{n}只"] = {"median_return": round(float(np.median(vals)), 4),
                                "p10_return": round(float(np.quantile(vals, 0.1)), 4),
                                "p90_return": round(float(np.quantile(vals, 0.9)), 4),
                                "positive_share": round(float(np.mean(np.array(vals) > 0)), 3),
                                "median_max_dd": round(float(np.median(dds)), 4)}
    res["pool_perturbation"] = perturb
    print("池子扰动:", perturb)

    # 5) 极端单笔核查：按每笔买入价格与之后最高/最低价检查是否有异常跳变
    bt_detail = Backtester(panel, capital=CAP, calendar=cal, is_etf=False)
    r11 = bt_detail.run(w11, "S11")
    tr = r11["trades"]
    buys = tr[tr["side"] == "BUY"].copy()
    jumps = []
    for _, row in buys.iterrows():
        c, d = row["code"], row["date"]
        s = panel[c]["close"].astype(float)
        if d in s.index.astype(str):
            p0 = float(s.loc[d])
            nxt = s.index[s.index.astype(str) > d]
            if len(nxt):
                p1 = float(s.loc[nxt[0]])
                jumps.append(abs(p1 / p0 - 1))
    res["buy_next_day_jump"] = {"median": round(float(np.median(jumps)), 4),
                                "max": round(float(np.max(jumps)), 4),
                                "pct_gt_20": round(float(np.mean(np.array(jumps) > 0.20)), 4)}
    res["s11_extra_risk"] = extra_risk(eq11, tr11)

    (OUT / "stock_robustness_report.json").write_text(
        json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n已保存:", OUT / "stock_robustness_report.json")


if __name__ == "__main__":
    main()
