# -*- coding: utf-8 -*-
"""把「市况分组」从全样本分位的标签，换成只用截至当日信息构造的事前状态（rolling 分位、指数距均线、回撤、宽度、动量），
重做入场/出场/择时三族的情境分析，检验 4.3 节的情境结论是否只是样本分位或均值回复的产物。"""
import numpy as np, pandas as pd
from common import OUT, load_index, perf
from panel import Panel

p = Panel("stock")
dates = p.dates
idx = load_index("sh000300")["close"].reindex(dates).ffill()

# ---------- 事前状态变量（t 日只用 t 及以前的数据） ----------
ret = idx.pct_change()
vol20 = ret.rolling(20).std() * np.sqrt(252)
vol_pct = vol20.rolling(750, min_periods=500).rank(pct=True)        # 过去 3 年内的分位
ma200 = idx.rolling(200).mean()
hh250 = idx.rolling(250).max()
dd = idx / hh250 - 1
mom120 = idx / idx.shift(120) - 1
breadth = (p.C > p.ma[120]).where(p.valid).mean(axis=1).reindex(dates)

st = pd.DataFrame(index=dates)
st["x_vol"] = np.where(vol_pct >= 0.75, "高波动(事前)", np.where(vol_pct <= 0.50, "低波动(事前)", "中波动(事前)"))
st["x_trend"] = np.where(idx > ma200, "线上(>MA200)", "线下(<MA200)")
st["x_dd"] = np.where(dd > -0.05, "浅回撤(<5%)", np.where(dd > -0.20, "中回撤(5~20%)", "深回撤(≥20%)"))
st["x_breadth"] = np.where(breadth >= 0.60, "宽度强(≥60%)", np.where(breadth <= 0.40, "宽度弱(≤40%)", "宽度中"))
st["x_mom"] = np.where(mom120 >= 0.10, "强动量(≥+10%)", np.where(mom120 <= -0.10, "弱动量(≤−10%)", "中动量"))
# 前置：状态需预热（vol_pct 需 500 日），预热期为 NaN
st.loc[vol_pct.isna() | ma200.isna() | hh250.isna() | mom120.isna() | breadth.isna(), :] = np.nan

# 各状态的样本量与「之后 250 日」等权收益（检验是否自带均值回复）
ew = (1 + p.RET.where(p.valid).mean(axis=1).fillna(0.0)).cumprod()
ew.loc[idx.index[0]] = 1.0
fwd = (ew.shift(-250) / ew - 1).reindex(dates)
dims = ["x_vol", "x_trend", "x_dd", "x_breadth", "x_mom"]
rows = []
for d in dims:
    for k, g in st[d].dropna().groupby(st[d]):
        f = fwd.reindex(g.index).dropna()
        rows.append({"维度": d, "分组": k, "天数": len(g), "天数占比": len(g) / len(st[d].dropna()),
                     "之后250日等权均值": f.mean(), "之后250日中位": f.median(), "之后250日为正占比": (f > 0).mean()})
pd.DataFrame(rows).to_csv(f"{OUT}/exante_dims.csv", index=False, encoding="utf-8-sig")
print("===== 事前状态定义与后续收益 =====")
print(pd.DataFrame(rows).assign(**{"天数占比": lambda x: (x["天数占比"] * 100).round(1),
                                   "之后250日等权均值": lambda x: (x["之后250日等权均值"] * 100).round(1),
                                   "之后250日中位": lambda x: (x["之后250日中位"] * 100).round(1),
                                   "之后250日为正占比": lambda x: (x["之后250日为正占比"] * 100).round(0)}).round(2).to_string(index=False))

# ---------- 入场族 ----------
te = pd.read_csv(f"{OUT}/trades_entry_ex.csv", parse_dates=["entry_date"])
rows = []
for d in dims:
    te[d] = te["entry_date"].map(st[d])
for code, g0 in te.groupby("规则"):
    for d in dims:
        for k, g in g0.dropna(subset=[d]).groupby(d):
            ex = g["超额"]; t = ex.mean() / ex.std(ddof=1) * np.sqrt(len(ex)) if len(ex) > 2 else np.nan
            rows.append({"规则": code, "维度": d, "分组": k, "次数": len(g), "平均收益": g["ret"].mean(),
                         "胜率": (g["ret"] > 0).mean(), "平均超额": ex.mean(), "超额t": t})
ee = pd.DataFrame(rows)
ee.to_csv(f"{OUT}/exante_entry.csv", index=False, encoding="utf-8-sig")

# ---------- 出场族 ----------
tx = pd.read_csv(f"{OUT}/trades_exit_ex.csv", parse_dates=["entry_date"])
for d in dims:
    tx[d] = tx["entry_date"].map(st[d])
