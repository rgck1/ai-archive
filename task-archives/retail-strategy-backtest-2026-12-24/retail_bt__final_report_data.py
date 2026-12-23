#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成最终报告所需的精确数据：资金曲线、分账组合、交易明细、月度统计"""

import json
import sys
from pathlib import Path
import pandas as pd
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from data import load_panel, CORE_POOL
from engine import Backtester, CostModel, calc_metrics
from strategies import momentum_rotation, rebalance_5050

OUT = Path(__file__).parent / "results"
START, END = "2019-01-01", "2026-12-22"


def main():
    panel = load_panel(CORE_POOL, start=START, end=END)
    panel_str = {c: df.set_axis(df.index.strftime("%Y-%m-%d")) for c, df in panel.items()}
    cal = sorted(set().union(*[set(df.index.astype(str)) for df in panel_str.values()]))
    cost = CostModel()

    w_mom = momentum_rotation(panel_str, window=25, freq="M", topn=1)
    w_reb = rebalance_5050(panel_str)
    bt_mom = Backtester(panel, capital=100000.0, cost=cost, calendar=cal).run(w_mom, "动量Top1")
    bt_reb = Backtester(panel, capital=100000.0, cost=cost, calendar=cal).run(w_reb, "股债再平衡")

    # 分账组合：50%资金跑股债再平衡 + 50%资金跑动量轮动（独立子账户，不互相调剂）
    eq = (bt_mom["equity"]["equity"] + bt_reb["equity"]["equity"]) / 2
    split_eq = pd.DataFrame({"equity": eq, "cash": (bt_mom["equity"]["cash"] + bt_reb["equity"]["cash"]) / 2,
                             "position_value": eq - (bt_mom["equity"]["cash"] + bt_reb["equity"]["cash"]) / 2})
    split_trades = pd.concat([bt_mom["trades"], bt_reb["trades"]], ignore_index=True)
    split_m = calc_metrics(split_eq, split_trades, 100000.0)

    # 各区间绩效
    periods = {
        "全区间_2019-2026": ("2019-01-01", "2026-12-22"),
        "样本内_2019-2023": ("2019-01-01", "2023-12-31"),
        "样本外_2024-2026": ("2024-01-01", "2026-12-22"),
        "最近一年": ("2025-12-22", "2026-12-22"),
    }
    def period_metrics(res, ps, pe):
        e = res["equity"].loc[ps:pe].copy()
        # 同步缩放权益与持仓市值，保持 avg_exposure = position_value/equity 口径正确
        scale = 100000.0 / e["equity"].iloc[0]
        for col in ("equity", "cash", "position_value"):
            if col in e.columns:
                e[col] = e[col] * scale
        tr = res["trades"]
        tr = tr[(tr["date"] >= ps) & (tr["date"] <= pe)] if not tr.empty else tr
        return calc_metrics(e, tr, 100000.0)

    split_res = {"equity": split_eq, "trades": split_trades}
    summary = {
        "A_动量25日月频Top1": {k: period_metrics(bt_mom, *v) for k, v in periods.items()},
        "B_股债50/50再平衡": {k: period_metrics(bt_reb, *v) for k, v in periods.items()},
        "F_分账50%股债+50%动量": {k: period_metrics(split_res, *v) for k, v in periods.items()},
    }

    # 分年度收益
    def yearly(res):
        e = res["equity"]["equity"]
        return {y: round(float(g.iloc[-1] / g.iloc[0] - 1), 4) for y, g in e.groupby(e.index.str[:4])}
    summary["yearly"] = {
        "A_动量25日月频Top1": yearly(bt_mom),
        "B_股债50/50再平衡": yearly(bt_reb),
        "F_分账组合": yearly(split_res),
    }

    # 最大回撤发生区间（A策略）
    e = bt_mom["equity"]["equity"]
    dd = e / e.cummax() - 1
    trough = dd.idxmin()
    peak = e.loc[:trough].idxmax()
    summary["A_max_dd_window"] = {"peak": peak, "trough": trough, "dd": float(dd.min())}

    # 资金曲线导出（每5个交易日采样，减小文件体积，保持趋势）
    curve = pd.DataFrame({
        "A_动量Top1": bt_mom["equity"]["equity"],
        "B_股债再平衡": bt_reb["equity"]["equity"],
        "F_分账组合": eq,
        "基准_沪深300": bt_mom["equity"]["equity"] * 0 + 100000.0  # 占位，下面替换
    })
    # 用真实510300买入持有曲线作基准
    w_bh = {d: ({"510300": 1.0} if i == 0 else None) for i, d in enumerate(cal)}
    bt_bh = Backtester(panel, capital=100000.0, cost=cost, calendar=cal).run(w_bh)
    curve["基准_沪深300"] = bt_bh["equity"]["equity"]
    curve.sample_frac = None
    curve_out = curve.iloc[::5].copy()
    curve_out.loc[curve.index[-1]] = curve.iloc[-1]
    curve_out.to_csv(OUT / "report_equity_curves.csv", encoding="utf-8-sig")

    # 交易明细
    bt_mom["trades"].to_csv(OUT / "A_momentum_trades.csv", index=False, encoding="utf-8-sig")

    # 月度胜率（A策略）
    e_dt = e.copy()
    e_dt.index = pd.to_datetime(e_dt.index)
    mret = e_dt.resample("ME").last().pct_change().dropna()
    summary["A_monthly_win_rate"] = round(float((mret > 0).mean()), 4)
    summary["A_best_month"] = round(float(mret.max()), 4)
    summary["A_worst_month"] = round(float(mret.min()), 4)

    with open(OUT / "final_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    # 生成HTML用的精简曲线JSON
    curve_json = {
        "dates": list(curve_out.index),
        "A": [round(float(v), 1) for v in curve_out["A_动量Top1"]],
        "B": [round(float(v), 1) for v in curve_out["B_股债再平衡"]],
        "F": [round(float(v), 1) for v in curve_out["F_分账组合"]],
        "BH": [round(float(v), 1) for v in curve_out["基准_沪深300"]],
    }
    with open(OUT / "chart_data.json", "w", encoding="utf-8") as f:
        json.dump(curve_json, f, ensure_ascii=False)

    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
