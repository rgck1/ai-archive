#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""严格撮合、账户级停机线与「一年翻倍」路径分布评估（改进4/5/6）。

输出 results/risk_and_target_report.json（含统一 meta），包含：
1. 推荐组合 C 与基准 B0 在「原撮合 / 严格撮合 / 严格撮合+停机线 / 滑点0.10% / 0.20%」
   五组口径下的收益、回撤、胜率、回合、风险事件。
2. 翻倍路径分布：首年翻倍概率、3年内任一年翻倍概率、滚动1年≥100%频率、
   达到+100%前经历的最大回撤中位数与最差值、最长连续亏损月数、收益分位数与10万元金额折算。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from config import (CAPITAL, COST, DATA_START, EVAL_START, END, make_meta,
                    REBALANCE_THRESHOLD, DATA_ROOT)
from data import load_panel, CORE_POOL
from engine import Backtester, CostModel, RiskGuard, calc_metrics
from strategies import momentum_rotation, rebalance_5050
from final_candidates import blend_weights

OUT = Path(__file__).parent / "results"


def double_path_stats(eq: pd.DataFrame, capital: float = CAPITAL) -> Dict:
    e = eq["equity"].astype(float)
    e.index = pd.to_datetime(e.index)
    ret_1y = e / e.shift(252) - 1
    ret_1y = ret_1y.dropna()
    dd = e / e.cummax() - 1
    hit = e[e >= capital * 2]
    first_hit = hit.index[0] if len(hit) else None
    pre = dd.loc[:first_hit] if first_hit is not None else dd

    # 月末权益计算最长连续亏损月数
    me = e.resample("ME").last()
    mret = me.pct_change().dropna()
    streak = best = 0
    for v in mret:
        streak = streak + 1 if v < 0 else 0
        best = max(best, streak)

    q = lambda s: {k: round(float(np.percentile(s, p)), 4)
                   for k, p in (("P5", 5), ("P25", 25), ("P50", 50), ("P75", 75), ("P95", 95))}
    r1q = q(ret_1y) if len(ret_1y) else {}
    return {
        "total_return": round(float(e.iloc[-1] / capital - 1), 4),
        "max_drawdown": round(float(dd.min()), 4),
        "first_year_double": bool(len(e) > 252 and e.iloc[:253].max() >= capital * 2),
        "any_3y_double": bool(len(e) > 1 and e.iloc[:759].max() >= capital * 2),
        "ever_double": bool(first_hit is not None),
        "first_double_date": str(first_hit)[:10] if first_hit is not None else None,
        "days_to_double": int(e.index.get_loc(first_hit)) if first_hit is not None else None,
        "pre_double_max_dd": round(float(pre.min()), 4) if first_hit is not None else None,
        "pre_double_dd_median_to_hit": round(float(dd.loc[:first_hit].iloc[-1]), 4) if first_hit is not None else None,
        "rolling_1y_pct_ge_100": round(float((ret_1y >= 1.0).mean()), 4) if len(ret_1y) else None,
        "rolling_1y_quantiles": r1q,
        "rolling_1y_amount_10w": {k: round(capital * (1 + v), 0)
                                  for k, v in r1q.items()} if r1q else {},
        "max_consecutive_loss_months": best,
        "worst_rolling_1y": round(float(ret_1y.min()), 4) if len(ret_1y) else None,
        "best_rolling_1y": round(float(ret_1y.max()), 4) if len(ret_1y) else None,
    }


