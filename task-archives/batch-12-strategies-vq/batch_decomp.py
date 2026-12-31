# -*- coding: utf-8 -*-
"""口径分解：VQ 全开 vs 逐项关掉（成本 / 9.5% 开盘带 / 成交量上限 / 整手）→ 每项对年化的边际贡献"""
import json
from pathlib import Path

import pandas as pd

import vq_core

ROOT = Path(".")
META = {
    "OIL": dict(start="2017-03-15", end="2026-12-31"),
    "B01": dict(start="2012-01-10", end="2026-12-31"),
    "B02": dict(start="2024-01-02", end="2026-12-31"),
    "B03": dict(start="2017-06-12", end="2026-12-31"),
    "B04": dict(start="2020-03-25", end="2026-12-31"),
    "B05": dict(start="2020-05-07", end="2026-12-31"),
    "B06": dict(start="2020-03-25", end="2026-12-31"),
    "B07": dict(start="2017-12-29", end="2026-12-31"),
    "B08": dict(start="2019-09-19", end="2026-12-30"),
    "B09": dict(start="2012-06-13", end="2026-12-31"),
    "B10": dict(start="2020-05-15", end="2026-12-31"),
    "B11": dict(start="2020-04-23", end="2026-12-31"),
    "B12": dict(start="2022-11-01", end="2026-12-31"),
    "B13": dict(start="2017-07-31", end="2026-12-31"),
    "B14": dict(start="2022-07-06", end="2026-12-31"),
}
VARI = {
    "base": {},
    "no_cost": dict(commission=0.0, min_fee=0.0, stamp=0.0, slippage=0.0),
    "no_band": dict(band=None),
    "no_vol": dict(volume_cap=False),
    "lot1": dict(lot_step=1),
    "ideal": dict(commission=0.0, min_fee=0.0, stamp=0.0, slippage=0.0, band=None, lot_step=1, volume_cap=False),
}


def states_of(df):
    state, out = {}, []
    for dt, g in df.sort_values(["date", "code"]).groupby("date"):
        for r in g.itertuples():
            v = float(r.wt)
            if v > 0.01:
                state[r.code] = round(v / 100.0, 6)
            else:
                state.pop(r.code, None)
        out.append((dt.strftime("%Y-%m-%d"), dict(state)))
    return pd.DataFrame(out, columns=["date", "weights"])


def schedule(codes, states, start, end):
    days = [d.strftime("%Y-%m-%d") for d in vq_core.calendar(codes)]
    sched = []
    for r in states.itertuples():
        if r.date < start or r.date > end:
            continue
        d = r.date
        if d not in days:
            nxt = [x for x in days if x >= d]
            if not nxt:
                continue
            d = nxt[0]
        i = days.index(d)
        sched.append((days[i - 1] if i > 0 else d, d, r.weights))
    return sched


if __name__ == "__main__":
    rec = pd.read_csv(ROOT / "_oil2/records_assembled.csv", parse_dates=["date"], dtype={"code": str})
    out = {}
    for sid, m in META.items():
        st = states_of(rec[rec.sid == sid])
        codes = sorted(set(rec[rec.sid == sid].code.unique()))
        sched = schedule(codes, st, m["start"], m["end"])
        if not sched:
            continue
        first = max(m["start"], sched[0][1])
        out[sid] = {}
        for tag, kw in VARI.items():
            r = vq_core.run_schedule(codes, sched, start=first, end=m["end"], capital=100_000, **kw)
            s = r["summary"]
            out[sid][tag] = dict(annual=100 * (s["annual_return"] or 0), total=100 * s["total_return"],
                                 mdd=100 * s["max_drawdown"], sharpe=s["sharpe"] or 0,
                                 trades=s["trade_count"], unfilled=len(r["unfilled"]), turn=s["annual_turnover"])
        b = out[sid]["base"]["annual"]
        print(sid, {k: round(v["annual"], 1) for k, v in out[sid].items()},
              "| Δ", {k: round(v["annual"] - b, 1) for k, v in out[sid].items()}, flush=True)

    json.dump(out, open(ROOT / "_oil2/decomp.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("saved")
