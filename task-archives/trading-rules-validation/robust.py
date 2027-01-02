# -*- coding: utf-8 -*-
"""分段稳健性：前段(2010-2017)/后段(2018-2026)与剔除强势年份后的表现。"""
import numpy as np, pandas as pd
from common import OUT

te = pd.read_csv(f"{OUT}/trades_entry_ex.csv", parse_dates=["entry_date"])
tx = pd.read_csv(f"{OUT}/trades_exit_ex.csv", parse_dates=["entry_date"])
for d in (te, tx):
    d["yr"] = d["entry_date"].dt.year


def tstat(s):
    return s.mean() / s.std(ddof=1) * np.sqrt(len(s)) if len(s) > 2 else np.nan


rows = []
for code, g in te.groupby("规则"):
    a = g[g.yr <= 2017]; b = g[g.yr >= 2018]
    yr = g.groupby("yr")["超额"].mean()
    rows.append({"族": "入场", "编号": code, "指标": "均笔超额", "全期": g["超额"].mean(), "前段2010-17": a["超额"].mean(),
                 "后半段t": tstat(b["超额"]), "后段2018-26": b["超额"].mean(), "剔除强势年": g[~g.yr.isin([2014, 2020, 2025])]["超额"].mean(),
                 "年度为负年数": int((yr < 0).sum()), "年数": len(yr)})
for code, g in tx.groupby("规则"):
    a = g[g.yr <= 2017]; b = g[g.yr >= 2018]
    yr = g.groupby("yr")["ret"].mean()
    rows.append({"族": "出场", "编号": code, "指标": "均笔收益", "全期": g["ret"].mean(), "前段2010-17": a["ret"].mean(),
                 "后半段t": tstat(b["ret"]), "后段2018-26": b["ret"].mean(), "剔除强势年": g[~g.yr.isin([2014, 2020, 2025])]["ret"].mean(),
                 "年度为负年数": int((yr < 0).sum()), "年数": len(yr)})
rb = pd.DataFrame(rows)
rb.to_csv(f"{OUT}/robust_split.csv", index=False, encoding="utf-8-sig")
pd.set_option("display.width", 240); pd.set_option("display.max_rows", 80)
print(rb.assign(**{c: (rb[c] * 100).round(2) for c in ["全期", "前段2010-17", "后段2018-26", "剔除强势年", "后半段t"]}).round(2).to_string(index=False))
