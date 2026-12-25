#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""筛选后策略的稳健性复核：ETF大类旗舰+动态流动性筛、个股低波多因子参数邻域与样本内外"""
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from data import load_panel, CORE_POOL
from engine import Backtester, CostModel, calc_metrics
from stock_data import load_stock_panel
from screen_and_backtest import (DATA_START, START, END, CAP, build_matrices, month_ends,
                                 rolling_amt, rolling_vol, make_screened_weights,
                                 score_momentum, score_multifactor, stock_screen, evaluate)

OUT = Path(__file__).parent / "results"
ROOT = Path("D:/新建文件夹/2026-12-18-21-58-36/output/wudim_data")


def main():
    res = {}

    # ---------- E6：大类精选旗舰池 + 动态流动性筛 ----------
    core = load_panel(CORE_POOL, start=DATA_START, end=END)
    # 统一两个下载批次的成交量量纲（按原始CSV首行日期判断，而非截断后的面板）
    for c in core:
        raw = pd.read_csv(ROOT / "etf_universe" / f"{c}.csv", encoding="utf-8-sig", usecols=["date"], nrows=1)
        first_date = str(raw["date"].iloc[0])[:10]
        core[c]["volume"] = core[c]["volume"] * (100.0 if first_date <= "2019-12-31" else 1.0)
    ccal = sorted(set().union(*[set(d.index.astype(str)) for d in core.values()]))
    eval_cal = [d for d in ccal if d >= START]
    ccodes, cC, cO, cV, cH, cL = build_matrices(core, ccal)
    rb = set(month_ends(ccal))
    bt = Backtester(core, capital=CAP, calendar=eval_cal, is_etf=True)

    def e6_screen(i):
        if i < 250:
            return np.array([], dtype=int)
        amt = rolling_amt(cC, cV, i, 60)
        return np.where((cC[i] > 0) & (amt >= 3e7))[0]

    idx6 = {i: e6_screen(i) for i in range(250, len(ccal)) if ccal[i] in rb}
    e6 = {}
    for strat, scfn, topn, af in [
        ("M25_T1", lambda i, ix: score_momentum(cC, i, ix, 25), 1, True),
        ("M25_T3", lambda i, ix: score_momentum(cC, i, ix, 25), 3, True),
        ("M60_T1", lambda i, ix: score_momentum(cC, i, ix, 60), 1, True),
        ("M60_T3", lambda i, ix: score_momentum(cC, i, ix, 60), 3, True),
    ]:
        w, ps = make_screened_weights(ccodes, cC, cV, cH, ccal, rb,
                                      lambda i: idx6.get(i, np.array([], dtype=int)),
                                      scfn, topn, abs_filter=af)
        m, eq = evaluate(bt, w, "E6|" + strat)
        e6[strat] = {k: m[k] for k in ("total_return", "annual_return", "max_drawdown",
                                       "sharpe", "win_rate", "round_trips", "rolling_1y")}
        print("E6", strat, round(m["total_return"], 4), round(m["max_drawdown"], 4),
              "池均值", round(float(np.mean(list(ps.values()))), 1))
    res["E6_大类旗舰+动态流动性筛"] = e6

    # ---------- 个股低波多因子稳健性 ----------
    stk, info = load_stock_panel(DATA_START, END)
    scal = sorted(set().union(*[set(d.index.astype(str)) for d in stk.values()]))
    eval_s = [d for d in scal if d >= START]
    scodes, sC, sO, sV, sH, sL = build_matrices(stk, scal)
    srb = set(month_ends(scal))
    bt_s = Backtester(stk, capital=CAP, calendar=eval_s, is_etf=False)

    def screen_pct(i, p):
        if i < 250:
            return np.array([], dtype=int)
        amt = rolling_amt(sC, sV, i, 60)
        vol = rolling_vol(sC, i, 60)
        px = sC[i]
        valid = (px >= 2) & (px <= 50) & np.isfinite(amt) & (amt >= 3e7)
        valid &= (sV[i - 59:i + 1] > 0).sum(axis=0) >= 40
        cut = np.nanquantile(np.where(valid, vol, np.nan), 1 - p)
        return np.where(valid & (vol <= cut))[0]

    grid = {}
    for p in (0.20, 0.25, 0.28, 0.30, 0.32, 0.35, 0.40):
        sidx = {i: screen_pct(i, p) for i in range(250, len(scal)) if scal[i] in srb}
        for topn in (5, 10, 15):
            w, _ = make_screened_weights(scodes, sC, sV, sH, scal, srb,
                                         lambda i, d=sidx: d.get(i, np.array([], dtype=int)),
                                         lambda i, ix: score_multifactor(sC, sV, sH, i, ix),
                                         topn, abs_filter=False)
            m, eq = evaluate(bt_s, w, f"LV{int(p*100)}_T{topn}")
            grid[f"剔除{p:.0%}高波_T{topn}"] = {
                "total_return": m["total_return"], "annual_return": m["annual_return"],
                "max_drawdown": m["max_drawdown"], "round_trips": m["round_trips"]}
    res["低波阈值x持仓数网格"] = grid
    print("低波邻域 T10:", {k: v["total_return"] for k, v in grid.items() if k.endswith("T10")})

    # 核心组合 S2_低波30%|MULTI_T10 的样本内外/成本/剔除最佳年
    sidx = {i: screen_pct(i, 0.30) for i in range(250, len(scal)) if scal[i] in srb}
    w10, _ = make_screened_weights(scodes, sC, sV, sH, scal, srb,
                                   lambda i: sidx.get(i, np.array([], dtype=int)),
                                   lambda i, ix: score_multifactor(sC, sV, sH, i, ix),
                                   10, abs_filter=False)
    core_r = bt_s.run(w10, "core")
    eq, tr = core_r["equity"], core_r["trades"]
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
        b = Backtester(stk, capital=CAP, cost=CostModel(slippage_rate=slip),
                       calendar=eval_s, is_etf=False)
        m, _ = evaluate(b, w10, "cost")
        cs[f"单边滑点{slip:.2%}"] = {k: m[k] for k in ("total_return", "max_drawdown", "round_trips")}
    res["成本敏感性"] = cs
    print("样本内外:", {k: v["total_return"] for k, v in res.items() if k.startswith("样本")})
    print("剔除最佳年:", drop, "成本:", {k: v["total_return"] for k, v in cs.items()})

    (OUT / "screened_robustness_report.json").write_text(
        json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print("已保存:", OUT / "screened_robustness_report.json")


if __name__ == "__main__":
    main()
