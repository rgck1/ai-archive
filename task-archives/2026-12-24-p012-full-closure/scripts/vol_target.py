#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""波动率目标 / 动态仓位 + 回撤预算（新 P1 第2项）。

无未来函数设计：
- t 日收盘用「未缩放基准策略」截至 t 日的已实现日收益估计 60 日年化波动率与当前回撤；
- 计算 t 日目标仓位系数 scale = min(1, target_vol / realized_vol) × dd_budget，不加杠杆；
- 以 scale × 基准目标权重在 t+1 开盘成交，全部成本与整手约束由统一 Backtester 处理。
风险估计输入为未缩放基准权益序列，避免「缩放后权益→再算缩放」的循环依赖；
该序列在 t 日收盘完全可得，故不构成前视。

输出 results/vol_target_report.json（含统一 meta）与资金曲线 CSV。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from config import (CAPITAL, COST, DATA_START, EVAL_START, END, REBALANCE_THRESHOLD,
                    make_meta)
from data import load_panel, CORE_POOL
from engine import Backtester, calc_metrics
from strategies import STRATEGIES
from final_candidates import blend_weights, fill_hold
from risk_and_target_analysis import double_path_stats

OUT = Path(__file__).parent / "results"
STRICT = dict(strict_matching=True, min_amount_ratio=100.0, suspension_reject_days=5)
VOL_WINDOW = 60


def scale_series(base_eq: pd.Series, target_vol: float | None,
                 dd_budget: bool = False) -> pd.Series:
    """生成每日目标仓位系数（仅用 <= t 信息）。"""
    ret = base_eq.pct_change()
    rv = ret.rolling(VOL_WINDOW, min_periods=20).std() * np.sqrt(252)
    dd = base_eq / base_eq.cummax() - 1.0
    scale = pd.Series(1.0, index=base_eq.index)
    if target_vol is not None:
        scale = np.minimum(1.0, target_vol / rv.replace(0, np.nan))
    if dd_budget:
        budget = pd.Series(1.0, index=base_eq.index)
        budget[dd <= -0.15] = 0.5
        budget[dd <= -0.25] = 0.0
        scale = scale * budget
    return scale.fillna(0.0).clip(0.0, 1.0)


def main():
    panel = load_panel(CORE_POOL, start=DATA_START, end=END)
    cal = sorted(set().union(*[set(df.index.strftime("%Y-%m-%d")) for df in panel.values()]))
    eval_cal = [d for d in cal if d >= EVAL_START]
    panel_str = {c: df.set_axis(df.index.strftime("%Y-%m-%d")) for c, df in panel.items()}
    eval_set = set(eval_cal)
    # 保留原始「None=不调仓」语义，确保 base 与统一口径完全一致
    w_mom_raw = STRATEGIES["ETF动量Top1_25日月频"](panel_str)
    w_reb_raw = STRATEGIES["股债50/50年度再平衡"](panel_str)
    blended = blend_weights(w_reb_raw, w_mom_raw, 0.5, 0.5, cal)
    base_weights = {
        "C_推荐组合": {d: v for d, v in blended.items() if d in eval_set},
        "B0_动量Top1": {d: v for d, v in w_mom_raw.items() if d in eval_set},
    }
    variants = [
        ("base", None, False),
        ("vol20", 0.20, False),
        ("vol15", 0.15, False),
        ("vol20_ddbudget", 0.20, True),
        ("vol15_ddbudget", 0.15, True),
    ]
    report, curves = {}, {}
    for bname, bw in base_weights.items():
        base_r = Backtester(panel, capital=CAPITAL, calendar=eval_cal, cost=COST,
                            rebalance_threshold=REBALANCE_THRESHOLD, is_etf=True, **STRICT).run(
            bw, f"{bname}|base")
        base_eq = base_r["equity"]["equity"]
        report[bname] = {}
        for vname, tv, ddb in variants:
            sc = scale_series(base_eq, tv, ddb)
            sw = {}
            for d in eval_cal:
                s = float(sc.loc[d])
                sw[d] = None if bw[d] is None else (
                    {c: v * s for c, v in bw[d].items() if s > 0} if s > 0 else {})
            r = Backtester(panel, capital=CAPITAL, calendar=eval_cal, cost=COST,
                           rebalance_threshold=REBALANCE_THRESHOLD, is_etf=True, **STRICT).run(
                sw, f"{bname}|{vname}")
            m = calc_metrics(r["equity"], r["trades"], CAPITAL)
            m["avg_exposure"] = round(float((r["equity"]["position_value"] /
                                             r["equity"]["equity"]).mean()), 4)
            m["avg_scale"] = round(float(sc.mean()), 4)
            m["daily_scale_min"] = round(float(sc.min()), 4)
            m["double_path"] = double_path_stats(r["equity"], CAPITAL)
            report[bname][vname] = m
            curves[f"{bname}|{vname}"] = r["equity"]["equity"]
            print(f"{bname:12s} {vname:16s} 收益={m['total_return']:8.2%} 回撤={m['max_drawdown']:8.2%} "
                  f"Calmar={m['calmar']:5.2f} 仓位={m['avg_exposure']:.3f} 回合={m['round_trips']}")
    pd.DataFrame(curves).to_csv(OUT / "vol_target_equity_curves.csv", encoding="utf-8-sig")
    payload = {"meta": make_meta("vol_target.py", {
        "vol_window_days": VOL_WINDOW,
        "target_vols": [0.15, 0.20],
        "dd_budget": {"tier1": "基准回撤<=-15%时仓位减半", "tier2": "基准回撤<=-25%时清仓"},
        "leverage": "禁用（scale上限1.0）",
        "risk_estimate_basis": "未缩放基准策略截至T日已实现权益（causal，无循环依赖）",
        "strict_matching": STRICT,
    }), "strategies": report}
    (OUT / "vol_target_report.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("已写入 results/vol_target_report.json")


if __name__ == "__main__":
    main()
