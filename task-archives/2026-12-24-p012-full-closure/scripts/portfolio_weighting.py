#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""组合层稳健加权：固定50/50 vs 等权 vs 风险平价 vs CSCV稳定性加权（新 P2 第1项）。

- 底层子策略为统一口径 11 套中的 6 套低相关代表，先分别跑严格撮合权益曲线；
- 每季度首日仅用过去 252 交易日已实现收益重算组合层权重，季度内固定；
- 组合层权重 × 子策略当日展开持仓 → 送统一 Backtester 真实扣费撮合；
- 无杠杆、权重和=1、不使用任何 T 日之后信息。

输出 results/portfolio_weighting_report.json（含统一 meta）与资金曲线 CSV。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict, List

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
SUBS = [
    "股债50/50年度再平衡",
    "ETF动量Top1_25日月频",
    "双均线MA20/60空仓持债",
    "唐奇安20日突破",
    "ETF短期反转Top3_20日月频",
    "沪深300静态网格5%",
]
LOOKBACK = 252
M_BLOCKS = 8


def quarter_starts(cal: List[str]) -> List[str]:
    return [d for i, d in enumerate(cal[:-1]) if d[:7] != cal[i + 1][:7]
            and int(d[5:7]) in (3, 6, 9, 12)]


def stable_score(ret: pd.DataFrame, col: str) -> float:
    """CSCV 稳定性得分：8 个子块夏普的均值 - 1×标准差。"""
    x = ret[col].dropna()
    if len(x) < 100:
        return -9.0
    chunks = np.array_split(x.values, M_BLOCKS)
    sh = []
    for c in chunks:
        if len(c) < 5 or np.std(c) == 0:
            continue
        sh.append(float(np.mean(c) / np.std(c) * np.sqrt(252)))
    if not sh:
        return -9.0
    return float(np.mean(sh) - np.std(sh))


def weights_on_day(method: str, ret: pd.DataFrame, today: str, names: List[str]) -> Dict[str, float]:
    hist = ret.loc[:today].tail(LOOKBACK)
    if method == "equal":
        return {n: 1.0 / len(names) for n in names}
    if method == "risk_parity":
        vols = {n: float(hist[n].std() * np.sqrt(252)) for n in names}
        inv = {n: (1.0 / vols[n] if np.isfinite(vols[n]) and vols[n] > 1e-6 else 0.0)
               for n in names}
        s = sum(inv.values())
        return {n: (inv[n] / s if s > 0 else 1.0 / len(names)) for n in names}
    if method == "cscv_stability":
        sc = {n: stable_score(hist, n) for n in names}
        pos = {n: max(0.0, sc[n]) for n in names}
        s = sum(pos.values())
        return {n: (pos[n] / s if s > 0 else 1.0 / len(names)) for n in names}
    raise ValueError(method)


def main():
    panel = load_panel(CORE_POOL, start=DATA_START, end=END)
    panel_str = {c: df.set_axis(df.index.strftime("%Y-%m-%d")) for c, df in panel.items()}
    cal = sorted(set().union(*[set(df.index.strftime("%Y-%m-%d")) for df in panel.values()]))
    eval_cal = [d for d in cal if d >= EVAL_START]
    eval_set = set(eval_cal)

    sub_raw, sub_held, sub_curves, sub_rets, sub_metrics = {}, {}, {}, {}, {}
    for name in SUBS:
        w = STRATEGIES[name](panel_str)
        sub_raw[name] = {d: v for d, v in w.items() if d in eval_set}
        sub_held[name] = {d: v for d, v in fill_hold(w, cal).items() if d in eval_set}
        r = Backtester(panel, capital=CAPITAL, calendar=eval_cal, cost=COST,
                       rebalance_threshold=REBALANCE_THRESHOLD, is_etf=True, **STRICT).run(w, name)
        sub_curves[name] = r["equity"]["equity"]
        sub_rets[name] = sub_curves[name].pct_change()
        m = calc_metrics(r["equity"], r["trades"], CAPITAL)
        sub_metrics[name] = m
        print(f"子策略 {name:24s} 收益={m['total_return']:8.2%} 回撤={m['max_drawdown']:8.2%}")
    ret_df = pd.DataFrame(sub_rets).fillna(0.0)

    # 固定 50/50 基准（与推荐组合 C 同构：50%股债50/50 + 50%B0动量）
    w_reb_full = STRATEGIES["股债50/50年度再平衡"](panel_str)
    w_mom_full = STRATEGIES["ETF动量Top1_25日月频"](panel_str)
    c_blend = blend_weights(w_reb_full, w_mom_full, 0.5, 0.5, cal)
    fixed_w = {d: v for d, v in c_blend.items() if d in eval_set}

    qdays = [d for d in quarter_starts(eval_cal) if d >= "2021-04-01"]
    methods = ["fixed_5050", "equal", "risk_parity", "cscv_stability"]
    report, curves, weight_log = {}, {}, {}
    for method in methods:
        layer_w = {}
        cur_layer = {n: 1.0 / len(SUBS) for n in SUBS}
        for i, d in enumerate(eval_cal):
            if method == "fixed_5050":
                layer_w[d] = fixed_w[d]
                continue
            if d in qdays:
                cur_layer = weights_on_day(method, ret_df, d, SUBS)
                weight_log.setdefault(method, []).append(
                    {"date": d, "weights": {k: round(v, 4) for k, v in cur_layer.items()}})
            merged: Dict[str, float] = {}
            for n, lw in cur_layer.items():
                if lw <= 0:
                    continue
                for c, v in sub_held[n][d].items():
                    merged[c] = merged.get(c, 0.0) + lw * v
            layer_w[d] = merged
        r = Backtester(panel, capital=CAPITAL, calendar=eval_cal, cost=COST,
                       rebalance_threshold=REBALANCE_THRESHOLD, is_etf=True, **STRICT).run(
            layer_w, method)
        m = calc_metrics(r["equity"], r["trades"], CAPITAL)
        m["avg_exposure"] = round(float((r["equity"]["position_value"] /
                                         r["equity"]["equity"]).mean()), 4)
        m["double_path"] = double_path_stats(r["equity"], CAPITAL)
        report[method] = m
        curves[method] = r["equity"]["equity"]
        print(f"组合 {method:16s} 收益={m['total_return']:8.2%} 回撤={m['max_drawdown']:8.2%} "
              f"Calmar={m['calmar']:5.2f} 仓位={m['avg_exposure']:.3f} 回合={m['round_trips']}")

    pd.DataFrame(curves).to_csv(OUT / "portfolio_weighting_equity_curves.csv", encoding="utf-8-sig")
    payload = {
        "meta": make_meta("portfolio_weighting.py", {
            "sub_strategies": SUBS, "rebalance": "季度首日", "lookback_days": LOOKBACK,
            "cscv_blocks": M_BLOCKS, "cscv_score": "mean(block_sharpe) - 1.0*std(block_sharpe)",
            "leverage": "禁用", "strict_matching": STRICT,
        }),
        "methods": report,
        "weight_log": weight_log,
        "sub_strategy_metrics": sub_metrics,
    }
    (OUT / "portfolio_weighting_report.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("已写入 results/portfolio_weighting_report.json")


if __name__ == "__main__":
    main()
