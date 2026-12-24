#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统一口径重跑 11 套公开策略（P1-4 / 待确认7 闭环）。

使用 config.py 统一全历史清洗、预热起点、评估起点、截止日、成本模型与阈值，
输出唯一横向表 results/unified_11_strategies.json/.csv，替代旧版两表混用口径。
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
from strategies import STRATEGIES

OUT = Path(__file__).parent / "results"


def main():
    panel, rejected = load_panel(CORE_POOL, start=DATA_START, end=END, return_rejected=True)
    panel_str = {c: df.set_axis(df.index.strftime("%Y-%m-%d")) for c, df in panel.items()}
    all_cal = sorted(set().union(*[set(df.index.strftime("%Y-%m-%d")) for df in panel.values()]))
    eval_cal = [d for d in all_cal if d >= EVAL_START]
    report, curves = {}, {}
    for name, fn in STRATEGIES.items():
        try:
            w = fn(panel_str)
            if name == "基准_沪深300买入持有":
                # 与统一基准 B1 一致：在评估日历首日建仓，避免落在预热区间导致空仓
                w = {d: ({"510300": 1.0} if i == 0 else None) for i, d in enumerate(eval_cal)}
            bt = Backtester(panel, capital=CAPITAL, cost=COST, calendar=eval_cal,
                            rebalance_threshold=REBALANCE_THRESHOLD, is_etf=True)
            r = bt.run(w, name)
            m = calc_metrics(r["equity"], r["trades"], CAPITAL)
            report[name] = m
            curves[name] = r["equity"]["equity"]
            print(f"{name:36s} 收益={m['total_return']:9.2%} 年化={m['annual_return']:8.2%} "
                  f"回撤={m['max_drawdown']:8.2%} 回合={m['round_trips']:4d}")
        except Exception as e:
            print(f"[FAIL] {name}: {e}")
    df = pd.DataFrame(report).T
    df.to_csv(OUT / "unified_11_strategies.csv", encoding="utf-8-sig")
    pd.DataFrame(curves).to_csv(OUT / "unified_11_strategies_equity_curves.csv", encoding="utf-8-sig")
    payload = {"meta": make_meta("unified_11_strategies.py", {
        "pool_size": len(panel), "rejected": rejected,
        "replaces": "主报告旧版11套策略横向表与最终候选口径混用",
        "n_strategies": len(report),
    }), "strategies": report}
    (OUT / "unified_11_strategies.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("已写入 results/unified_11_strategies.json")


if __name__ == "__main__":
    main()
