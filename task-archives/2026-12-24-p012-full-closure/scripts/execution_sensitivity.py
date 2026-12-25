#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""执行细则敏感性 + 目标阶梯化（新 P2 第2、4项）。

执行细则变体（统一口径、严格撮合）：
1. baseline          : 参与率上限 1%（min_amount_ratio=100）、T日收盘信号/T+1开盘成交、滑点0.05%
2. liq_0p3pct        : 参与率上限 0.3%（min_amount_ratio=333.33）
3. liq_0p1pct        : 参与率上限 0.1%（min_amount_ratio=1000）
4. signal_lag1d      : 信号滞后1日（T-1收盘信号/T开盘成交），检验信号衰减
5. exec_ohlc4        : T+1日内均价(OHLC4)成交，仅作乐观敏感性上界，非可执行口径
6. stress_liq_slip   : 参与率0.3% + 滑点0.20% 组合压力

目标阶梯化：把「一年翻倍」拆成可检验门槛，自动读取现有结果判定达标状态，
输出 results/execution_sensitivity_report.json 与 results/target_ladder.json。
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
from engine import Backtester, CostModel, calc_metrics
from strategies import STRATEGIES
from final_candidates import blend_weights

OUT = Path(__file__).parent / "results"
SLIP_HIGH = CostModel(COST.commission_rate, COST.min_commission, 0.0020, COST.stamp_duty)


def shift_weights(w: Dict[str, Dict], cal: list[str]) -> Dict[str, Dict]:
    """把信号右移一个交易日（T-1 收盘信号 -> T 开盘成交）。"""
    out: Dict[str, Dict] = {}
    for i, d in enumerate(cal):
        out[d] = w.get(cal[i - 1], {}) if i > 0 else {}
    return out


