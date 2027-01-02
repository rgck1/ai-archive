# -*- coding: utf-8 -*-
"""生成报告/看板用的全部 markdown 表格，并做占位符替换输出最终报告。"""
import os, re
import numpy as np, pandas as pd
from common import OUT

T = {}


def md(df):
    cols = list(df.columns)
    lines = ["| " + " | ".join(str(c) for c in cols) + " |", "|" + "|".join(["---"] * len(cols)) + "|"]
    for _, r in df.iterrows():
        lines.append("| " + " | ".join("" if pd.isna(v) else str(v) for v in r.tolist()) + " |")
    return "\n".join(lines)


res = pd.read_csv(f"{OUT}/rule_backtest_results.csv")
pc = lambda x, n=1: (x * 100).round(n)

# ---------- 入场族 ----------
e = res[res["编号"].str.match(r"^E\d\d$") & ~res["编号"].isin(["E30", "E31", "E10", "E11"])].copy()
e = e.sort_values("编号")
te = pd.DataFrame({
    "编号": e["编号"], "规则": e["规则"], "年化%": pc(e["年化"]), "最大回撤%": pc(e["最大回撤"]),
    "夏普": e["夏普"].round(2), "卡玛": e["卡玛"].round(2), "笔数": e["次数"].astype(int),
    "胜率%": pc(e["胜率"], 0), "盈亏比": e["盈亏比"].round(2), "均笔%": pc(e["平均收益"], 2),
    "超额%": pc(e["超额"], 2), "超额t": e["超额t"].round(1)})
T["T_ENTRY"] = md(te)

tv = pd.DataFrame({
    "编号": e["编号"], "规则": e["规则"], "持60日年化%": pc(e["年化_60日"]), "移动止损10%年化": pc(e["年化_移动止损10"]),
    "K=20年化%": pc(e["年化_K20"]), "K=20回撤%": pc(e["回撤_K20"]), "K=20夏普": e["夏普_K20"].round(2)})
T["T_ENTRY_VAR"] = md(tv)

# ---------- 出场族 ----------
x = res[res["编号"].str.match(r"^X\d\d$") & (res["编号"] != "X30")].copy().sort_values("编号")
tx = pd.DataFrame({
    "编号": x["编号"], "规则": x["规则"], "年化%": pc(x["年化"]), "最大回撤%": pc(x["最大回撤"]),
    "夏普": x["夏普"].round(2), "卡玛": x["卡玛"].round(2), "胜率%": pc(x["胜率"], 0),
    "盈亏比": x["盈亏比"].round(2), "均笔%": pc(x["平均收益"], 2), "均持(天)": x["均持"].round(0).astype(int),
    "笔数": x["次数"].astype(int)})
T["T_EXIT"] = md(tx)

# ---------- 择时 + 补测 ----------
t = res[res["编号"].str.match(r"^T\d\d$")].copy().sort_values("编号")
sig_t = pd.read_csv(f"{OUT}/signif_timing.csv").set_index("编号")
tt = pd.DataFrame({
    "编号": t["编号"], "规则": t["规则"], "年化%": pc(t["年化"]), "最大回撤%": pc(t["最大回撤"]),
    "夏普": t["夏普"].round(2), "卡玛": t["卡玛"].round(2), "换仓次数": t["次数"].astype(int),
    "月均差%": [round(sig_t.loc[c, "月均差"] * 100, 2) if c in sig_t.index else np.nan for c in t["编号"]],
    "t值": [round(sig_t.loc[c, "t"], 2) if c in sig_t.index and pd.notna(sig_t.loc[c, "t"]) else np.nan for c in t["编号"]]})
T["T_TIMING"] = md(tt)

ex = pd.read_csv(f"{OUT}/res_extra.csv")
exo = ex[["编号", "规则", "标的池", "区间", "年化", "最大回撤", "夏普", "卡玛", "次数", "胜率", "盈亏比", "平均收益"]].copy()
exo["年化"] = pc(exo["年化"]); exo["最大回撤"] = pc(exo["最大回撤"]); exo["夏普"] = exo["夏普"].round(2)
exo["卡玛"] = exo["卡玛"].round(2); exo["胜率"] = pc(exo["胜率"], 0); exo["盈亏比"] = exo["盈亏比"].round(2)
exo["平均收益"] = pc(exo["平均收益"], 2); exo["次数"] = exo["次数"].astype("Int64")
exo.columns = ["编号", "规则", "标的池", "区间", "年化%", "最大回撤%", "夏普", "卡玛", "笔数", "胜率%", "盈亏比", "均笔%"]
T["T_EXTRA"] = md(exo)

