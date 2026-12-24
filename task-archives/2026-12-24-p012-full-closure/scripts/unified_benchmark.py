#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统一口径唯一基准发布（P0-1 / 改进1）：消除 B0 跨报告 +224.24% vs +197.32% 冲突。

口径：全历史 qfq 清洗 -> 固定预热 WARMUP_START -> 固定评估起点 EVAL_START ->
统一截止 END -> 统一 CostModel / rebalance_threshold / 引擎。
screen_and_backtest 与 stock_aggressive 共用本脚本计算 B0/B1，只保留一套数值。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from config import (CAPITAL, COST, DATA_START, EVAL_START, END, REBALANCE_THRESHOLD,
                    make_meta)
from data import load_panel, CORE_POOL
from engine import Backtester, calc_metrics
from strategies import momentum_rotation

OUT = Path(__file__).parent / "results"


def main():
    panel, rejected = load_panel(CORE_POOL, start=DATA_START, end=END, return_rejected=True)
    all_cal = sorted(set().union(*[set(d.index.strftime("%Y-%m-%d")) for d in panel.values()]))
    eval_cal = [d for d in all_cal if d >= EVAL_START]
    bt = Backtester(panel, capital=CAPITAL, cost=COST, calendar=eval_cal,
                    rebalance_threshold=REBALANCE_THRESHOLD, is_etf=True)
    names = {
        "B0_ETF动量25日月频Top1": momentum_rotation(panel, window=25, freq="M", topn=1),
    }
    report = {}
    curves = {}
    for name, w in names.items():
        r = bt.run(w, name)
        m = calc_metrics(r["equity"], r["trades"], CAPITAL)
        report[name] = m
        curves[name] = r["equity"]["equity"]
        print(f"{name}: 收益={m['total_return']:.2%} 年化={m['annual_return']:.2%} "
              f"回撤={m['max_drawdown']:.2%} 胜率={m['win_rate']} 回合={m['round_trips']}")
    b1w = {d: ({"510300": 1.0} if i == 0 else None) for i, d in enumerate(eval_cal)}
    r = bt.run(b1w, "B1_沪深300ETF持有")
    m = calc_metrics(r["equity"], r["trades"], CAPITAL)
    report["B1_沪深300ETF持有"] = m
    curves["B1_沪深300ETF持有"] = r["equity"]["equity"]
    print(f"B1_沪深300ETF持有: 收益={m['total_return']:.2%} 年化={m['annual_return']:.2%} "
          f"回撤={m['max_drawdown']:.2%} 回合={m['round_trips']}")

    payload = {"meta": make_meta("unified_benchmark.py", {
        "pool_size": len(panel), "pool_codes": sorted(panel.keys()),
        "rejected": rejected, "warmup_start": DATA_START, "eval_start": EVAL_START,
        "end": END, "first_rebal_date": eval_cal[0],
        "replaces": {"old_B0_screened": "+224.24%", "old_B0_stock_report": "+197.32%"},
    }), "benchmarks": report}
    (OUT / "unified_benchmark.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    pd.DataFrame(curves).to_csv(OUT / "unified_benchmark_equity_curves.csv", encoding="utf-8-sig")
    return payload


if __name__ == "__main__":
    main()
