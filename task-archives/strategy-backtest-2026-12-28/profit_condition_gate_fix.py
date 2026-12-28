#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""修正统一 MA250 市场状态闸门：以 T 日收盘状态决定 T+1 目标，严格无未来函数。"""
from __future__ import annotations
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path("D:/新建文件夹/2026-12-18-21-58-36")
sys.path.insert(0, str(ROOT))
import quirky_strategies_backtest as Q
import classic_strategies_backtest as C

OUT = ROOT / "profit_conditions_experiments.json"
BASE = dict(COMM_RATE=Q.COMM_RATE, MIN_COMM=Q.MIN_COMM, SLIP=Q.SLIP, STAMP=Q.STAMP)


def metrics(eq, tr, label):
    m = Q.calc_metrics(eq, tr, label)
    return dict(ann=m["ann_return"], is_ann=m["is_ann"], oos_ann=m["oos_ann"],
                mdd=m["max_drawdown"], sharpe=m["sharpe"], trades=m["trade_count"])


def main():
    data = json.loads(OUT.read_text(encoding="utf-8"))
    for mod in (Q, C):
        mod.COMM_RATE, mod.MIN_COMM, mod.SLIP, mod.STAMP = BASE.values()
    p, daily = Q.prepare()
    p = C.enrich(p)
    for w in (5, 10, 20, 40, 60):
        col = f"ret{w}"
        if col not in p.columns:
            p[col] = p.groupby("code", sort=False)["close"].pct_change(w).astype("float32")
    dates = sorted(d for d in p["date"].unique()
                   if pd.Timestamp(Q.EVAL_START) <= d <= pd.Timestamp(Q.EVAL_END))
    by_date = {d: g.set_index("code") for d, g in p.groupby("date", sort=False)}
    etf300 = C.load_etf("510300")
    gate_on = {d: (d in etf300.index and etf300.loc[d, "close"] > etf300.loc[d, "ma250"]) for d in dates}
    b_target = Q.build_liquid_basket(p, dates, n=20)
    stored = {}
    for fn in ("quirky_strategies_results.json", "classic_strategies_results.json"):
        for r in json.loads((ROOT / fn).read_text(encoding="utf-8"))["results"]:
            stored[r["id"]] = r

    # 清除待修正条目（含 M03 重复条目）
    fix_sids = ("Q01", "T02", "D01", "D02", "D03", "M03", "B04")
    data["condition_grid"] = [g for g in data["condition_grid"]
                              if not (g["sid"] in fix_sids and g["variant"] == "GATE_MA250")]

    def gate_targets(t_base):
        """T日收盘gate → T+1开盘目标"""
        return {dates[i]: (list(t_base[dates[i]]) if gate_on.get(dates[i - 1], False) else [])
                for i in range(1, len(dates))} | {dates[0]: []}

    new = []
    def add(sid, eq, tr, desc):
        m = metrics(eq, tr, sid)
        m.update(dict(sid=sid, variant="GATE_MA250", desc=desc, dim="市场状态"))
        new.append(m)
        print(f"  [gate] {sid:4s} ann={m['ann']*100:+6.2f}% is={m['is_ann']*100:+6.1f}% "
              f"oos={m['oos_ann']*100:+6.1f}% tr={m['trades']:4d}", flush=True)

    # Q01 黑周四空仓 + MA250闸门
    exp = {d: (d.weekday() != 3 and gate_on.get(dates[i - 1], False))
           for i, d in enumerate(dates)}
    eq, tr = Q.sim_basket_timing(p, b_target, dates, exp, "Q01")
    add("Q01", eq, tr, "黑周四空仓+沪深300>MA250才持仓")

    # T02 均线多头排列
    t = C.periodic_targets(by_date, dates, lambda g: g["ret20"], n=10, rebal=20,
                           extra_filter=lambda g: (g["close"] > g["ma5"]) & (g["ma5"] > g["ma10"]) &
                                                  (g["ma10"] > g["ma20"]) & (g["ma20"] > g["ma60"]))
    eq, tr = Q.sim_targets(by_date, gate_targets(t), dates, "T02")
    add("T02", eq, tr, "均线多头排列+沪深300>MA250才持仓")

    # D01 / D02 / D03
    fns = {"D01": lambda g: g["ret20"], "D02": lambda g: g["ret120_ex20"],
           "D03": lambda g: g["ret20"] / g["vol20"].replace(0, np.nan)}
    for sid, fn in fns.items():
        t = C.periodic_targets(by_date, dates, fn, n=10, rebal=20,
                               extra_filter=lambda g: g["ret20"] > 0)
        eq, tr = Q.sim_targets(by_date, gate_targets(t), dates, sid)
        add(sid, eq, tr, f"{stored[sid]['name']}+沪深300>MA250才持仓")

    # M03 20日反转
    t = C.periodic_targets(by_date, dates, lambda g: -g["ret20"], n=10, rebal=20,
                           extra_filter=lambda g: g["ret20"] < 0)
    eq, tr = Q.sim_targets(by_date, gate_targets(t), dates, "M03")
    add("M03", eq, tr, "20日跌幅前20%反转+沪深300>MA250才持仓")

    # B04 2560基础突破（信号日闸门）
    m = (p["cross_c25"] & p["cross_v560"] & (p["amount"] >= 5e7) &
         (p["close"] > 2.0) & (p["pctChg"].abs() < 9.5) & (p["date"] <= Q.EVAL_END))
    sub = p.loc[m, ["date", "code", "amt_rank"]]
    sub = sub[sub["date"].map(gate_on).fillna(False)]
    sig = [(d, c, float(s)) for d, c, s in zip(sub["date"], sub["code"], sub["amt_rank"])]
    eq, tr = Q.sim_signals(p, dates, sig, "B04", hold_days=10)
    add("B04", eq, tr, "2560基础突破+沪深300>MA250才开新仓")

    data["condition_grid"].extend(new)
    data["generated_at"] = pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S")
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[done] fixed {len(new)} gated variants | total grid={len(data['condition_grid'])}")


if __name__ == "__main__":
    main()
