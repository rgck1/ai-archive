# -*- coding: utf-8 -*-
"""把组合层/仓位层（P 系列）研究结果汇总为 out/port_results.csv（供规则清单/报告/看板引用）。"""
import numpy as np, pandas as pd
from common import OUT, perf, regime_table
from panel import Panel

rows = []


def add(code, name, cat, univ, period, scheme, ann, dd, sharpe, other):
    rows.append({"编号": code, "规则": name, "类别": cat, "标的池": univ, "区间": period, "方案": scheme,
                 "年化或均值": ann, "最大回撤": dd, "夏普": sharpe, "补充": other})


# ---- P01 分散只数 ----
d = pd.read_csv(f"{OUT}/port_diversify.csv")
for _, r in d.iterrows():
    add("P01", "不要把鸡蛋放在一个篮子里：随机等权持有N只股票1年", "分散·组合", "356只主板样本股", "2010-2026(逐年抽样)",
        f"N={int(r['分散只数'])}", r["平均年收益"], r["平均年内最大回撤"], np.nan,
        f"中位{r['中位年收益']*100:.1f}%;5%分位{r['收益5%分位']*100:.1f}%;亏损概率{r['亏损概率']*100:.1f}%;最差{r['最差回撤']*100:.1f}%;标准差{r['收益标准差']*100:.1f}%")

# ---- P02 等权全样本 ----
p = Panel("stock")
ew = (1 + p.RET.where(p.valid).mean(axis=1).fillna(0.0)).cumprod()
m = perf(ew.values)
add("P02", "等权买入全部样本股（分散的极端形式）", "分散·组合", "356只主板样本股", "2010-2026",
    "日再平衡", m["年化"], m["最大回撤"], m["夏普"], f"卡玛{m['卡玛']:.2f};累计{m['累计']*100:.0f}%")
pa = pd.read_csv(f"{OUT}/port_equal_all.csv")
ann_cum = (1 + pa["等权年收益"]).prod() ** (1 / len(pa)) - 1
add("P02b", "等权买入全部样本股（年度再平衡）", "分散·组合", "356只主板样本股", "2010-2026", "年再平衡",
    ann_cum, (1 + pa["等权年收益"]).cumprod().div((1 + pa["等权年收益"]).cumprod().cummax()).min() - 1, np.nan,
    f"年度收益标准差{pa['等权年收益'].std()*100:.1f}%")

# ---- P03 再平衡 ----
rb = pd.read_csv(f"{OUT}/port_rebalance.csv")
for _, r in rb.iterrows():
    add("P03", "资产配置+再平衡（再平衡 vs 买入持有）", "分散·组合", "510300/511010/518880/510500/510880", "2014-2026",
        f"{r['组合']}-{r['策略']}", r["年化"], r["最大回撤"], r["夏普"],
        f"年化波动{r['年化波动']*100:.1f}%;卡玛{r['卡玛']:.2f};年均换手{r['年均换手']:.2f}倍")

# ---- P04 定投 ----
for f, mon in [("port_dca36.csv", 36), ("port_dca60.csv", 60)]:
    dd = pd.read_csv(f"{OUT}/{f}")
    add("P04", "定投 vs 一次性投入", "加仓/减仓", "510300", "2012-05~2026-12滚动窗口", f"定投{mon}个月IRR",
        dd["r_dca"].mean(), np.nan, np.nan,
        f"中位{dd['r_dca'].median()*100:.1f}%;定投IRR高于一次性占比{(dd['r_dca']>dd['r_lump']).mean()*100:.1f}%;窗口数{len(dd)}")
    add("P04", "定投 vs 一次性投入", "加仓/减仓", "510300", "2012-05~2026-12滚动窗口", f"一次性{mon}个月IRR",
        dd["r_lump"].mean(), np.nan, np.nan, f"中位{dd['r_lump'].median()*100:.1f}%")

# ---- P05-P10 加仓/减仓 ----
ap = pd.read_csv(f"{OUT}/port_addpos.csv")
names = {"one": "P05 一次性买入(基准)", "avgdown": "P06 跌10%补仓1/3(最多3份)", "martin": "P07 马丁加倍补仓(1/7→2/7→4/7)",
         "pyramid": "P08 涨10%加仓1/3", "third": "P09 3个月分3批建仓", "stagger": "P10 第0/21/42交易日分3批建仓"}
