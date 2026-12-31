#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""原油商品轮动：记录重放（VQ 口径 / 理想化）→ 三段可见区间，输出指标与净值"""
import json
from pathlib import Path

import pandas as pd

import vq_core

ROOT = Path(__file__).parent
CODES = ["501018", "160416", "161129", "162411", "160216", "511880"]
SEGMENTS = [("A", "2020-03-02", "2021-11-29"),
            ("B", "2022-05-06", "2023-11-21"),
            ("C", "2024-11-07", "2026-12-18")]
IDEAL = dict(commission=0.0, min_fee=0.0, stamp=0.0, slippage=0.0, band=None, lot_step=1, volume_cap=False)


def load_states():
    df = pd.read_csv(ROOT / "原油商品轮动_调仓记录.csv", parse_dates=["date"], dtype={"code": str})
    state, out = {}, []
    for dt, g in df.groupby("date"):
        for r in g.itertuples():
            state[r.code] = float(r.wt)
        legs = {k: round(v / 100.0, 6) for k, v in state.items() if v > 0.01}
        out.append((dt.strftime("%Y-%m-%d"), legs))
    return pd.DataFrame(out, columns=["date", "weights"])


def build_schedule(states, start, end):
    days = vq_core.calendar(CODES)
    days_s = [d.strftime("%Y-%m-%d") for d in days]
    sub = states[(states.date >= start) & (states.date <= end)]
    sched = []
    for r in sub.itertuples():
        d = r.date
        i = days_s.index(d) if d in days_s else None
        if i is None:
            continue
        sig = days_s[i - 1] if i > 0 else d
        sched.append((sig, d, r.weights))
    return sched


def run(states, start, end, ideal=False):
    sched = build_schedule(states, start, end)
    kw = dict(IDEAL) if ideal else {}
    res = vq_core.run_schedule(CODES, sched, start=start, end=end, capital=100_000, **kw)
    return res


def main():
    states = load_states()
    rows, curves = [], []
    for tag, s, e in SEGMENTS:
        rv = run(states, s, e, ideal=False)
        ri = run(states, s, e, ideal=True)
        sv, si = rv["summary"], ri["summary"]
        rows.append(dict(seg=tag, start=s, end=e, days=sv["days"], rebalances=rv["summary"]["rebalances"],
                         vq_total=sv["total_return"], vq_annual=sv["annual_return"], vq_mdd=sv["max_drawdown"],
                         vq_sharpe=sv["sharpe"], vq_vol=sv["volatility"], vq_turnover=sv["annual_turnover"],
                         ideal_total=si["total_return"], ideal_annual=si["annual_return"], ideal_mdd=si["max_drawdown"],
                         ideal_sharpe=si["sharpe"], trades=sv["trade_count"], unfilled=len(rv["unfilled"]),
                         vq_fees=sv["fees"], ideal_trades=ri["summary"]["trade_count"]))
        for c in rv["curve"]:
            curves.append(dict(seg=tag, date=c["date"], nav=c["nav"], vq=True))
        for c in ri["curve"]:
            curves.append(dict(seg=tag, date=c["date"], nav=c["nav"], vq=False))
        print(tag, s, e, "days", sv["days"], "reb", rv["summary"]["rebalances"],
              "VQ 年化", round((sv["annual_return"] or 0) * 100, 1), "回撤", round(sv["max_drawdown"] * 100, 1),
              "夏普", round(sv["sharpe"] or 0, 2), "累计", round(sv["total_return"] * 100, 1),
              "| 理想 年化", round((si["annual_return"] or 0) * 100, 1), "累计", round(si["total_return"] * 100, 1),
              "成交", sv["trade_count"], "未成交", len(rv["unfilled"]), flush=True)
    out = pd.DataFrame(rows)
    out.to_csv(ROOT / "原油商品轮动_记录重放.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(curves).to_csv(ROOT / "原油商品轮动_重放净值.csv", index=False, encoding="utf-8-sig")
    # 拼接估计（忽略缺口，按交易日复合）
    tot_v = (1 + out.vq_total).prod() - 1
    tot_i = (1 + out.ideal_total).prod() - 1
    n_days = int(out.days.sum())
    print("拼接 VQ 累计", round(tot_v * 100, 1), "复合年化", round(((1 + tot_v) ** (252 / n_days) - 1) * 100, 1),
          "| 理想 累计", round(tot_i * 100, 1), "复合年化", round(((1 + tot_i) ** (252 / n_days) - 1) * 100, 1),
          "| 天数", n_days)
    json.dump(dict(rows=rows, total_vq=tot_v, total_ideal=tot_i, days=n_days),
              open(ROOT / "原油商品轮动_记录重放.json", "w", encoding="utf-8"), ensure_ascii=False, default=str)


if __name__ == "__main__":
    main()
