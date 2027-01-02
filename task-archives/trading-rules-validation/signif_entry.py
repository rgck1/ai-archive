# -*- coding: utf-8 -*-
"""入场族显著性：把逐笔超额按「入场月份」聚合为月序列再算 t（避免同月重叠持仓导致的独立同分布假设失真），
并对全部规则做 Benjamini-Hochberg FDR 多重检验校正。输出 signif_entry.csv / signif_all.csv。"""
import math
import numpy as np, pandas as pd
from common import OUT


def _betacf(a, b, x):
    MAXIT, EPS, FPMIN = 200, 3e-14, 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c = 1.0; d = 1.0 - qab * x / qap
    if abs(d) < FPMIN: d = FPMIN
    d = 1.0 / d; h = d
    for m in range(1, MAXIT + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < FPMIN: d = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN: c = FPMIN
        d = 1.0 / d; h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < FPMIN: d = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN: c = FPMIN
        d = 1.0 / d; de = d * c; h *= de
        if abs(de - 1.0) < EPS:
            break
    return h


def _betai(a, b, x):
    if x <= 0: return 0.0
    if x >= 1: return 1.0
    bt = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1.0 - x))
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def t_sf2(t, df):
    """双侧 t 检验 p 值（不依赖 scipy）。"""
    if not np.isfinite(t) or df <= 0: return np.nan
    return _betai(df / 2.0, 0.5, df / (df + t * t))


def bh_fdr(p):
    p = np.asarray(p, float)
    n = len(p)
    order = np.argsort(p)
    q = np.empty(n)
    prev = 1.0
    for rank in range(n - 1, -1, -1):
        i = order[rank]
        prev = min(prev, p[i] * n / (rank + 1))
        q[i] = prev
    return q


te = pd.read_csv(f"{OUT}/trades_entry_ex.csv", parse_dates=["entry_date"])
te["ym"] = te["entry_date"].dt.to_period("M")

rows = []
for code, g in te.groupby("规则"):
    m = g.groupby("ym")["超额"].mean()          # 每月「当月新开交易」的平均超额
    n = len(m)
    t = m.mean() / m.std(ddof=1) * np.sqrt(n) if n > 2 else np.nan
    p = t_sf2(t, n - 1)
    rows.append({"编号": code, "口径": "入场族：月均逐笔超额(vs 等权)", "月均超额": m.mean(), "折年化差": m.mean() * 12,
                 "t": t, "p": p, "月数": n, "交易笔数": len(g)})
se = pd.DataFrame(rows).sort_values("编号")
se.to_csv(f"{OUT}/signif_entry.csv", index=False, encoding="utf-8-sig")

# ---------- 合并三类检验做 FDR ----------
rows = []
for _, r in se.iterrows():
    rows.append({"族": "入场", "编号": r["编号"], "口径": r["口径"], "t": r["t"], "p": r["p"], "月数": r["月数"]})
sx = pd.read_csv(f"{OUT}/signif_exit.csv")
for _, r in sx.iterrows():
    if r["口径"] == "月度差 vs X22(不止损)":
        rows.append({"族": "出场", "编号": r["编号"], "口径": "月度差 vs X22", "t": r["t"], "p": np.nan, "月数": r["月数"]})
st = pd.read_csv(f"{OUT}/signif_timing.csv")
for _, r in st.iterrows():
    if r["编号"] != "T01":
        rows.append({"族": "择时", "编号": r["编号"], "口径": "月度差 vs T01买入持有", "t": r["t"], "p": np.nan, "月数": r["月数"]})
sa = pd.DataFrame(rows)
sa["p"] = [r if np.isfinite(r) else math.erfc(abs(t) / math.sqrt(2.0)) if np.isfinite(t) else np.nan for r, t in zip(sa["p"], sa["t"])]
sa["p"] = sa["p"].clip(0, 1)
sa["q_BH"] = bh_fdr(sa["p"].values)
sa.to_csv(f"{OUT}/signif_all.csv", index=False, encoding="utf-8-sig")

pd.set_option("display.width", 200)
print(se.round(4).to_string(index=False))
print("\nFDR 校正后 q<0.05 的检验数：%d / %d" % ((sa["q_BH"] < 0.05).sum(), len(sa)))
print(sa.sort_values("t").round(4).to_string(index=False))