# ---------- 十分组复核 ----------
dm = pd.read_csv(f"{OUT}/check_monthly_deciles.csv")
dm["月均净收益"] = pc(dm["月均净收益"], 2); dm["年化"] = pc(dm["年化"]); dm["胜率"] = pc(dm["胜率"], 0); dm["月收益t"] = dm["月收益t"].round(2)
dm = dm[["排序窗口", "组", "月数", "月均净收益", "年化", "胜率", "月收益t"]].rename(
    columns={"月均净收益": "月均净收益%", "年化": "年化%", "胜率": "胜率%"})
T["T_DECILE"] = md(dm)

# ---------- 组合层 ----------
pr = pd.read_csv(f"{OUT}/port_results.csv")
pr["年化或均值"] = pc(pr["年化或均值"]); pr["最大回撤"] = pc(pr["最大回撤"]); pr["夏普"] = pr["夏普"].round(2)
pr = pr.rename(columns={"年化或均值": "年化或均值%", "最大回撤": "最大回撤%", "补充": "补充说明"})


def sel(codes, cols=("编号", "规则", "标的池", "区间", "方案", "年化或均值%", "最大回撤%", "夏普", "补充说明")):
    return pr[pr["编号"].isin(codes)][list(cols)].copy()


T["T_DIV"] = md(sel(["P01", "P02", "P02b"]))
rb = sel(["P03"])
rb = rb[rb["方案"].str.contains("60/40|永久|四资产")]
T["T_RB"] = md(rb)
T["T_DCA"] = md(sel(["P04"]))
T["T_ADDPOS"] = md(sel(["P05", "P06", "P07", "P08", "P09", "P10"]))
T["T_PATH"] = md(sel(["P12", "P13", "P14", "P15", "P16", "P17", "P18", "P19", "P20", "P21"]))
T["T_CHASE"] = md(sel(["P22", "P23", "P24"]))
T["T_MONTH"] = md(sel(["P25"]))
T["T_PE"] = md(sel(["P26", "P27"]))

# ---------- 显著性 ----------
se = pd.read_csv(f"{OUT}/signif_exit.csv")
s1 = se[se["口径"] == "月度超额 vs 等权全样本"].copy()
s2 = se[se["口径"] == "月度差 vs X22(不止损)"].copy()
sg = s1[["编号", "折年化超额", "t"]].rename(columns={"折年化超额": "折年化差 vs 等权%", "t": "t(vs 等权)"})
sg = sg.merge(s2[["编号", "折年化超额", "t"]].rename(columns={"折年化超额": "折年化差 vs X22%", "t": "t(vs X22)"}),
              on="编号", how="left")
sg["折年化差 vs 等权%"] = (sg["折年化差 vs 等权%"] * 100).round(1)
sg["折年化差 vs X22%"] = (sg["折年化差 vs X22%"] * 100).round(1)
sg["t(vs 等权)"] = sg["t(vs 等权)"].round(2)
sg["t(vs X22)"] = sg["t(vs X22)"].round(2)
sg = sg.drop(columns=["t(vs X22)"]).assign(**{"t(vs X22)": s2.set_index("编号")["t"].reindex(sg["编号"]).round(2).values})
T["T_SIGNIF"] = md(sg)

# ---------- 市况分组 ----------
re_ = pd.read_csv(f"{OUT}/regime_entry.csv")
rx = pd.read_csv(f"{OUT}/regime_exit.csv")
rt = pd.read_csv(f"{OUT}/regime_timing.csv")
dims = [("市况", "熊市"), ("市况", "牛市"), ("市况", "震荡"), ("波动", "高波动"), ("趋势", "趋势"),
        ("反转", "反转"), ("急跌", "急跌(20日≤-8%)"), ("急涨", "急涨(20日≥+8%)")]


def pivot(df, val, codes, order):
    rows = []
    for c in codes:
        d = {"编号": c}
        for dm_, g in dims:
            sub = df[(df["规则"] == c) & (df["维度"] == dm_) & (df["分组"] == g)]
            d[f"{dm_[:2] if dm_ in ('波动', '趋势', '反转') else dm_}{'·' + g[:4] if dm_ not in ('市况',) else g}"] = (
                round(sub[val].iloc[0] * 100, 2) if len(sub) else np.nan)
        rows.append(d)
    if not rows:
        return pd.DataFrame()
    out = pd.DataFrame(rows)
    return out


ec = list(e["编号"])
xc = ["X01", "X03", "X07", "X08", "X09", "X12", "X13", "X15", "X16", "X19", "X20", "X21", "X22", "X25", "X26", "X27"]
pe_ = pivot(re_, "平均超额", ec, None)
pe_.columns = ["编号", "市况·熊市", "市况·牛市", "市况·震荡", "波动·高波动", "趋势·趋势", "反转·反转", "急跌·急跌", "急涨·急涨"]
T["T_REG_ENTRY"] = md(pe_)

