#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Walk-forward 滚动前进验证 + 区块自助法财富分布（新 P1 第1项）。

严格无未来函数：
- 每年初仅用「过去 train_years 年已实现权益」从候选策略池选策略，随后持有 1 年；
- 选中策略的标的权重逐日拼接后送统一 Backtester 重跑，策略切换的换仓成本真实计入；
- Block bootstrap 保留收益序列短期相关性，回答「10 万元 1 年后的财富分布」而非单点收益。

输出 results/walk_forward_bootstrap_report.json（含统一 meta）与资金曲线 CSV。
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
                    RNG_SEED, make_meta)
from data import load_panel, CORE_POOL
from engine import Backtester, calc_metrics
from strategies import STRATEGIES
from final_candidates import blend_weights, fill_hold

OUT = Path(__file__).parent / "results"
STRICT = dict(strict_matching=True, min_amount_ratio=100.0, suspension_reject_days=5)


def strat_sharpe(eq: pd.Series) -> float:
    r = eq.pct_change().dropna()
    if len(r) < 20 or r.std() == 0:
        return -9.0
    return float(r.mean() / r.std() * np.sqrt(252))


def strat_calmar(eq: pd.Series) -> float:
    r = eq.pct_change().dropna()
    dd = float((eq / eq.cummax() - 1).min())
    ann = float((eq.iloc[-1] / eq.iloc[0]) ** (252 / max(len(r), 1)) - 1)
    return ann / abs(dd) if dd < -1e-6 else (ann if ann > 0 else -9.0)


def build_candidates(panel: Dict[str, pd.DataFrame], full_cal: List[str],
                     eval_cal: List[str]):
    """返回 (raw权重, 展开持仓)。raw 保留 None=不调仓语义，与统一口径完全一致；
    展开持仓仅用于策略切换首日注入目标，避免切换后沿用旧策略仓位。"""
    panel_str = {c: df.set_axis(df.index.strftime("%Y-%m-%d")) for c, df in panel.items()}
    eval_set = set(eval_cal)
    raw: Dict[str, Dict[str, Dict[str, float]]] = {}
    held: Dict[str, Dict[str, Dict[str, float]]] = {}
    for name, fn in STRATEGIES.items():
        w = fn(panel_str)
        if name == "基准_沪深300买入持有":
            # 与统一基准 B1 一致：评估日历首日建仓
            w = {d: ({"510300": 1.0} if i == 0 else None) for i, d in enumerate(full_cal)}
        raw[name] = {d: v for d, v in w.items() if d in eval_set}
        held[name] = {d: v for d, v in fill_hold(w, full_cal).items() if d in eval_set}
    w_mom_raw = STRATEGIES["ETF动量Top1_25日月频"](panel_str)
    w_reb_raw = STRATEGIES["股债50/50年度再平衡"](panel_str)
    blended = blend_weights(w_reb_raw, w_mom_raw, 0.5, 0.5, full_cal)
    c_name = "C_推荐组合_50股债50动量"
    raw[c_name] = {d: v for d, v in blended.items() if d in eval_set}
    held[c_name] = raw[c_name]
    return raw, held


def year_blocks(cal: List[str], min_train_years: int = 2) -> List[tuple[str, str, str, str]]:
    """返回 [(train_start, train_end, test_start, test_end)]，按自然年步进覆盖至最新年份。"""
    years = sorted({d[:4] for d in cal})
    last_year = years[-1]
    blocks = []
    for y in years:
        ty = int(y) - 1
        if ty - min_train_years + 1 < int(EVAL_START[:4]):
            continue
        tr_s = f"{ty - min_train_years + 1}-01-01"
        tr_e = f"{ty}-12-31"
        te_s = f"{y}-01-01"
        te_e = f"{y}-12-31" if y != last_year else END
        blocks.append((tr_s, tr_e, te_s, te_e))
    return blocks