def main():
    panel = load_panel(CORE_POOL, start=DATA_START, end=END)
    panel_str = {c: df.set_axis(df.index.strftime("%Y-%m-%d")) for c, df in panel.items()}
    cal = sorted(set().union(*[set(df.index.astype(str)) for df in panel_str.values()]))
    eval_cal = [d for d in cal if d >= EVAL_START]
    w_mom = momentum_rotation(panel_str, window=25, freq="M", topn=1, abs_filter=True)
    w_reb = rebalance_5050(panel_str)
    strategies = {
        "C_推荐组合_50股债50动量": blend_weights(w_reb, w_mom, 0.5, 0.5, cal),
        "B0_ETF动量25日月频Top1": w_mom,
    }
    # P0-2：当前 ST 名称清单（仅作保守近似，不可倒推历史 ST 状态；
    # 当前个股池已由 config.stock_is_clean 剔除当前 ST/退市，故对 ETF 策略 B0/C 无影响）
    st_codes = set()
    uni_path = DATA_ROOT / "universe" / "universe_mainboard.json"
    if uni_path.exists():
        uni = json.loads(uni_path.read_text(encoding="utf-8"))
        st_codes = {str(x["code"]).zfill(6) for x in uni.get("stocks", [])
                    if "ST" in str(x.get("name", "")).upper() or "退" in str(x.get("name", ""))}
    guard = RiskGuard(warn_dd=-0.30, stop_dd=-0.40, cooldown_days=60)
    variants = [
        ("base", dict(strict_matching=False, risk_guard=None, cost=COST)),
        ("strict", dict(strict_matching=True, risk_guard=None, cost=COST)),
        ("strict_guard", dict(strict_matching=True, risk_guard=guard, cost=COST)),
        ("strict_slip010", dict(strict_matching=True, risk_guard=guard,
                                cost=CostModel(COST.commission_rate, COST.min_commission, 0.0010, COST.stamp_duty))),
        ("strict_slip020", dict(strict_matching=True, risk_guard=guard,
                                cost=CostModel(COST.commission_rate, COST.min_commission, 0.0020, COST.stamp_duty))),
    ]

    report = {"strategies": {}, "comparison": {}}
    equity_out = {}
    for sname, weights in strategies.items():
        report["strategies"][sname] = {}
        for vname, kw in variants:
            bt = Backtester(panel, capital=CAPITAL, calendar=eval_cal,
                            rebalance_threshold=REBALANCE_THRESHOLD, is_etf=True,
                            current_st_codes=st_codes, **kw)
            r = bt.run(weights, f"{sname}|{vname}")
            m = calc_metrics(r["equity"], r["trades"], CAPITAL)
            m["double_path"] = double_path_stats(r["equity"], CAPITAL)
            m["risk_events"] = r["risk_events"]
            report["strategies"][sname][vname] = m
            equity_out[f"{sname}|{vname}"] = r["equity"]["equity"]
            print(f"{sname:26s} {vname:16s} 收益={m['total_return']:8.2%} "
                  f"回撤={m['max_drawdown']:8.2%} 翻倍前回撤={m['double_path']['pre_double_max_dd']} "
                  f"风险事件={len(r['risk_events'])}")

    # 停机线效果对比
    for sname in strategies:
        a = report["strategies"][sname]["strict"]
        b = report["strategies"][sname]["strict_guard"]
        report["comparison"][sname] = {
            "max_dd_improvement": round(a["max_drawdown"] - b["max_drawdown"], 4),
            "return_delta": round(b["total_return"] - a["total_return"], 4),
            "tail_worst_1y_delta": round((b["double_path"]["worst_rolling_1y"] or 0)
                                         - (a["double_path"]["worst_rolling_1y"] or 0), 4),
        }

    payload = {"meta": make_meta("risk_and_target_analysis.py", {
        "pool_size": len(panel), "variants": [v[0] for v in variants],
        "risk_guard": {"warn_dd": guard.warn_dd, "stop_dd": guard.stop_dd,
                       "cooldown_days": guard.cooldown_days},
        "min_amount_ratio": 100.0, "suspension_reject_days": 5,
        "p0_engine_fixes": {
            "participation_basis": "T日及前19日滚动均额（不再引用T+1全天成交额/成交量）",
            "limit_rules": "主板10%/创业板科创板20%/北交所30%/ST主板5%/上市前5日无涨跌幅/ETF统一10%",
            "st_basis": "当前名称ST清单保守近似，本地无历史ST/上市日期PIT面板",
            "current_st_count_in_universe": len(st_codes),
        },
    }), **report}
    (OUT / "risk_and_target_report.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    pd.DataFrame(equity_out).to_csv(OUT / "risk_and_target_equity_curves.csv", encoding="utf-8-sig")
    print("已写入 results/risk_and_target_report.json")


if __name__ == "__main__":
    main()
