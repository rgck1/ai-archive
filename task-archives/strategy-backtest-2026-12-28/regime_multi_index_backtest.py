# -*- coding: utf-8 -*-
"""
多指数市场阶段分类 × 多策略统一回测（主口径扩展版）

复用 regime_backtest.py 的全部指标、阶段分类、目标仓位与撮合成本口径，
将主口径从单一上证指数扩展到本地 8 个宽基/规模/成长指数，
并逐指数、逐策略、逐阶段统计成交笔数与回合数。

口径：
  - T日收盘确认信号与阶段 -> T+1开盘成交（无未来函数）
  - 100万初始资金、单资产多头、目标仓位0~100%、5%再平衡阈值
  - 佣金0.025%(最低5元) + 单边滑点0.05%、ETF免印花税
  - trades = 成交次数（每次调仓的买或卖各计1笔）
  - roundtrips = 完整买卖回合数（空仓->持仓->空仓，期末未平仓按末日收盘入账）
  - 阶段成交笔数 = 执行日处于该阶段的成交次数；阶段回合数 = 建仓日处于该阶段的回合数
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

import regime_backtest as rb

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "regime_multi_index_results"
OUT.mkdir(exist_ok=True)

# 指数池：覆盖综合/大盘/中小盘/成长/科创；排除 B股(流动性结构异)、A股指数(与上证高度重合)、
# 深证100(2019年即断更)。
INDEXES = [
    ("000001", "上证指数"),
    ("399001", "深证成指"),
    ("000300", "沪深300"),
    ("000016", "上证50"),
    ("000905", "中证500"),
    ("000852", "中证1000"),
    ("399006", "创业板指"),
    ("000688", "科创50"),
]
COMMON_START = "2020-01-02"   # 8个指数共同可用窗口起点（科创50上市日）
COMMON_END = "2026-12-21"
BASE_START = "2010-01-04"
COMMON_FULL5 = ["000001", "399001", "000300", "000016", "000905"]  # 2010年起全区间5指数

SCHEME = rb.CFG["regime"]["primary_scheme"]
STAGES = ("上升", "下行", "震荡")


def _stage_trade_stats(tr: pd.DataFrame, rt: pd.DataFrame, eq: pd.DataFrame) -> dict:
    """按阶段统计成交笔数、买卖笔数与回合数。"""
    years = max(len(eq) / 252.0, 1e-9)
    out = {}
    for g in STAGES:
        t = tr.loc[tr["reg"] == g] if len(tr) else tr
        r = rt.loc[rt["entry_reg"] == g] if len(rt) else rt
        out[g] = dict(
            stage_trades=int(len(t)),
            stage_buy=int((t["side"] == "买").sum()) if len(t) else 0,
            stage_sell=int((t["side"] == "卖").sum()) if len(t) else 0,
            stage_trades_per_year=round(len(t) / years, 1),
            stage_rt=int(len(r)),
            stage_rt_win=float((r["ret"] > 0).mean()) if len(r) else np.nan,
            stage_rt_avg=float(r["ret"].mean()) if len(r) else np.nan,
        )
    return out


def run_one(code: str, label: str, eval_start: str, eval_end: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """对单个指数跑全策略，返回总体、分阶段、阶段分布三张表。"""
    p = rb.compute_indicators(rb.load_index(code))
    p["regime"] = rb.classify_regime(p, SCHEME)
    p["reg_exec"] = p["regime"].shift(1).fillna(p["regime"])
    p["ret1"] = p["close"].pct_change()

    # 临时切换全局评估窗口（run_backtest/summarize_strategy 读取 CFG）
    old_s, old_e = rb.CFG["data"]["eval_start"], rb.CFG["data"]["eval_end"]
    rb.CFG["data"]["eval_start"], rb.CFG["data"]["eval_end"] = eval_start, eval_end
    try:
        ev = p.loc[(p.index >= eval_start) & (p.index <= eval_end)]
        periods = rb.regime_periods(p["regime"], eval_start, eval_end)
        reg_rows = []
        for g in STAGES:
            s = ev.loc[ev["regime"] == g, "ret1"].fillna(0.0)
            st = rb.stats_from_returns(s)
            reg_rows.append(dict(
                code=code, index=label, regime=g,
                days=int((ev["regime"] == g).sum()),
                day_share=round((ev["regime"] == g).mean(), 4),
                periods=int((periods["regime"] == g).sum()),
                avg_period_days=round(periods.loc[periods["regime"] == g, "days"].mean(), 1)
                if (periods["regime"] == g).any() else np.nan,
                idx_total_ret=st["total_return"], idx_max_dd=st["max_drawdown"],
                idx_avg_daily=float(s.mean()) if len(s) else np.nan))
        reg_df = pd.DataFrame(reg_rows)

        targets = rb.build_targets(p, p["regime"])
        overall, by_reg = [], []
        for nm in targets.columns:
            res = rb.run_backtest(p, targets[nm], p["reg_exec"])
            m = rb.summarize_strategy(res, nm, eval_start, eval_end)
            m.update(code=code, index=label, eval_start=eval_start, eval_end=eval_end)
            tr, rt, eq = res["trades"], res["roundtrips"], res["equity"]
            m["buy_trades"] = int((tr["side"] == "买").sum()) if len(tr) else 0
            m["sell_trades"] = int((tr["side"] == "卖").sum()) if len(tr) else 0
            overall.append(m)
            for g in STAGES:
                sub = eq.loc[eq["reg_exec"] == g, "daily_ret"]
                st = rb.stats_from_returns(sub)
                mo = (1 + sub).groupby(sub.index.to_period("M")).prod() - 1
                cnt = sub.groupby(sub.index.to_period("M")).size()
                mo = mo[cnt >= 5]
                stg = _stage_trade_stats(tr, rt, eq)[g]
                by_reg.append(dict(
                    code=code, index=label, name=nm, regime=g,
                    n_days=st["n"], day_share=round(st["n"] / len(eq), 4),
                    total_return=st["total_return"], ann_return=st["ann_return"],
                    max_drawdown=st["max_drawdown"], sharpe=st["sharpe"],
                    daily_win=st["daily_win"],
                    monthly_win=float((mo > 0).mean()) if len(mo) else np.nan,
                    **stg))
        # 无未来函数校验（每个指数取窗口中点附近 + 2024-09-30）
        mid = ev.index[len(ev) // 2]
        cds = sorted({str(mid.date()), "2024-09-30"})
        cds = [d for d in cds if eval_start <= d <= eval_end]
        guard = rb.lookahead_guard(p, SCHEME, cds)
        if not guard["all_pass"]:
            raise AssertionError(f"未来函数校验失败: {code} {cds}")
        return pd.DataFrame(overall), pd.DataFrame(by_reg), reg_df
    finally:
        rb.CFG["data"]["eval_start"], rb.CFG["data"]["eval_end"] = old_s, old_e


def cross_section(ov: pd.DataFrame, br: pd.DataFrame, tag: str, codes: list[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """跨指数汇总：同口径下各策略/各阶段的稳健性与笔数分布。"""
    o = ov.loc[ov["code"].isin(codes)]
    b = br.loc[br["code"].isin(codes)]
    rows = []
    for nm, g in o.groupby("name", sort=False):
        rows.append(dict(
            scope=tag, name=nm, n_index=len(g),
            pos_index=int((g["total_return"] > 0).sum()),
            avg_total=float(g["total_return"].mean()),
            med_total=float(g["total_return"].median()),
            min_total=float(g["total_return"].min()),
            max_total=float(g["total_return"].max()),
            avg_mdd=float(g["max_drawdown"].mean()),
            avg_sharpe=float(g["sharpe"].mean()),
            med_sharpe=float(g["sharpe"].median()),
            avg_trades=float(g["trades"].mean()),
            med_trades=float(g["trades"].median()),
            min_trades=int(g["trades"].min()),
            max_trades=int(g["trades"].max()),
            avg_roundtrips=float(g["roundtrips"].mean()),
            avg_rt_win=float(g["rt_win_rate"].mean()),
            avg_turnover=float(g["turnover_per_year"].mean())))
    s_rows = []
    for (nm, rg), g in b.groupby(["name", "regime"], sort=False):
        s_rows.append(dict(
            scope=tag, name=nm, regime=rg, n_index=len(g),
            pos_index=int((g["total_return"] > 0).sum()),
            avg_total=float(g["total_return"].mean()),
            med_total=float(g["total_return"].median()),
            avg_mdd=float(g["max_drawdown"].mean()),
            avg_stage_trades=float(g["stage_trades"].mean()),
            med_stage_trades=float(g["stage_trades"].median()),
            avg_stage_rt=float(g["stage_rt"].mean()),
            avg_stage_rt_win=float(g["stage_rt_win"].mean()),
            avg_days=float(g["n_days"].mean())))
    return pd.DataFrame(rows), pd.DataFrame(s_rows)


def main():
    t0 = time.time()
    all_ov, all_br, all_reg = [], [], []
    for code, label in INDEXES:
        # 各指数自身可用区间（不早于2010-01-04）
        raw = rb.load_index(code)
        s = max(BASE_START, str(raw.index[0].date()))
        e = COMMON_END
        ov, br, rg = run_one(code, label, s, e)
        all_ov.append(ov)
        all_br.append(br)
        all_reg.append(rg)
        best = ov.sort_values("total_return", ascending=False).iloc[0]
        print(f"[{code} {label:6s}] {s}~{e} days={len(raw)} "
              f"bull={rg.loc[rg.regime=='上升','day_share'].iat[0]:.1%} "
              f"bear={rg.loc[rg.regime=='下行','day_share'].iat[0]:.1%} "
              f"best={best['name']} {best['total_return']:+.1%} "
              f"M3trades={int(ov.loc[ov.name=='M3_唐奇安通道突破','trades'].iat[0])} "
              f"({time.time()-t0:.1f}s)", flush=True)

    ov = pd.concat(all_ov, ignore_index=True)
    br = pd.concat(all_br, ignore_index=True)
    rg = pd.concat(all_reg, ignore_index=True)
    ov.to_csv(OUT / "multi_index_overall.csv", index=False, encoding="utf-8-sig")
    br.to_csv(OUT / "multi_index_by_regime.csv", index=False, encoding="utf-8-sig")
    rg.to_csv(OUT / "multi_index_regime_summary.csv", index=False, encoding="utf-8-sig")

    # 共同窗口（全8指数 2020-01-02~2026-12-21）单独跑，保证严格横向可比
    ov_c, br_c = [], []
    for code, label in INDEXES:
        o, b, _ = run_one(code, label, COMMON_START, COMMON_END)
        ov_c.append(o)
        br_c.append(b)
    ov_c = pd.concat(ov_c, ignore_index=True)
    br_c = pd.concat(br_c, ignore_index=True)
    ov_c.to_csv(OUT / "common_window_overall.csv", index=False, encoding="utf-8-sig")
    br_c.to_csv(OUT / "common_window_by_regime.csv", index=False, encoding="utf-8-sig")

    # 跨指数汇总：全区间各自 / 全区间共同5指数 / 共同窗口8指数
    cs_list, cs_stage = [], []
    for tag, o, b, codes in [
        ("各自全区间_8指数", ov, br, [c for c, _ in INDEXES]),
        ("2010全区间_5指数", ov, br, COMMON_FULL5),
        ("共同窗口2020_8指数", ov_c, br_c, [c for c, _ in INDEXES]),
    ]:
        a, d = cross_section(o, b, tag, codes)
        cs_list.append(a)
        cs_stage.append(d)
    cs = pd.concat(cs_list, ignore_index=True)
    cs_st = pd.concat(cs_stage, ignore_index=True)
    cs.to_csv(OUT / "cross_index_overall.csv", index=False, encoding="utf-8-sig")
    cs_st.to_csv(OUT / "cross_index_by_regime.csv", index=False, encoding="utf-8-sig")

    # 关键透视表：策略 × 指数 收益 / 成交笔数
    ov.pivot(index="name", columns="index", values="total_return").to_csv(
        OUT / "pivot_return_by_index.csv", encoding="utf-8-sig")
    ov.pivot(index="name", columns="index", values="trades").to_csv(
        OUT / "pivot_trades_by_index.csv", encoding="utf-8-sig")
    ov_c.pivot(index="name", columns="index", values="total_return").to_csv(
        OUT / "pivot_common_return_by_index.csv", encoding="utf-8-sig")
    ov_c.pivot(index="name", columns="index", values="trades").to_csv(
        OUT / "pivot_common_trades_by_index.csv", encoding="utf-8-sig")

    # 与单指数上证基线（R1口径）的笔数对照
    base = pd.read_csv(ROOT / "regime_backtest_results" / "strategy_overall.csv")
    base[["name", "trades", "roundtrips", "trades_per_year", "turnover_per_year"]].to_csv(
        OUT / "shanghai_baseline_trades.csv", index=False, encoding="utf-8-sig")

    print(f"[multi-index done] {time.time()-t0:.1f}s -> {OUT}", flush=True)


if __name__ == "__main__":
    main()