re2 = pivot(re_, "平均收益", ec, None)
re2.columns = ["编号", "市况·熊市", "市况·牛市", "市况·震荡", "波动·高波动", "趋势·趋势", "反转·反转", "急跌·急跌", "急涨·急涨"]
T["T_REG_ENTRY_RET"] = md(re2)

p3 = pivot(rx, "平均收益", xc, None)
p3.columns = ["编号", "市况·熊市", "市况·牛市", "市况·震荡", "波动·高波动", "趋势·趋势", "反转·反转", "急跌·急跌", "急涨·急涨"]
T["T_REG_EXIT"] = md(p3)

t3 = pivot(rt, "年化", ["T01", "T02", "T03", "T04", "T05", "T06"], None)
t3.columns = ["编号", "市况·熊市", "市况·牛市", "市况·震荡", "波动·高波动", "趋势·趋势", "反转·反转", "急跌·急跌", "急涨·急涨"]
T["T_REG_TIMING"] = md(t3)


# ---------- 新增：入场月频显著性 + FDR ----------
se2 = pd.read_csv(f"{OUT}/signif_entry.csv")
sa = pd.read_csv(f"{OUT}/signif_all.csv")
qmap = sa[sa["族"] == "入场"].set_index("编号")["q_BH"]
T["T_SIGNIF_ENTRY"] = md(pd.DataFrame({
    "编号": se2["编号"], "均笔超额%": (se2["月均超额"] * 100).round(2), "折年化差%": (se2["折年化差"] * 100).round(1),
    "月频t": se2["t"].round(2), "p": se2["p"].round(4), "FDR q": se2["编号"].map(qmap).round(4),
    "月数": se2["月数"], "笔数": se2["交易笔数"]}))

# ---------- 新增：可成交性审计 ----------
au = pd.read_csv(f"{OUT}/tradable_audit_entry.csv")
T["T_TRADABLE_ENTRY"] = md(pd.DataFrame({
    "编号": au["编号"], "笔数": au["笔数"], "买不到%": (au["买不到占比"] * 100).round(2),
    "买不到者均笔%": (au["买不到交易均笔"] * 100).round(1), "其余均笔%": (au["其余交易均笔"] * 100).round(2),
    "剔除后均笔变化pp": (au["剔除后均笔变化"] * 100).round(2), "卖不出笔数": au["卖不出笔数"]}))
ea = pd.read_csv(f"{OUT}/res_exit.csv").set_index("编号")
eb = pd.read_csv(f"{OUT}/res_exit_tradable.csv").set_index("编号")
T["T_TRADABLE_EXIT"] = md(pd.DataFrame({
    "编号": ea.index, "规则": ea["规则"].values,
    "基准年化%": (ea["年化"].values * 100).round(1), "可成交年化%": (eb["年化"].reindex(ea.index).values * 100).round(1),
    "年化差pp": ((eb["年化"].reindex(ea.index).values - ea["年化"].values) * 100).round(2),
    "基准回撤%": (ea["最大回撤"].values * 100).round(1), "可成交回撤%": (eb["最大回撤"].reindex(ea.index).values * 100).round(1),
    "笔数变化": (eb["次数"].reindex(ea.index).values - ea["次数"].values).astype(int)}))

# ---------- 新增：分段稳健 ----------
rb = pd.read_csv(f"{OUT}/robust_split.csv")
rbe = rb[rb["族"] == "入场"].copy(); rbx = rb[rb["族"] == "出场"].copy()
T["T_ROBUST_ENTRY"] = md(pd.DataFrame({
    "编号": rbe["编号"], "全期%": (rbe["全期"] * 100).round(2), "前段2010-17%": (rbe["前段2010-17"] * 100).round(2),
    "后段2018-26%": (rbe["后段2018-26"] * 100).round(2), "后段t": rbe["后半段t"].round(1),
    "剔除强势年%": (rbe["剔除强势年"] * 100).round(2), "负超额年数": rbe["年度为负年数"].astype(int).astype(str) + "/" + rbe["年数"].astype(int).astype(str)}))
T["T_ROBUST_EXIT"] = md(pd.DataFrame({
    "编号": rbx["编号"], "全期均笔%": (rbx["全期"] * 100).round(2), "前段%": (rbx["前段2010-17"] * 100).round(2),
    "后段%": (rbx["后段2018-26"] * 100).round(2), "剔除2014/20/25%": (rbx["剔除强势年"] * 100).round(2),
    "负收益年数": rbx["年度为负年数"].astype(int).astype(str) + "/" + rbx["年数"].astype(int).astype(str)}))

