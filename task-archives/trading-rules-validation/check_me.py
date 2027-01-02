# -*- coding: utf-8 -*-
"""复核 E10/E11：月度横截面十分组（20日/60日反转与动量），输出多空与单调性。"""
import numpy as np, pandas as pd
from common import OUT, perf, COST_STOCK_BUY, COST_STOCK_SELL
from panel import Panel

p = Panel("stock")
C = p.C.values; dates = p.dates
me = pd.Series(dates, index=dates).dt.to_period("M")
mend = np.where((~me.duplicated(keep="last")).values)[0]
valid = p.valid.values & p.seasoned.values

rows = []
for lookback in (20, 60):
    ret_l = (p.C / p.C.shift(lookback) - 1).values
    groups = {g: [] for g in range(10)}
    spreads = []
    prev = {g: None for g in range(10)}
    for k in range(len(mend) - 1):
        i, j = mend[k], mend[k + 1]
        r = np.where(valid[i], ret_l[i], np.nan)
        ok = np.isfinite(r) & valid[i] & valid[j]
        if ok.sum() < 100:
            continue
        idx = np.where(ok)[0]
        order = idx[np.argsort(r[idx])]
        fwd = C[j, order] / C[i, order] - 1
        for g in range(10):
            seg = order[int(len(order) * g / 10): int(len(order) * (g + 1) / 10)]
            sel = np.isin(order, seg)
            gret = fwd[sel].mean()
            to = 0.0 if prev[g] is None else 1 - len(set(seg) & prev[g]) / max(len(seg), 1)
            groups[g].append(gret - to * (COST_STOCK_BUY + COST_STOCK_SELL))
            prev[g] = set(seg)
        spreads.append(groups[9][-1] - groups[0][-1])
    for g in range(10):
        a = np.array(groups[g])
        cv = np.cumprod(1 + a)
        rows.append({"排序窗口": f"{lookback}日", "组": f"G{g+1}", "月数": len(a),
                     "月均净收益": a.mean(), "年化": cv[-1] ** (12 / len(a)) - 1,
                     "累计": cv[-1] - 1, "胜率": (a > 0).mean(),
                     "月收益t": a.mean() / a.std(ddof=1) * np.sqrt(len(a))})
sp = pd.DataFrame(rows)
sp.to_csv(f"{OUT}/check_monthly_deciles.csv", index=False, encoding="utf-8-sig")
pd.set_option("display.width", 220)
for lb in ("20日", "60日"):
    d = sp[sp["排序窗口"] == lb]
    print("==", lb, " 月度十分组(按过去涨幅从低到高)：")
    print((d[["组", "月数", "月均净收益", "年化", "胜负" if False else "胜率", "月收益t"]]
           .assign(月均净收益=lambda x: (x["月均净收益"] * 100).round(2),
                   年化=lambda x: (x["年化"] * 100).round(1), 胜率=lambda x: (x["胜率"] * 100).round(0),
                   月收益t=lambda x: x["月收益t"].round(2)).to_string(index=False)))
