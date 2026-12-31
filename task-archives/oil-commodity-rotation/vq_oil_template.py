#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""原油商品轮动 → T1 模板（短周期反转变体）校准与重跑"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

import vq_core
import vq_templates as T

ROOT = Path(__file__).parent
POOL = ["501018", "160416", "161129", "162411", "160216"]
CASH = "511880"
SPEC = dict(id="S13", name="原油商品轮动策略", author="量化交易员", template="T1",
            pool=POOL, freq="daily", start="2017-03-15", end="2026-12-31",
            params=dict(mode="reversal", k=5, drop=0.02, max_hold=10, exit_up=0.02, tp=None,
                        cash_etf=CASH),
            platform=dict(total=8.4734, annual=0.2578, mdd=-0.1509, sharpe=1.234, vol=0.1750,
                          window="2017-03-15~2026-12-31", src="平台披露"))
IDEAL = dict(commission=0.0, min_fee=0.0, slippage=0.0, band=None, lot_step=1, volume_cap=False)


def rhythm(res):
    s = res["summary"]
    d0, d1 = pd.Timestamp(s["start"]), pd.Timestamp(s["end"])
    yrs = max((d1 - d0).days / 365.25, 1e-9)
    return s["rebalances"] / yrs


def run(eng_spec, ideal=False):
    eng = T.SpecEngine(eng_spec)
    sch = eng.build()
    codes = sorted(set(eng_spec["pool"]) | {CASH, T.BENCH})
    kw = dict(IDEAL) if ideal else {}
    res = vq_core.run_schedule(codes, sch, start=eng_spec["start"], end=eng_spec["end"], **kw)
    return res, sch


def main():
    rows = []
    for drop in [0.015, 0.02, 0.025, 0.03, 0.04]:
        for k in [3, 4, 5]:
            for mh in [5, 10, 20]:
                for eu in [None, 0.01, 0.02]:
                    sp = json.loads(json.dumps(SPEC))
                    sp["params"].update(drop=drop, k=k, max_hold=mh, exit_up=eu)
                    res, sch = run(sp)
                    s = res["summary"]
                    sw = rhythm(res)
                    rows.append(dict(drop=drop, k=k, max_hold=mh, exit_up=eu, sw=sw, signals=len(sch),
                                     annual=s["annual_return"], total=s["total_return"], mdd=s["max_drawdown"],
                                     sharpe=s["sharpe"], turnover=s["annual_turnover"], trades=s["trade_count"],
                                     unfilled=len(res["unfilled"])))
        print("done drop", drop, flush=True)
    g = pd.DataFrame(rows)
    g["score"] = (np.log((g.sw + 0.5) / (22 + 0.5))).abs()
    g = g.sort_values("score")
    g.to_csv(ROOT / "原油商品轮动_模板参数网格.csv", index=False, encoding="utf-8-sig")
    print(g.head(12).to_string())
    best = g.iloc[0].to_dict()
    print("PICK", {k: best[k] for k in ["drop", "k", "max_hold", "exit_up", "sw", "annual", "mdd", "sharpe"]})

    sp = json.loads(json.dumps(SPEC))
    sp["params"].update(drop=float(best["drop"]), k=int(best["k"]), max_hold=int(best["max_hold"]),
                        exit_up=(None if pd.isna(best["exit_up"]) else float(best["exit_up"])))
    (ROOT / "原油商品轮动_模板配置.json").write_text(
        json.dumps(dict(spec=sp, pick={k: (None if pd.isna(v) else v) for k, v in best.items()}),
                   ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    for ideal in (False, True):
        res, sch = run(sp, ideal=ideal)
        s = res["summary"]
        tag = "ideal" if ideal else "vq"
        print(tag, "annual", round(s["annual_return"] * 100, 2), "mdd", round(s["max_drawdown"] * 100, 2),
              "sharpe", round(s["sharpe"] or 0, 3), "total", round(s["total_return"] * 100, 1),
              "sw", round(rhythm(res), 1), "trades", s["trade_count"], "unf", len(res["unfilled"]), flush=True)
        pd.DataFrame(res["curve"]).to_csv(ROOT / f"原油商品轮动_模板净值_{tag}.csv", index=False,
                                          encoding="utf-8-sig")
        pd.DataFrame(res["trades"]).to_csv(ROOT / f"原油商品轮动_模板交易_{tag}.csv", index=False,
                                           encoding="utf-8-sig")


if __name__ == "__main__":
    main()
