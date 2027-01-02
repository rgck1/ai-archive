# -*- coding: utf-8 -*-
"""对出场族与择时族做「月度时间序列超额收益」显著性检验（避免逐笔 t 因重叠持仓被高估）。"""
import numpy as np, pandas as pd
from common import OUT
from panel import Panel

p = Panel("stock")
ew = (1 + p.RET.where(p.valid).mean(axis=1).fillna(0.0)).cumprod()
ew_m = ew.resample("ME").last().pct_change().dropna()


def monthly_t(cur):
    cur = cur.resample("ME").last().dropna()
    m = cur.pct_change().dropna()
    idx = m.index.intersection(ew_m.index)
    d = (m.reindex(idx) - ew_m.reindex(idx)).dropna()
    n = len(d)
    return d.mean(), d.mean() / d.std(ddof=1) * np.sqrt(n), n, d.mean() * 12


rows = []
cx = pd.read_csv(f"{OUT}/curves_exit.csv", parse_dates=["date"]).set_index("date")
for code in [c for c in cx.columns if c.startswith("X")]:
    ex, t, n, ann = monthly_t(cx[code])
    rows.append({"编号": code, "口径": "月度超额 vs 等权全样本", "月均超额": ex, "折年化超额": ann, "t": t, "月数": n})
# X vs X22（不错的出场基准）
x22 = cx["X22"].resample("ME").last().pct_change()
for code in [c for c in cx.columns if c.startswith("X") and c != "X22"]:
    m = cx[code].resample("ME").last().pct_change()
    idx = m.index.intersection(x22.index)
    d = (m.reindex(idx) - x22.reindex(idx)).dropna()
    rows.append({"编号": code, "口径": "月度差 vs X22(不止损)", "月均超额": d.mean(), "折年化超额": d.mean() * 12,
                 "t": d.mean() / d.std(ddof=1) * np.sqrt(len(d)), "月数": len(d)})
out = pd.DataFrame(rows)
out.to_csv(f"{OUT}/signif_exit.csv", index=False, encoding="utf-8-sig")

td = pd.read_csv(f"{OUT}/timing_daily_ret.csv", parse_dates=["date"]).set_index("date")
t01 = td["T01"].resample("ME").apply(lambda s: (1 + s).prod() - 1)
rows = []
for code in [c for c in td.columns if c.startswith("T")]:
    m = td[code].resample("ME").apply(lambda s: (1 + s).prod() - 1)
    idx = m.index.intersection(t01.index)
    d = (m.reindex(idx) - t01.reindex(idx)).dropna()
    rows.append({"编号": code, "口径": "月度差 vs T01买入持有", "月均差": d.mean(), "折年化差": d.mean() * 12,
                 "t": d.mean() / d.std(ddof=1) * np.sqrt(len(d)), "月数": len(d)})
out2 = pd.DataFrame(rows)
out2.to_csv(f"{OUT}/signif_timing.csv", index=False, encoding="utf-8-sig")
pd.set_option("display.width", 200)
print(out.round(4).to_string(index=False))
print(out2.round(4).to_string(index=False))