# ---------- 新增：事前状态 ----------
ed = pd.read_csv(f"{OUT}/exante_dims.csv")
nm = {"x_vol": "波动(3年滚动分位)", "x_trend": "指数vsMA200", "x_dd": "距250日高回撤", "x_breadth": "个股宽度(>MA120占比)", "x_mom": "120日动量"}
T["T_EXANTE_DEF"] = md(pd.DataFrame({
    "维度": ed["维度"].map(nm), "状态": ed["分组"], "天数": ed["天数"], "占比%": (ed["天数占比"] * 100).round(1),
    "之后250日等权均值%": (ed["之后250日等权均值"] * 100).round(1), "中位%": (ed["之后250日中位"] * 100).round(1),
    "为正占比%": (ed["之后250日为正占比"] * 100).round(0)}))

_ORD = {"波动": 0, "趋势": 1, "回撤": 2, "宽度": 3, "动量": 4}


def _ord(cols):
    return sorted(cols, key=lambda c: (_ORD.get(c.split("·")[0], 9), c))


ee = pd.read_csv(f"{OUT}/exante_entry.csv")
pve = ee.pivot_table(index="规则", columns=["维度", "分组"], values="平均超额") * 100
pve = pve.reindex(sorted(ee["规则"].unique()))
pve.columns = [f"{ {'x_vol': '波动', 'x_trend': '趋势', 'x_mom': '动量', 'x_breadth': '宽度', 'x_dd': '回撤'}[d] }·{g}" for d, g in pve.columns]
pve = pve[_ord(list(pve.columns))]
T["T_EXANTE_ENTRY"] = md(pve.reset_index().rename(columns={"规则": "编号"}).round(2))

ex = pd.read_csv(f"{OUT}/exante_exit_monthly.csv")
p = ex.pivot_table(index="规则", columns=["维度", "分组"], values="折年化差") * 100
p.columns = [f"{ {'x_vol': '波动', 'x_trend': '趋势', 'x_mom': '动量', 'x_breadth': '宽度', 'x_dd': '回撤'}[d] }·{g}" for d, g in p.columns]
p = p[_ord(list(p.columns))]
T["T_EXANTE_EXIT"] = md(p.reset_index().round(1))

et = pd.read_csv(f"{OUT}/exante_timing.csv")
pt = et.pivot_table(index="规则", columns=["维度", "分组"], values="年化") * 100
pt.columns = [f"{ {'x_vol': '波动', 'x_trend': '趋势', 'x_mom': '动量', 'x_breadth': '宽度', 'x_dd': '回撤'}[d] }·{g}" for d, g in pt.columns]
pt = pt[_ord(list(pt.columns))]
T["T_EXANTE_TIMING"] = md(pt.reindex(["T01", "T02", "T03", "T04", "T05", "T06"]).reset_index().round(1))

# ---------- 规则清单（按动作类型分组） ----------
cat = pd.read_csv(f"{OUT}/规则清单.csv")
groups = []
for k, g in cat.groupby("动作类型", sort=False):
    gg = g[["编号", "规则", "出处/来源", "可量化", "结果编号"]].copy()
    gg.loc[gg["可量化"] != "否", "量化定义/检验方式"] = g.loc[g["可量化"] != "否", "量化定义/检验方式"]
    gg["量化定义/检验方式"] = g["量化定义/检验方式"].fillna("")
    gg["不可量化原因"] = g["不可量化原因"].fillna("")
    groups.append(f"### {k}（{len(g)} 条）\n\n" + md(gg[["编号", "规则", "出处/来源", "可量化", "量化定义/检验方式", "不可量化原因", "结果编号"]]))
T["T_CATALOG"] = "\n\n".join(groups)

if __name__ == "__main__":
    tp = f"{os.path.dirname(os.path.abspath(__file__))}/report_template.md"
    if os.path.exists(tp):
        s = open(tp, encoding="utf-8").read()
        for k, v in T.items():
            s = s.replace("{{" + k + "}}", v)
        left = re.findall(r"\{\{[A-Z_]+\}\}", s)
        print("未替换占位符:", set(left))
        outmd = f"{os.path.dirname(os.path.abspath(__file__))}/交易准则验证报告_2027-01-01.md"
        open(outmd, "w", encoding="utf-8").write(s)
        print("报告已写入", outmd, len(s), "字符")
    else:
        with open(f"{OUT}/table_dump.md", "w", encoding="utf-8") as f:
            for k, v in T.items():
                f.write(f"\n\n## {k}\n\n{v}\n")
        print("已写 table_dump.md")
