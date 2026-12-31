# -*- coding: utf-8 -*-
"""按策略重放：从调仓记录重建每日目标权重 → VQ 口径 / 理想化 → 指标与净值"""
import json
from pathlib import Path
import pandas as pd

import vq_core

ROOT = Path(".")
IDEAL = dict(commission=0.0, min_fee=0.0, stamp=0.0, slippage=0.0, band=None, lot_step=1, volume_cap=False)

rec = pd.read_csv(ROOT / "_oil2/records_assembled.csv", parse_dates=["date"], dtype={"code": str})
meta = json.load(open(ROOT / "_oil2/details2.json", encoding="utf-8"))
META = {
    "OIL": dict(d="", start="2017-03-15", end="2026-12-31"),
    "B01": dict(d="d04", start="2012-01-10", end="2026-12-31"),
    "B02": dict(d="d06", start="2024-01-02", end="2026-12-31"),
    "B03": dict(d="d10", start="2017-06-12", end="2026-12-31"),
    "B04": dict(d="d14", start="2020-03-25", end="2026-12-31"),
    "B05": dict(d="d18", start="2020-05-07", end="2026-12-31"),
    "B06": dict(d="d22", start="2020-03-25", end="2026-12-31"),
    "B07": dict(d="d26", start="2017-12-29", end="2026-12-31"),
    "B08": dict(d="d30", start="2019-09-19", end="2026-12-30"),
    "B09": dict(d="d36", start="2012-06-13", end="2026-12-31"),
    "B10": dict(d="d39", start="2020-05-15", end="2026-12-31"),
    "B11": dict(d="d43", start="2020-04-23", end="2026-12-31"),
    "B12": dict(d="d47", start="2022-11-01", end="2026-12-31"),
    "B13": dict(d="d50", start="2017-07-31", end="2026-12-31"),
    "B14": dict(d="d54", start="2022-07-06", end="2026-12-31"),
}


def states_of(sid):
    df = rec[rec.sid == sid].sort_values(["date", "code"])
    state, out = {}, []
    for dt, g in df.groupby("date"):
        for r in g.itertuples():
            v = float(r.wt)
            if v > 0.01:
                state[r.code] = round(v / 100.0, 6)
            else:
                state.pop(r.code, None)
        out.append((dt.strftime("%Y-%m-%d"), dict(state)))
    return pd.DataFrame(out, columns=["date", "weights"]), sorted(df[t].dropna().unique() if False else df.code.unique())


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
        sig = days[i - 1] if i > 0 else d
        sched.append((sig, d, r.weights))
    return sched


rows, curves, details = [], [], {}
for sid, m in META.items():
    st, _ = states_of(sid)
    codes = sorted(set(rec[rec.sid == sid].code.unique()))
    start, end = m["start"], m["end"]
    sched = schedule(codes, st, start, end)
    if not sched:
        print(sid, "NO SCHEDULE"); continue
    first = max(start, sched[0][1])
    rv = vq_core.run_schedule(codes, sched, start=first, end=end, capital=100_000)
    ri = vq_core.run_schedule(codes, sched, start=first, end=end, capital=100_000, **IDEAL)
    sv, si = rv["summary"], ri["summary"]
    row = dict(sid=sid, start=first, end=end, rec_first=st.date.iloc[0], rec_last=st.date.iloc[-1],
               n_dates=int(st.shape[0]), n_legs=int((rec.sid == sid).sum()), n_codes=len(codes),
               days=sv["days"], rebalances=sv["rebalances"],
               vq_total=sv["total_return"], vq_annual=sv["annual_return"], vq_mdd=sv["max_drawdown"],
               vq_sharpe=sv["sharpe"], vq_vol=sv["volatility"], vq_turnover=sv["annual_turnover"],
               ideal_total=si["total_return"], ideal_annual=si["annual_return"], ideal_mdd=si["max_drawdown"],
               ideal_sharpe=si["sharpe"], trades=sv["trade_count"], unfilled=len(rv["unfilled"]), fees=sv["fees"])
    rows.append(row)
    for tag, res in (("vq", rv), ("ideal", ri)):
        for c in res["curve"]:
            curves.append(dict(sid=sid, mode=tag, date=c["date"], nav=c["nav"]))
    details[sid] = dict(trades=rv["trades"], unfilled=rv["unfilled"])
    print(sid, f"{first}~{end}", "days", sv["days"], "reb", sv["rebalances"],
          "| VQ", f"年化 {100*(sv['annual_return'] or 0):.1f}% 累计 {100*sv['total_return']:.1f}% 回撤 {100*sv['max_drawdown']:.1f}% 夏普 {sv['sharpe'] or 0:.2f} 换手 {sv['annual_turnover']:.2f}",
          "| 理想", f"{100*(si['annual_return'] or 0):.1f}% / {100*si['total_return']:.1f}%",
          "| 成交", sv["trade_count"], "未成交", len(rv["unfilled"]), flush=True)

out = pd.DataFrame(rows)
out.to_csv(ROOT / "十二策略_记录重放.csv", index=False, encoding="utf-8-sig")
pd.DataFrame(curves).to_csv(ROOT / "十二策略_重放净值.csv", index=False, encoding="utf-8-sig")
json.dump(details, open(ROOT / "_oil2/replay_detail.json", "w", encoding="utf-8"), ensure_ascii=False, default=str)
print("saved", len(out))