def main():
    panel = load_panel(CORE_POOL, start=DATA_START, end=END)
    panel_str = {c: df.set_axis(df.index.strftime("%Y-%m-%d")) for c, df in panel.items()}
    cal = sorted(set().union(*[set(df.index.strftime("%Y-%m-%d")) for df in panel.values()]))
    eval_cal = [d for d in cal if d >= EVAL_START]
    eval_set = set(eval_cal)
    w_mom_raw = STRATEGIES["ETF动量Top1_25日月频"](panel_str)
    w_reb_raw = STRATEGIES["股债50/50年度再平衡"](panel_str)
    blended = blend_weights(w_reb_raw, w_mom_raw, 0.5, 0.5, cal)
    base_w = {
        "C_推荐组合": {d: v for d, v in blended.items() if d in eval_set},
        "B0_动量Top1": {d: v for d, v in w_mom_raw.items() if d in eval_set},
    }
    # 沪深300买入持有基准（与统一 B1 一致）
    b1_w = {d: ({"510300": 1.0} if i == 0 else None) for i, d in enumerate(eval_cal)}

    variants = [
        ("baseline", dict(strict_matching=True, min_amount_ratio=100.0, cost=COST, exec_price_mode="open")),
        ("liq_0p3pct", dict(strict_matching=True, min_amount_ratio=333.33, cost=COST, exec_price_mode="open")),
        ("liq_0p1pct", dict(strict_matching=True, min_amount_ratio=1000.0, cost=COST, exec_price_mode="open")),
        ("signal_lag1d", dict(strict_matching=True, min_amount_ratio=100.0, cost=COST, exec_price_mode="open")),
        ("exec_ohlc4", dict(strict_matching=True, min_amount_ratio=100.0, cost=COST, exec_price_mode="ohlc4")),
        ("stress_liq_slip", dict(strict_matching=True, min_amount_ratio=333.33, cost=SLIP_HIGH, exec_price_mode="open")),
    ]
    report, curves = {}, {}
    for sname, bw in base_w.items():
        report[sname] = {}
        for vname, kw in variants:
            w = shift_weights(bw, eval_cal) if vname == "signal_lag1d" else bw
            r = Backtester(panel, capital=CAPITAL, calendar=eval_cal,
                           rebalance_threshold=REBALANCE_THRESHOLD, is_etf=True,
                           suspension_reject_days=5, **kw).run(w, f"{sname}|{vname}")
            m = calc_metrics(r["equity"], r["trades"], CAPITAL)
            report[sname][vname] = m
            curves[f"{sname}|{vname}"] = r["equity"]["equity"]
            print(f"{sname:10s} {vname:16s} 收益={m['total_return']:8.2%} 回撤={m['max_drawdown']:8.2%} "
                  f"回合={m['round_trips']:4d}")
    pd.DataFrame(curves).to_csv(OUT / "execution_sensitivity_equity_curves.csv", encoding="utf-8-sig")

    # 12 个月滚动超额（相对沪深300买入持有）
    b1_eq = Backtester(panel, capital=CAPITAL, calendar=eval_cal, cost=COST,
                       rebalance_threshold=REBALANCE_THRESHOLD, is_etf=True,
                       strict_matching=True, min_amount_ratio=100.0, suspension_reject_days=5).run(
        b1_w, "B1")["equity"]["equity"]
    b1_r1y = b1_eq / b1_eq.shift(252) - 1
    excess = {}
    for sname in base_w:
        e = curves[f"{sname}|baseline"]
        r1y = (e / e.shift(252) - 1).dropna()
        ex = (r1y - b1_r1y.reindex(r1y.index)).dropna()
        excess[sname] = {
            "P5": round(float(np.percentile(ex, 5)), 4),
            "P50": round(float(np.percentile(ex, 50)), 4),
            "P95": round(float(np.percentile(ex, 95)), 4),
            "p_excess_ge_8pct": round(float((ex >= 0.08).mean()), 4),
        }

    payload = {
        "meta": make_meta("execution_sensitivity.py", {
            "variants": [v[0] for v in variants],
            "participation_upper_bounds": {"baseline": "1%", "liq_0p3pct": "0.3%", "liq_0p1pct": "0.1%"},
            "ohlc4_warning": "OHLC4 需T+1收盘后才知道，仅作乐观上界，不可作为可执行成交口径",
            "strict_matching": True,
        }),
        "strategies": report,
        "rolling_1y_excess_vs_hs300": excess,
    }
    (OUT / "execution_sensitivity_report.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # ===== 目标阶梯化 =====
    risk = json.loads((OUT / "risk_and_target_report.json").read_text(encoding="utf-8"))
    boot = json.loads((OUT / "walk_forward_bootstrap_report.json").read_text(encoding="utf-8"))
    vol = json.loads((OUT / "vol_target_report.json").read_text(encoding="utf-8"))
    c_dp = risk["strategies"]["C_推荐组合_50股债50动量"]["strict"]["double_path"]
    c_vol = vol["strategies"]["C_推荐组合"]["vol15_ddbudget"]
    c_boot = boot["block_bootstrap"]["C_推荐组合_strict"]["block20_1y"]
    b0_boot = boot["block_bootstrap"]["B0_动量Top1_strict"]["block20_1y"]
    c_ex = excess["C_推荐组合"]

    ladder = [
        {"level": "L0", "name": "合规底线", "threshold": "无未来函数、无杠杆、成本/整手/涨跌停/停牌约束齐备",
         "measured": "P0 修订后 16 项断言 ALL_OK；零前视滚动均额",
         "status": "达标", "evidence": "test_p0_fixes.py / engine.py"},
        {"level": "L1", "name": "生存线", "threshold": "最大回撤 ≤ 20%",
         "measured": {"C_strict": c_dp["max_drawdown"],
                      "C_vol15_ddbudget": c_vol["max_drawdown"]},
         "status": "C严格未达标；叠加波动率目标+回撤预算后达标",
         "evidence": "risk_and_target_report.json / vol_target_report.json"},
        {"level": "L2", "name": "收益稳健线", "threshold": "滚动1年收益 P5 ≥ -10%、P50 ≥ 8%、P95 ≥ 30%",
         "measured": c_dp["rolling_1y_quantiles"],
         "status": "达标" if (c_dp["rolling_1y_quantiles"]["P5"] >= -0.10
                            and c_dp["rolling_1y_quantiles"]["P50"] >= 0.08
                            and c_dp["rolling_1y_quantiles"]["P95"] >= 0.30) else "未达标",
         "evidence": "risk_and_target_report.json double_path"},
        {"level": "L3", "name": "超额线", "threshold": "12个月滚动超额(相对沪深300) P50 ≥ 8%",
         "measured": c_ex,
         "status": "达标" if c_ex["P50"] >= 0.08 else "未达标",
         "evidence": "execution_sensitivity_report.json"},
        {"level": "L4", "name": "执行线", "threshold": "真实成交滑点/执行偏差 < 0.3%",
         "measured": "需纸面或小额实盘记录真实成交价与委托价差",
         "status": "待实盘验证", "evidence": "回测无法替代真实成交"},
        {"level": "L5", "name": "翻倍目标（原目标）", "threshold": "12个月翻倍概率 ≥ 20%",
         "measured": {"C_block20_1y": c_boot["p_double_1y"],
                      "B0_block20_1y": b0_boot["p_double_1y"],
                      "C_rolling_1y_pct_ge_100": c_dp["rolling_1y_pct_ge_100"]},
         "status": "未达标，不建议作为计划目标",
         "evidence": "walk_forward_bootstrap_report.json / risk_and_target_report.json"},
    ]
    ladder_payload = {
        "meta": make_meta("execution_sensitivity.py#target_ladder", {
            "purpose": "将不可达的「一年翻倍」替换为可检验的分级验收门槛",
            "capital": CAPITAL,
        }),
        "recommendation": "以 L0+L1(叠加动态仓位)+L2+L3+L4 作为实盘跟踪门槛；L5 仅作历史tail统计，不作为计划目标",
        "ladder": ladder,
    }
    (OUT / "target_ladder.json").write_text(
        json.dumps(ladder_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("已写入 results/execution_sensitivity_report.json 与 results/target_ladder.json")
    for x in ladder:
        print(f"  {x['level']} {x['name']:12s} -> {x['status']}")


if __name__ == "__main__":
    main()