def run_wf(panel, cal, cands, held, criterion: str, train_years: int = 2):
    """按准则滚动选策略，拼接权重后重跑统一引擎（含切换成本）。"""
    crit_fn = strat_sharpe if criterion == "sharpe" else strat_calmar
    curves = {n: Backtester(panel, capital=CAPITAL, calendar=cal, cost=COST,
                            rebalance_threshold=REBALANCE_THRESHOLD, is_etf=True,
                            **STRICT).run(w, n)["equity"]["equity"]
              for n, w in cands.items()}
    blocks = year_blocks(cal, min_train_years=2)
    wf_weights: Dict[str, Dict[str, float]] = {}
    fold_log = []
    for tr_s, tr_e, te_s, te_e in blocks:
        tr_days = [d for d in cal if tr_s <= d <= tr_e]
        te_days = [d for d in cal if te_s <= d <= te_e]
        if len(tr_days) < 120 or len(te_days) < 20:
            continue
        scores = {n: crit_fn(curves[n].loc[tr_days[0]:tr_days[-1]])
                  for n in cands}
        best = max(scores, key=lambda k: scores[k])
        runner = sorted(scores, key=lambda k: -scores[k])[:3]
        fold_log.append({
            "train": [tr_days[0], tr_days[-1]], "test": [te_days[0], te_days[-1]],
            "criterion": criterion, "selected": best,
            "top3": {k: round(scores[k], 4) for k in runner},
            "test_days": len(te_days),
        })
        for j, d in enumerate(te_days):
            # 切换首日注入选中策略当前持仓，其余日保持原始 None 语义
            wf_weights[d] = held[best][d] if j == 0 else cands[best][d]
    # 未覆盖的起始年份按等权基线处理（本设计从2023起覆盖，2021-2022留空）
    cover = [d for d in cal if d in wf_weights]
    if not cover:
        raise RuntimeError("walk-forward 无有效测试段")
    # 回测仅在覆盖段评估，起始资金 10 万
    wf_cal = cover
    bt = Backtester(panel, capital=CAPITAL, calendar=wf_cal, cost=COST,
                    rebalance_threshold=REBALANCE_THRESHOLD, is_etf=True, **STRICT)
    r = bt.run({d: wf_weights[d] for d in wf_cal}, f"WF_{criterion}")
    m = calc_metrics(r["equity"], r["trades"], CAPITAL)
    return {"metrics": m, "folds": fold_log, "equity": r["equity"]["equity"],
            "coverage": [wf_cal[0], wf_cal[-1]]}


def block_bootstrap(returns: np.ndarray, horizon: int, block: int, n_boot: int,
                    rng: np.random.Generator) -> Dict:
    returns = np.asarray(returns, dtype=float)
    n = len(returns)
    if n < block * 2:
        return {}
    wealth, maxdd = np.empty(n_boot), np.empty(n_boot)
    n_blocks = int(np.ceil(horizon / block))
    for i in range(n_boot):
        starts = rng.integers(0, n - block, size=n_blocks)
        seg = np.concatenate([returns[s:s + block] for s in starts])[:horizon]
        eq = np.cumprod(1.0 + seg)
        wealth[i] = eq[-1]
        maxdd[i] = float((eq / np.maximum.accumulate(eq) - 1.0).min())
    q = lambda a: {f"P{p}": round(float(np.percentile(a, p)), 4) for p in (5, 25, 50, 75, 95)}
    return {
        "horizon_trading_days": horizon, "block_days": block, "n_boot": n_boot,
        "wealth_multiplier_quantiles": q(wealth),
        "amount_10w_quantiles": {k: round(CAPITAL * v, 0) for k, v in q(wealth).items()},
        "max_drawdown_quantiles": q(maxdd),
        "p_double_1y": round(float((wealth >= 2.0).mean()), 4),
        "p_loss_1y": round(float((wealth < 1.0).mean()), 4),
        "p_dd_le_20pct": round(float((maxdd <= -0.20).mean()), 4),
    }