reg = regime_table()
reg.index = pd.to_datetime(reg.index)
reg_at = reg["label"]
for mode, nm in names.items():
    sub = ap[ap["mode"] == mode].copy()
    win = None
    if mode != "one":
        one = ap[ap["mode"] == "one"].set_index("start")["ret"]
        win = (sub.set_index("start")["ret"] > one.reindex(sub["start"]).values).mean()
    add(nm.split()[0], nm.split(" ", 1)[1], "加仓/减仓", "510300", "2012-05~2026-12滚动36月窗口", "全样本",
        sub["ret"].mean(), sub["dd"].mean(), np.nan,
        f"正收益占比{(sub['ret']>0).mean()*100:.1f}%;跑赢一次性占比{('-' if win is None else f'{win*100:.1f}%')};窗口数{len(sub)}")
    sub["lab"] = pd.to_datetime(sub["start"]).map(reg_at)
    lab = sub.groupby("lab")["ret"].mean()
    rows[-1]["补充"] += "；起始市况:熊{:.1f}%/牛{:.1f}%/震{:.1f}%".format(
        lab.get("熊市", np.nan) * 100, lab.get("牛市", np.nan) * 100, lab.get("震荡", np.nan) * 100)

# ---- P11 路径管理（单标的510300） ----
path = pd.read_csv(f"{OUT}/port_path.csv")
pm = {0: "P12 买入持有", 1: "P13 1.5倍杠杆(融资6%)", 2: "P14 2.0倍杠杆(融资6%)", 3: "P15 波动率目标15%",
      4: "P16 回撤10%减半仓", 5: "P17 MA20择时", 6: "P18 MA60择时", 7: "P19 MA120择时",
      8: "P20 MA200择时", 9: "P21 MA200+2%缓冲"}
for i, r in path.iterrows():
    nm = pm[i]
    pos = "—" if pd.isna(r["平均仓位"]) else f"{r['平均仓位']*100:.0f}%"
    add(nm.split()[0], nm.split(" ", 1)[1], "仓位·择时·空仓", "510300", "2013-2026", "单标的",
        r["年化"], r["最大回撤"], r["夏普"], f"卡玛{r['卡玛']:.2f};平均仓位{pos}")

# ---- P22 日度追涨杀跌 ----
ch = pd.read_csv(f"{OUT}/port_chase_daily.csv")
nm = {"追涨(买昨日涨幅前10%)": "P22 日度追涨：买昨日涨幅前10%", "杀跌(买昨日涨幅前10%的反向:买昨日跌幅前10%)": "P23 日度杀跌：买昨日跌幅前10%",
      "等权全样本(日再平衡)": "P24 等权全样本(基准)"}
for _, r in ch.iterrows():
    code = nm[r["策略"]].split()[0]
    add(code, nm[r["策略"]].split(" ", 1)[1], "交易频率·纪律", "356只主板样本股", "2010-2026", "日度调仓",
        r["年化"], r["最大回撤"], r["夏普"], f"毛年化{r['毛年化']*100:.1f}%（未扣费）")

# ---- P25 月初效应 ----
mt = pd.read_csv(f"{OUT}/port_monthturn.csv", index_col=0).iloc[:, 0]
add("P25", "月初买入/月初效应", "交易频率·纪律", "沪深300", "2010-2026", "每月前3个交易日",
    mt.get("月初前3日_折年化", np.nan), np.nan, np.nan,
    f"月均{mt.get('月初前3日_月均收益',np.nan)*100:.2f}%;月胜率{mt.get('月初前3日_月胜率',np.nan)*100:.1f}%;其余交易日 月均{mt.get('其余交易日_月均收益',np.nan)*100:.2f}%/胜率{mt.get('其余交易日_月胜率',np.nan)*100:.1f}%")

# ---- P26 估值分组 ----
pe = pd.read_csv(f"{OUT}/port_pe.csv")
for _, r in pe.iterrows():
    add("P26", "低估值买入/高估值回避（月度分组）", "买入·低吸", "2234只A股", "2019-12~2026-11", r["策略"],
        r["年化"], r["最大回撤"], np.nan, f"月胜率{r['月胜率']*100:.0f}%;月均{r['月均收益']*100:.2f}%;月数{int(r['月数'])}")

# ---- P27 估值择时 ----
pt = pd.read_csv(f"{OUT}/port_pe_timing.csv", index_col=0).iloc[:, 0]
add("P27", "估值择时：市场PE中位数不高时持有", "仓位·择时·空仓", "510300", "2020-2026", "PE中位数3年滚动分位<70%",
    pt.get("年化", np.nan), pt.get("最大回撤", np.nan), pt.get("夏普", np.nan), f"卡玛{pt.get('卡玛',np.nan):.2f}")

out = pd.DataFrame(rows)
out.to_csv(f"{OUT}/port_results.csv", index=False, encoding="utf-8-sig")
pd.set_option("display.width", 320); pd.set_option("display.max_colwidth", 80); pd.set_option("display.max_rows", 200)
print(out.round(4).to_string(index=False))
