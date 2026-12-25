#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""批量跑公开策略回测，输出绩效对比、资金曲线与交易明细"""

import json
import sys
from pathlib import Path
import pandas as pd
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from data import load_panel, CORE_POOL, ROTATION_POOL
from engine import Backtester, CostModel, calc_metrics
from strategies import STRATEGIES

OUT = Path(__file__).parent / "results"
OUT.mkdir(parents=True, exist_ok=True)

START, END = "2019-01-01", "2026-12-22"
PERIODS = {
    "全区间_2019-2026": (START, END),
    "样本内_2019-2023": ("2019-01-01", "2023-12-31"),
    "样本外_2024-2026": ("2024-01-01", "2026-12-22"),
    "最近一年_2025-12至2026-12": ("2025-12-22", "2026-12-22"),
}


def slice_metrics(res, p_start, p_end, capital=100000.0):
    eq = res["equity"].loc[p_start:p_end].copy()
    if len(eq) < 10:
        return None
    eq["equity"] = eq["equity"] / eq["equity"].iloc[0] * capital
    eq["position_value"] = eq["position_value"] / eq["equity"].iloc[0] * eq["equity"].iloc[0]
    tr = res["trades"]
    if not tr.empty:
        tr = tr[(tr["date"] >= p_start) & (tr["date"] <= p_end)].copy()
    m = calc_metrics(eq, tr, capital=capital)
    return m, eq


def main():
    panel = load_panel(CORE_POOL, start=START, end=END)
    print(f"加载 qfq ETF: {len(panel)} 只，日期 {min(df.index.min() for df in panel.values()).date()} ~ {max(df.index.max() for df in panel.values()).date()}")
    calendar = sorted(set().union(*[set(df.index.strftime("%Y-%m-%d")) for df in panel.values()]))
    # 策略层统一使用字符串日期索引，避免 DatetimeIndex 与字符串混用导致定位异常
    panel_str = {c: df.set_axis(df.index.strftime("%Y-%m-%d")) for c, df in panel.items()}
    cost = CostModel()
    all_results = {}
    curves = {}

    for name, fn in STRATEGIES.items():
        try:
            weights = fn(panel_str)
            bt = Backtester(panel, capital=100000.0, cost=cost, calendar=calendar)
            res = bt.run(weights, name=name)
            all_results[name] = {"periods": {}}
            curves[name] = res["equity"]["equity"]
            for pname, (ps, pe) in PERIODS.items():
                sm = slice_metrics(res, ps, pe)
                if sm:
                    all_results[name]["periods"][pname] = sm[0]
            print(f"[OK] {name}: 全区间总收益={all_results[name]['periods']['全区间_2019-2026']['total_return']:.2%}, "
                  f"最大回撤={all_results[name]['periods']['全区间_2019-2026']['max_drawdown']:.2%}")
        except Exception as e:
            print(f"[FAIL] {name}: {e}")
            import traceback
            traceback.print_exc()

    # 保存绩效汇总
    with open(OUT / "strategy_metrics.json", "w", encoding="utf-8") as f:
        json.dump(all_results, f, ensure_ascii=False, indent=2)

    # 保存资金曲线
    curve_df = pd.DataFrame(curves).sort_index()
    curve_df.to_csv(OUT / "equity_curves.csv", encoding="utf-8-sig")

    # 生成对比表（全区间 + 样本外 + 最近一年）
    rows = []
    for name, d in all_results.items():
        p = d["periods"]
        r = p.get("全区间_2019-2026", {})
        o = p.get("样本外_2024-2026", {})
        y = p.get("最近一年_2025-12至2026-12", {})
        rows.append({
            "策略": name,
            "全区间总收益": r.get("total_return"),
            "全区间年化": r.get("annual_return"),
            "最大回撤": r.get("max_drawdown"),
            "夏普": r.get("sharpe"),
            "卡玛": r.get("calmar"),
            "胜率": r.get("win_rate"),
            "盈亏比": r.get("profit_loss_ratio"),
            "回合数": r.get("round_trips"),
            "订单数": r.get("total_orders"),
            "平均仓位": r.get("avg_exposure"),
            "样本外年化": o.get("annual_return"),
            "样本外回撤": o.get("max_drawdown"),
            "近一年收益": y.get("total_return"),
            "近一年回撤": y.get("max_drawdown"),
        })
    df = pd.DataFrame(rows).sort_values("全区间年化", ascending=False)
    df.to_csv(OUT / "strategy_comparison.csv", index=False, encoding="utf-8-sig")
    print("\n=== 策略对比（全区间按年化排序）===")
    print(df.to_string(index=False, float_format=lambda x: f"{x:.3f}"))


if __name__ == "__main__":
    main()