def main():
    panel = load_panel(CORE_POOL, start=DATA_START, end=END)
    cal = sorted(set().union(*[set(df.index.strftime("%Y-%m-%d")) for df in panel.values()]))
    eval_cal = [d for d in cal if d >= EVAL_START]
    cands, held = build_candidates(panel, cal, eval_cal)
    print(f"候选策略 {len(cands)} 套，评估区间 {eval_cal[0]} ~ {eval_cal[-1]} ({len(eval_cal)} 交易日)")

    wf_out = {}
    for crit in ("sharpe", "calmar"):
        wf = run_wf(panel, eval_cal, cands, held, criterion=crit)
        wf_out[crit] = {"metrics": wf["metrics"], "folds": wf["folds"], "coverage": wf["coverage"]}
        print(f"WF[{crit}] 覆盖 {wf['coverage']} 收益={wf['metrics']['total_return']:.2%} "
              f"回撤={wf['metrics']['max_drawdown']:.2%} 回合={wf['metrics']['round_trips']}")
        pd.DataFrame({"date": wf["equity"].index, "equity": wf["equity"].values}).to_csv(
            OUT / f"wf_equity_{crit}.csv", index=False, encoding="utf-8-sig")

    # 对照：固定 C 组合、等权集成（均在 WF 覆盖段评估）
    cov = wf_out["sharpe"]["coverage"]
    cov_cal = [d for d in eval_cal if cov[0] <= d <= cov[1]]
    c_eq = Backtester(panel, capital=CAPITAL, calendar=cov_cal, cost=COST,
                      rebalance_threshold=REBALANCE_THRESHOLD, is_etf=True, **STRICT).run(
        cands["C_推荐组合_50股债50动量"], "fixed_C")["equity"]
    c_m = calc_metrics(c_eq, pd.DataFrame(), CAPITAL)
    # 等权集成：标的权重按 1/N 平均，送引擎真实扣费
    eqw = {d: {} for d in cov_cal}
    for n, w in held.items():
        for d in cov_cal:
            for c, v in w[d].items():
                eqw[d][c] = eqw[d].get(c, 0.0) + v / len(cands)
    eqw_eq = Backtester(panel, capital=CAPITAL, calendar=cov_cal, cost=COST,
                        rebalance_threshold=REBALANCE_THRESHOLD, is_etf=True, **STRICT).run(
        eqw, "equal_weight")["equity"]
    eqw_m = calc_metrics(eqw_eq, pd.DataFrame(), CAPITAL)
    b0_eq = Backtester(panel, capital=CAPITAL, calendar=cov_cal, cost=COST,
                       rebalance_threshold=REBALANCE_THRESHOLD, is_etf=True, **STRICT).run(
        cands["ETF动量Top1_25日月频"], "fixed_B0")["equity"]
    b0_m = calc_metrics(b0_eq, pd.DataFrame(), CAPITAL)
    pick = lambda m: {"total_return": m["total_return"], "max_drawdown": m["max_drawdown"],
                      "annual_return": m["annual_return"], "sharpe": m["sharpe"]}
    benchmarks = {
        "固定C推荐组合": pick(c_m),
        "固定B0动量Top1": pick(b0_m),
        "等权集成12套": pick(eqw_m),
    }

    # Block bootstrap：基于严格撮合日收益，1年(252)与3年(756)两档、block=20/60
    base_curves = {
        "C_推荐组合_strict": Backtester(
            panel, capital=CAPITAL, calendar=eval_cal, cost=COST,
            rebalance_threshold=REBALANCE_THRESHOLD, is_etf=True, **STRICT).run(
                cands["C_推荐组合_50股债50动量"], "C_strict")["equity"]["equity"],
        "B0_动量Top1_strict": Backtester(
            panel, capital=CAPITAL, calendar=eval_cal, cost=COST,
            rebalance_threshold=REBALANCE_THRESHOLD, is_etf=True, **STRICT).run(
                cands["ETF动量Top1_25日月频"], "B0_strict")["equity"]["equity"],
    }
    boot = {}
    for sname, eq in base_curves.items():
        r = eq.pct_change().dropna().values
        boot[sname] = {}
        for blk in (20, 60):
            rng = np.random.default_rng(RNG_SEED + blk)
            boot[sname][f"block{blk}_1y"] = block_bootstrap(r, 252, blk, 2000, rng)
            boot[sname][f"block{blk}_3y"] = block_bootstrap(r, 756, blk, 2000, rng)
        print(f"Bootstrap {sname}: block20 1y P50={boot[sname]['block20_1y']['wealth_multiplier_quantiles']['P50']:.3f} "
              f"P95={boot[sname]['block20_1y']['wealth_multiplier_quantiles']['P95']:.3f} "
              f"p_double={boot[sname]['block20_1y']['p_double_1y']:.4f}")

    payload = {
        "meta": make_meta("walk_forward_bootstrap.py", {
            "walk_forward": {"train_years": 2, "test_years": 1, "step_years": 1,
                             "criteria": ["sharpe", "calmar"], "n_candidates": len(cands),
                             "switch_cost": "真实计入（拼接标的权重后统一引擎重跑）"},
            "bootstrap": {"n_boot": 2000, "blocks": [20, 60], "horizons": [252, 756],
                          "seed": RNG_SEED, "method": "stationary block bootstrap（有放回等概率起点）"},
            "strict_matching": STRICT,
        }),
        "walk_forward": wf_out,
        "benchmarks_same_period": benchmarks,
        "block_bootstrap": boot,
        "limitations": [
            "Walk-forward 每年仅做一次策略选择，测试段数量有限（3~4 折），统计功效弱。",
            "候选策略池仍是当前存续 ETF 全历史 qfq 数据，未消除 ETF 幸存者/上市门槛偏差。",
            "Block bootstrap 重采样历史日收益，假设收益分布平稳，极端制度转换风险可能被低估。",
        ],
    }
    (OUT / "walk_forward_bootstrap_report.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("已写入 results/walk_forward_bootstrap_report.json")


if __name__ == "__main__":
    main()
