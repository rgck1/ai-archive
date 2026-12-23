#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""最终候选方案：防守打底+动量卫星、绝对动量切债改良版"""

import json
import sys
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from data import load_panel, CORE_POOL
from engine import Backtester, CostModel, calc_metrics
from strategies import momentum_rotation, rebalance_5050

OUT = Path(__file__).parent / "results"
START, END = "2019-01-01", "2026-12-22"
PERIODS = {
    "全区间_2019-2026": ("2019-01-01", "2026-12-22"),
    "样本内_2019-2023": ("2019-01-01", "2023-12-31"),
    "样本外_2024-2026": ("2024-01-01", "2026-12-22"),
    "最近一年": ("2025-12-22", "2026-12-22"),
}


def fill_hold(weights, days):
    """把 None（不调仓）展开为当日实际目标持仓"""
    cur = {}
    out = {}
    for d in days:
        v = weights.get(d)
        if v is not None:
            cur = v
        out[d] = cur
    return out


def blend_weights(w1, w2, a=0.5, b=0.5, days=None):
    f1, f2 = fill_hold(w1, days), fill_hold(w2, days)
    out = {}
    for d in days:
        merged = {}
        for c, v in f1[d].items():
            merged[c] = merged.get(c, 0) + v * a
        for c, v in f2[d].items():
            merged[c] = merged.get(c, 0) + v * b
        out[d] = merged
    return out


def main():
    panel = load_panel(CORE_POOL, start=START, end=END)
    panel_str = {c: df.set_axis(df.index.strftime("%Y-%m-%d")) for c, df in panel.items()}
    cal = sorted(set().union(*[set(df.index.astype(str)) for df in panel_str.values()]))
    cost = CostModel()

    w_mom = momentum_rotation(panel_str, window=25, freq="M", topn=1, abs_filter=True)
    w_reb = rebalance_5050(panel_str)
    # 改良：动量月频Top1，无合格动量时切国债ETF（而非空仓）
    w_mom_bond = momentum_rotation(panel_str, window=25, freq="M", topn=1, abs_filter=False)
    # 将动量打分<=0的日期替换为国债ETF
    from strategies import _momentum_score
    pool = [c for c in panel_str if c not in ("511010", "511880", "511220")]
    w_mom_bond2 = {}
    for d in cal:
        scores = {c: _momentum_score(panel_str, c, window=25, asof=d) for c in pool if d in panel_str[c].index}
        ranked = sorted(scores.items(), key=lambda x: -x[1])
        if ranked and ranked[0][1] > 0:
            w_mom_bond2[d] = {ranked[0][0]: 1.0} if d in w_mom and w_mom[d] is not None else None
        else:
            w_mom_bond2[d] = {"511010": 1.0} if (d in w_mom and w_mom[d] is not None) else None
    # 简化：以每月调仓日为准
    rebal_days = {d for i, d in enumerate(cal[:-1]) if d[:7] != cal[i + 1][:7]}
    w_mom_bond3 = {}
    for d in cal:
        if d not in rebal_days:
            w_mom_bond3[d] = None
        else:
            scores = {c: _momentum_score(panel_str, c, window=25, asof=d) for c in pool if d in panel_str[c].index}
            ranked = sorted(scores.items(), key=lambda x: -x[1])
            w_mom_bond3[d] = {ranked[0][0]: 1.0} if (ranked and ranked[0][1] > 0) else {"511010": 1.0}

    candidates = {
        "A_纯动量25日月频Top1": w_mom,
        "B_股债50/50年度再平衡": w_reb,
        "C_50%股债+50%动量卫星": blend_weights(w_reb, w_mom, 0.5, 0.5, cal),
        "D_30%股债+70%动量卫星": blend_weights(w_reb, w_mom, 0.3, 0.7, cal),
        "E_动量25日月频+弱转国债": w_mom_bond3,
    }
    res_all = {}
    for name, w in candidates.items():
        bt = Backtester(panel, capital=100000.0, cost=cost, calendar=cal)
        res = bt.run(w, name=name)
        res_all[name] = {"equity": res["equity"], "trades": res["trades"]}
        print(f"\n=== {name} ===")
        for pname, (ps, pe) in PERIODS.items():
            eq = res["equity"].loc[ps:pe].copy()
            if len(eq) < 10:
                continue
            eq["equity"] = eq["equity"] / eq["equity"].iloc[0] * 100000
            tr = res["trades"]
            tr = tr[(tr["date"] >= ps) & (tr["date"] <= pe)] if not tr.empty else tr
            m = calc_metrics(eq, tr, 100000)
            print(f"  {pname}: 收益{m['total_return']:.2%} 年化{m['annual_return']:.2%} 回撤{m['max_drawdown']:.2%} "
                  f"夏普{m['sharpe']:.2f} 胜率{m['win_rate']} 盈亏比{m['profit_loss_ratio']} 回合{m['round_trips']}")
            res_all[name].setdefault("periods", {})[pname] = m

    # 保存最终资金曲线与指标
    curves = pd.DataFrame({k: v["equity"]["equity"] for k, v in res_all.items()}).sort_index()
    curves.to_csv(OUT / "final_equity_curves.csv", encoding="utf-8-sig")
    metrics = {k: v["periods"] for k, v in res_all.items()}
    with open(OUT / "final_candidates_metrics.json", "w", encoding="utf-8") as f:
        json.dump(metrics, f, ensure_ascii=False, indent=2)
    print("\n最终候选资金曲线已保存")


if __name__ == "__main__":
    main()
