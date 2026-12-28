#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""游资战法条件分层与指数基准对照分析（事后分层，需前向验证）"""
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path("D:/新建文件夹/2026-12-18-21-58-36")
OUT = ROOT / "hotmoney_bt_results"
t = pd.read_csv(OUT / "all_signal_trades.csv", dtype={"code": str})
t["sig_date"] = pd.to_datetime(t["sig_date"])

def stat(x, name):
    if len(x) < 10:
        return None
    by_y = x.groupby("year")["ret"].agg(["size", "mean"])
    return dict(subset=name, n=len(x), avg_ret=x["ret"].mean(), median_ret=x["ret"].median(),
                win_rate=(x["ret"] > 0).mean(),
                t_stat=x["ret"].mean() / (x["ret"].std() / np.sqrt(len(x))),
                pos_year_ratio=(by_y["mean"] > 0).mean(), n_years=len(by_y),
                worst_year=by_y["mean"].min(), best_year=by_y["mean"].max())

rows = []
for s, g in t.groupby("strategy"):
    for name, sub in [("ALL", g),
                      ("emo=ice|hot", g[g["emo"].isin(["ice", "hot"])]),
                      ("emo=hot", g[g["emo"] == "hot"]),
                      ("emo=ice", g[g["emo"] == "ice"]),
                      ("trend=up", g[g["trend"] == "up"]),
                      ("emo=ice|hot & trend=up", g[g["emo"].isin(["ice", "hot"]) & (g["trend"] == "up")]),
                      ("emo=hot & trend=up", g[(g["emo"] == "hot") & (g["trend"] == "up")]),
                      ("emo=ice & trend=up", g[(g["emo"] == "ice") & (g["trend"] == "up")])]:
        r = stat(sub, f"{s} | {name}")
        if r:
            rows.append(r)
cd = pd.DataFrame(rows)
cd.to_csv(OUT / "condition_analysis.csv", index=False, encoding="utf-8-sig")

# S7 条件子集年度明细
s7 = t[(t["strategy"] == "S7") & (t["emo"].isin(["ice", "hot"])) & (t["trend"] == "up")]
s7_y = s7.groupby("year")["ret"].agg(["size", "mean", "median", lambda x: (x > 0).mean()])
s7_y.columns = ["n", "avg_ret", "median_ret", "win_rate"]
s7_y.to_csv(OUT / "S7_condition_yearly.csv", encoding="utf-8-sig")

# 指数基准（2021-01-04 ~ 2026-12-24）
idx = pd.read_csv(ROOT / "output" / "wudim_data" / "comprehensive_data" / "index_daily_data.csv")
idx["date"] = pd.to_datetime(idx["date"])
idx = idx[(idx["date"] >= "2021-01-04") & (idx["date"] <= "2026-12-24")]
bench = []
for code, name in [("000001", "上证指数"), ("000300", "沪深300"), ("000905", "中证500"), ("000852", "中证1000")]:
    d = idx[idx["指数代码"].astype(str).str.zfill(6) == code].sort_values("date")
    if len(d) > 2:
        total = d["close"].iloc[-1] / d["close"].iloc[0] - 1
        yr = (d["date"].iloc[-1] - d["date"].iloc[0]).days / 365.25
        bench.append(dict(code=code, name=name, start=d["close"].iloc[0], end=d["close"].iloc[-1],
                          total_return=total, ann_return=(1 + total) ** (1 / yr) - 1))
pd.DataFrame(bench).to_csv(OUT / "benchmark.csv", index=False, encoding="utf-8-sig")

pd.set_option("display.width", 220)
print("=== 条件分层（按 avg_ret 降序，前20） ===")
print(cd.sort_values("avg_ret", ascending=False).head(20).round(4).to_string(index=False))
print("\n=== S7 条件子集年度 ===")
print(s7_y.round(4).to_string())
print("\n=== 指数基准 ===")
print(pd.DataFrame(bench).round(4).to_string(index=False))
