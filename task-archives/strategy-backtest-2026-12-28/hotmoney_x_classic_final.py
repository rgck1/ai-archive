#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
游资 × 经典策略：最终统一口径资金级组合模拟与相关性/区间修正
- 与 hotmoney_style_backtest.py 完全一致：10万元、10%单笔仓位、10只持仓、
  固定种子、T日收盘信号/T+1开盘成交、佣金0.025%最低5元+滑点0.05%/边+卖出印花税0.1%
- 同时输出样本内(2021-2023)与样本外(2024-2026)分段绩效
"""
from __future__ import annotations
import sys, time
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, "D:/新建文件夹/2026-12-18-21-58-36")
import hotmoney_style_backtest as H
import hotmoney_x_classic_backtest as X

ROOT = Path("D:/新建文件夹/2026-12-18-21-58-36")
OUT = ROOT / "hotmoney_x_classic_results"


class ComboSim(H.Sim):
    def __init__(self, p, daily, name, signals):
        base = name.split("x")[0].split("_")[0]
        super().__init__(p, daily, base, signals)
        self.name = name
        self.rng = np.random.default_rng(20261225 + sum(ord(ch) for ch in name))
        self.classic_base = base in X.CLASSIC_LABEL

    def can_buy(self, row, gap):
        if self.classic_base:
            if row is None or row["volume"] <= 0 or np.isnan(row["open"]):
                return False, "no_data"
            if gap >= 0.097 or gap <= -0.097:
                return False, "limit_open"
            return True, "ok"
        return H.Sim.can_buy(self, row, gap)

    def hold_days_limit(self):
        return 1 if self.classic_base else H.Sim.hold_days_limit(self)

    def stop_loss(self):
        return None if self.classic_base else H.Sim.stop_loss(self)


def seg_stat(eq, tr, start, end):
    e = eq[(eq["date"] >= start) & (eq["date"] <= end)]
    if len(e) < 5:
        return dict(ret=np.nan, mdd=np.nan, sharpe=np.nan, trades=0)
    r = e["equity"].pct_change().fillna(0.0)
    total = e["equity"].iloc[-1] / e["equity"].iloc[0] - 1.0
    dd = (e["equity"] / e["equity"].cummax() - 1.0).min()
    sharpe = r.mean() / r.std() * np.sqrt(252) if r.std() > 0 else 0.0
    ntr = 0
    if len(tr):
        sd = pd.to_datetime(tr["sell_date"])
        ntr = int(((sd >= start) & (sd <= end)).sum())
    return dict(ret=total, mdd=dd, sharpe=sharpe, trades=ntr)


def main():
    t0 = time.time()
    panel = H.load_panel()
    p = X.compute_classic_features(H.build_features(panel))
    daily = H.build_market(p)
    hot = H.gen_signals(p)
    cla = X.gen_classic_signals(p)
    hot_set = {k: set(v) for k, v in hot.items()}
    cla_set = {k: set(v) for k, v in cla.items()}

    idx0 = pd.read_csv(H.IDX_FILE)
    idx0 = idx0[idx0["指数代码"].astype(str).str.zfill(6) == "000001"].copy()
    idx0["date"] = pd.to_datetime(idx0["date"])
    idx0 = idx0.sort_values("date").drop_duplicates("date").set_index("date")
    idx0["ma20"] = idx0["close"].rolling(20, min_periods=20).mean()
    g6_days = set(idx0.index[(idx0["close"] > idx0["ma20"]) &
                             (daily["emo_state"].reindex(idx0.index) == "hot").fillna(False)])

    targets = {
        "S1": hot["S1"], "S4": hot["S4"], "S7": hot["S7"], "S8": hot["S8"],
        "C4": cla["C4"], "C6": cla["C6"],
        "S7xC6": sorted(hot_set["S7"] & cla_set["C6"]),
        "S8xC5": sorted(hot_set["S8"] & cla_set["C5"]),
        "S7_x_G6": [x for x in hot["S7"] if x[0] in g6_days],
    }
    rows = []
    for name, sigs in targets.items():
        sim = ComboSim(p, daily, name, sigs)
        eq, tr = sim.run()
        m = H.metrics(eq, tr)
        full = seg_stat(eq, tr, pd.Timestamp(H.EVAL_START), pd.Timestamp(H.EVAL_END))
        is_ = seg_stat(eq, tr, pd.Timestamp(H.EVAL_START), X.IS_END)
        oos = seg_stat(eq, tr, X.OOS_START, pd.Timestamp(H.EVAL_END))
        rows.append(dict(name=name, signals=len(sigs), trades=full["trades"],
                         total_return=full["ret"], ann_return=m["ann_return"],
                         max_drawdown=full["mdd"], sharpe=full["sharpe"],
                         win_rate=m["win_rate"], avg_ret=m["avg_ret"],
                         trades_per_year=m["trades_per_year"],
                         pos_year_ratio=m["positive_year_ratio"],
                         is_ret=is_["ret"], is_trades=is_["trades"],
                         oos_ret=oos["ret"], oos_mdd=oos["mdd"], oos_trades=oos["trades"]))
        eq.to_csv(OUT / f"portfolio_equity_{name}.csv", index=False, encoding="utf-8-sig")
        if len(tr):
            tr.to_csv(OUT / f"portfolio_trades_{name}.csv", index=False, encoding="utf-8-sig")
        print(f"[{name}] n={full['trades']:5d} total={full['ret']:+.2%} mdd={full['mdd']:.2%} "
              f"IS={is_['ret']:+.2%} OOS={oos['ret']:+.2%} ({time.time()-t0:.1f}s)", flush=True)
    pd.DataFrame(rows).to_csv(OUT / "final_portfolio_comparison.csv", index=False, encoding="utf-8-sig")

    # 修正区间后的日度信号代理相关性与组合表现（仅用于相关性/分散度参考）
    evaluate = X.make_evaluator(p, daily)
    selected = ["S1", "S4", "S7", "S8", "C1", "C4", "C6", "C10", "S7xC6", "S8xC5"]
    daily_ret = {}
    for name in selected:
        s0, c0 = (name.split("x") + [""])[:2]
        if name in X.CLASSIC_LABEL:
            tr = evaluate(name, cla[name])
        else:
            tr = evaluate(s0, hot[s0] if not c0 else sorted(hot_set[s0] & cla_set[c0]))
        daily_ret[name] = tr.groupby("sell_date")["ret"].mean()
    dr = pd.DataFrame(daily_ret).loc[pd.Timestamp(H.EVAL_START):pd.Timestamp(H.EVAL_END)].fillna(0.0)
    dr.to_csv(OUT / "proxy_daily_returns_eval_window.csv", encoding="utf-8-sig")
    dr.corr().to_csv(OUT / "proxy_correlation_eval_window.csv", encoding="utf-8-sig")

    idx = pd.read_csv(H.IDX_FILE)
    idx = idx[idx["指数代码"].astype(str).str.zfill(6) == "000001"].copy()
    idx["date"] = pd.to_datetime(idx["date"])
    idx = idx.sort_values("date").drop_duplicates("date").set_index("date")
    sh = idx["close"].pct_change().reindex(dr.index).fillna(0.0)
    sh.iloc[0] = 0.0  # 以 2021-01-04 收盘为基准，与 benchmark.csv 起止点位口径一致
    assert abs((1 + sh).prod() - 1 - 0.0346287337729998) < 1e-6, "index baseline mismatch"

    # 用等权日收益（非复利净值）作为分散度示意，避免把高换手信号代理当资金净值
    p_rows = []
    for name in selected:
        p_rows.append(dict(portfolio=name, avg_daily_ret=dr[name].mean(),
                           corr_with_sh=dr[name].corr(sh), active_days=(dr[name] != 0).sum()))
    for pname, members in {
        "等权_四游资": ["S1", "S4", "S7", "S8"],
        "等权_四经典": ["C1", "C4", "C6", "C10"],
        "等权_两共振": ["S7xC6", "S8xC5"],
        "等权_十策略": selected,
    }.items():
        s = dr[members].mean(axis=1)
        p_rows.append(dict(portfolio=pname, avg_daily_ret=s.mean(),
                           corr_with_sh=s.corr(sh), active_days=(s != 0).sum()))
    p_rows.append(dict(portfolio="上证指数基准", avg_daily_ret=sh.mean(), corr_with_sh=1.0,
                       active_days=(sh != 0).sum()))
    pd.DataFrame(p_rows).to_csv(OUT / "proxy_dispersion.csv", index=False, encoding="utf-8-sig")
    print(f"[done] {time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
