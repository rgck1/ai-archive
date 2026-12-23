#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""稳健性检验：参数邻域 / 成本敏感性 / 池子扰动 / 分年度 / 剔除最佳年份"""

import json
import sys
import random
from pathlib import Path
import pandas as pd
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from data import load_panel, CORE_POOL
from engine import Backtester, CostModel, calc_metrics
from strategies import momentum_rotation, rebalance_5050, buy_hold

OUT = Path(__file__).parent / "results"
OUT.mkdir(parents=True, exist_ok=True)
START, END = "2019-01-01", "2026-12-22"


def run_one(panel, cal, weights, cost=None, capital=100000.0):
    bt = Backtester(panel, capital=capital, cost=cost or CostModel(), calendar=cal)
    res = bt.run(weights)
    return res, calc_metrics(res["equity"], res["trades"], capital)


def yearly_returns(res):
    eq = res["equity"]["equity"] if isinstance(res, dict) else res
    return {str(y): round(float(g.iloc[-1] / g.iloc[0] - 1), 4)
            for y, g in eq.groupby(eq.index.str[:4])}


def main():
    panel = load_panel(CORE_POOL, start=START, end=END)
    panel_str = {c: df.set_axis(df.index.strftime("%Y-%m-%d")) for c, df in panel.items()}
    cal = sorted(set().union(*[set(df.index.astype(str)) for df in panel_str.values()]))
    report = {}

    # 1) 参数邻域（动量窗口 × TopN × 频率）
    grid = []
    for w in [15, 20, 25, 30, 35, 60]:
        for freq in ["M", "W"]:
            for topn in [1, 2]:
                weights = momentum_rotation(panel_str, window=w, freq=freq, topn=topn)
                _, m = run_one(panel, cal, weights)
                grid.append({"window": w, "freq": freq, "topn": topn,
                             "annual": m["annual_return"], "max_dd": m["max_drawdown"],
                             "sharpe": m["sharpe"], "win_rate": m["win_rate"],
                             "round_trips": m["round_trips"]})
    report["param_grid"] = grid
    gdf = pd.DataFrame(grid)
    print("=== 参数邻域（动量TopN）===")
    print(gdf.sort_values("annual", ascending=False).to_string(index=False, float_format=lambda x: f"{x:.3f}"))

    # 2) 成本敏感性（基准策略：25日月频Top1）
    base_w = momentum_rotation(panel_str, window=25, freq="M", topn=1)
    sens = []
    for slip in [0.0005, 0.001, 0.002, 0.003]:
        cm = CostModel(commission_rate=0.00025, min_commission=5.0, slippage_rate=slip)
        _, m = run_one(panel, cal, base_w, cost=cm)
        sens.append({"slippage_per_side": slip, "annual": m["annual_return"],
                     "max_dd": m["max_drawdown"], "sharpe": m["sharpe"],
                     "total_return": m["total_return"]})
    report["cost_sensitivity"] = sens
    print("\n=== 成本敏感性（单边滑点）===")
    print(pd.DataFrame(sens).to_string(index=False, float_format=lambda x: f"{x:.4f}"))

    # 3) 池子扰动：随机抽取 12/16 只 ETF 各 20 次
    pool_codes = [c for c in panel_str if c not in ("511010", "511880", "511220")]
    rng = random.Random(42)
    pert = []
    for size in [12, 16]:
        for k in range(20):
            sub = rng.sample(pool_codes, size)
            w = momentum_rotation(panel_str, pool={c: c for c in sub}, window=25, freq="M", topn=1)
            _, m = run_one(panel, cal, w)
            pert.append({"pool_size": size, "seed": k, "annual": m["annual_return"],
                         "max_dd": m["max_drawdown"], "sharpe": m["sharpe"]})
    report["pool_perturbation"] = pert
    pdf = pd.DataFrame(pert)
    print("\n=== 池子扰动统计 ===")
    print(pdf.groupby("pool_size")[["annual", "max_dd", "sharpe"]].agg(["mean", "min", "max"]).to_string(float_format=lambda x: f"{x:.3f}"))

    # 4) 基准策略分年度 + 剔除最佳年份
    res, m = run_one(panel, cal, base_w)
    yrs = yearly_returns(res)
    report["yearly_returns"] = yrs
    report["base_metrics"] = m
    best_year = max(yrs, key=yrs.get)
    eq = res["equity"]["equity"].copy()
    # 剔除最佳年份收益：将该年日收益置0后重新累乘
    mask = eq.index.str.startswith(best_year)
    if mask.any():
        dr = eq.pct_change().fillna(0)
        dr.loc[mask] = 0
        eq2 = (1 + dr).cumprod() * 100000
        report["ex_best_year_return"] = round(float(eq2.iloc[-1] / 100000 - 1), 4)
    print("\n=== 分年度收益（25日动量月频Top1）===")
    print(yrs)
    print("剔除最佳年份", best_year, "后累计收益:", report.get("ex_best_year_return"))

    # 5) 对照：股债50/50 分年度
    res2, m2 = run_one(panel, cal, rebalance_5050(panel_str))
    report["rebalance_metrics"] = m2
    report["rebalance_yearly"] = yearly_returns(res2)

    with open(OUT / "robustness_report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print("\n稳健性报告已保存:", OUT / "robustness_report.json")


if __name__ == "__main__":
    main()
