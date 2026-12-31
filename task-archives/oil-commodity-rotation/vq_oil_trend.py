#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""原油商品轮动：T1 反转模板（加均线过滤变体）网格 —— 看能否在全期复现平台量级"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

import vq_core
import vq_templates as T

ROOT = Path(__file__).parent
POOL = ["501018", "160416", "161129", "162411", "160216"]
CASH = "511880"
BASE = dict(id="S13", name="原油商品轮动策略", author="量化交易员", template="T1",
            pool=POOL, freq="daily", start="2017-03-15", end="2026-12-31",
            params=dict(mode="reversal", k=5, drop=0.02, max_hold=10, exit_up=0.02, tp=None,
                        cash_etf=CASH, filter_ma=None, exit_ma=False))
IDEAL = dict(commission=0.0, min_fee=0.0, slippage=0.0, band=None, lot_step=1, volume_cap=False)


def run(params, ideal=False):
    sp = json.loads(json.dumps(BASE))
    sp["params"].update(params)
    eng = T.SpecEngine(sp)
    sch = eng.build()
    codes = sorted(set(POOL) | {CASH, T.BENCH})
    kw = dict(IDEAL) if ideal else {}
    res = vq_core.run_schedule(codes, sch, start=sp["start"], end=sp["end"], **kw)
    return res


def main():
    rows = []
    for fma in [20, 60, 120]:
        for exit_ma in [False, True]:
            for drop in [0.015, 0.02, 0.03]:
                for k in [3, 5]:
                    for mh in [5, 10, 20]:
                        res = run(dict(filter_ma=fma, exit_ma=exit_ma, drop=drop, k=k, max_hold=mh, exit_up=None))
                        s = res["summary"]
                        rows.append(dict(filter_ma=fma, exit_ma=exit_ma, drop=drop, k=k, max_hold=mh,
                                         annual=s["annual_return"], mdd=s["max_drawdown"], sharpe=s["sharpe"],
                                         sw=s["rebalances"] / ((pd.Timestamp(s["end"]) - pd.Timestamp(s["start"])).days / 365.25),
                                         turnover=s["annual_turnover"], trades=s["trade_count"]))
        print("done fma", fma, flush=True)
    g = pd.DataFrame(rows).sort_values("annual", ascending=False)
    g.to_csv(ROOT / "原油商品轮动_模板趋势过滤网格.csv", index=False, encoding="utf-8-sig")
    print(g.head(15).round(3).to_string())
    print("rhythm near 22:")
    print(g.assign(d=(g.sw - 22).abs()).sort_values("d").head(8).round(3).to_string())


if __name__ == "__main__":
    main()