rows = []
x22 = tx[tx["规则"] == "X22"]
for code, g0 in tx.groupby("规则"):
    for d in dims:
        for k, g in g0.dropna(subset=[d]).groupby(d):
            b = x22[x22[d] == k]["ret"]
            if len(b) < 20 or len(g) < 20:
                continue
            diff = g["ret"].mean() - b.mean()
            se = np.sqrt(g["ret"].var(ddof=1) / len(g) + b.var(ddof=1) / len(b))
            t = diff / se if se > 0 else np.nan
            rows.append({"规则": code, "维度": d, "分组": k, "次数": len(g), "平均收益": g["ret"].mean(),
                         "胜率": (g["ret"] > 0).mean(), "与X22差": diff, "差t": t, "X22同状态均值": b.mean()})
ex = pd.DataFrame(rows)
ex.to_csv(f"{OUT}/exante_exit.csv", index=False, encoding="utf-8-sig")

# ---------- 择时族 ----------
td = pd.read_csv(f"{OUT}/timing_daily_ret.csv", parse_dates=["date"]).set_index("date")
rows = []
for code in [c for c in td.columns if c.startswith("T")]:
    r = td[code].reindex(dates).fillna(0.0)
    for d in dims:
        for k in st[d].dropna().unique():
            m = (st[d] == k).values
            x = r[m]
            if len(x) < 60:
                continue
            rows.append({"规则": code, "维度": d, "分组": k, "天数": len(x),
                         "年化": (1 + x).prod() ** (252 / len(x)) - 1, "日胜率": (x > 0).mean()})
et = pd.DataFrame(rows)
et.to_csv(f"{OUT}/exante_timing.csv", index=False, encoding="utf-8-sig")

pd.set_option("display.width", 260); pd.set_option("display.max_rows", 300)
print("\n===== 入场：各事前状态平均超额(%)，仅列分组样本充分的 =====")
pv = ee.pivot_table(index="规则", columns=["维度", "分组"], values="平均超额") * 100
print(pv.round(2).to_string())

print("\n===== 出场：各事前状态「与X22差(%)」 =====")
pv2 = ex.pivot_table(index="规则", columns=["维度", "分组"], values="与X22差") * 100
print(pv2.round(2).to_string())

print("\n===== 择时：各事前状态年化(%) =====")
pv3 = et.pivot_table(index="规则", columns=["维度", "分组"], values="年化") * 100
print(pv3.round(1).to_string())

# ---------- 出场族：月度配对差（rule − X22），按事前状态分组（避免逐笔持有期不同造成的口径混杂） ----------
cx = pd.read_csv(f"{OUT}/curves_exit.csv", parse_dates=["date"]).set_index("date")
mret = cx.resample("ME").last().pct_change()
st_me = st.reindex(mret.index, method="ffill")
rows = []
for code in [c for c in mret.columns if c.startswith("X") and c != "X22"]:
    d0 = mret[code] - mret["X22"]
    for dim in dims:
        for k in st_me[dim].dropna().unique():
            m = (st_me[dim] == k).values
            x = d0[m].dropna()
            if len(x) < 12:
                continue
            rows.append({"规则": code, "维度": dim, "分组": k, "月数": len(x), "月均差": x.mean(),
                         "折年化差": x.mean() * 12, "t": x.mean() / x.std(ddof=1) * np.sqrt(len(x))})
em = pd.DataFrame(rows)
em.to_csv(f"{OUT}/exante_exit_monthly.csv", index=False, encoding="utf-8-sig")
print("\n===== 出场：各事前状态「月度差 vs X22」折年化(%) =====")
print((em.pivot_table(index="规则", columns=["维度", "分组"], values="折年化差") * 100).round(1).to_string())
print("\n===== 出场：各事前状态「月度差 vs X22」t 值 =====")
print(em.pivot_table(index="规则", columns=["维度", "分组"], values="t").round(1).to_string())

# ---------- 择时：月度配对差（T0x − T01），按事前状态分组 ----------
tdm = td.resample("ME").apply(lambda s: (1 + s).prod() - 1)
st_m = st.reindex(tdm.index, method="ffill")
rows = []
for code in ["T02", "T03", "T04", "T05", "T06"]:
    d0 = tdm[code] - tdm["T01"]
    for dim in dims:
        for k in st_m[dim].dropna().unique():
            m = (st_m[dim] == k).values
            x = d0[m].dropna()
            if len(x) < 12:
                continue
            rows.append({"规则": code, "维度": dim, "分组": k, "月数": len(x), "月均差": x.mean(),
                         "折年化差": x.mean() * 12, "t": x.mean() / x.std(ddof=1) * np.sqrt(len(x))})
tm = pd.DataFrame(rows)
tm.to_csv(f"{OUT}/exante_timing_monthly.csv", index=False, encoding="utf-8-sig")
print("\n===== 择时：各事前状态「月度差 vs T01」折年化(%) =====")
print((tm.pivot_table(index="规则", columns=["维度", "分组"], values="折年化差") * 100).round(1).to_string())
print("\n===== 择时：t 值 =====")
print(tm.pivot_table(index="规则", columns=["维度", "分组"], values="t").round(1).to_string())
