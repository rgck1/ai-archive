#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""四策略回测：主结果 + 参数敏感性 + 分区间 + 成本敏感性，输出 CSV/JSON 供报告使用"""
import json
import warnings
import numpy as np
import pandas as pd
from pathlib import Path
import backtest_engine as be

warnings.filterwarnings("ignore")
OUT = Path(__file__).parent
CODES = ["510300", "510500", "159915", "513100", "518880", "512890", "511010", "511260"]

px = be.load_prices(CODES)
print("样本区间:", px.index[0].date(), "~", px.index[-1].date(), "交易日", len(px))

MAIN = {
    "XQuant全球轮动": lambda: be.strat_xquant(px, 20, "W", True, "return_vol", 1),
    "红利低波+纳指哑铃(8:2)": lambda: be.strat_dumbbell(px, 0.8, 0.2, "M"),
    "四维轮动(月度再平衡)": lambda: be.strat_four_dim(px, mode="monthly"),
    "四维轮动(偏离5%再平衡)": lambda: be.strat_four_dim(px, mode="threshold", threshold=0.05),
    "浙商多资产轮动": lambda: be.strat_zheshang(px, 20, "M", 1, ("510300", "510500", "159915", "512890"), 0.5, 0.375, 0.125),
    "基准:沪深300持有": lambda: be.targets_from_weights(px, [(px.index[0], {"510300": 1.0})]),
    "基准:60/40股债": lambda: be.strat_four_dim(px, w={"510300": 0.6, "511260": 0.4}, mode="monthly"),
    "基准:纳指100持有": lambda: be.targets_from_weights(px, [(px.index[0], {"513100": 1.0})]),
}

res = {}
for k, fn in MAIN.items():
    T = fn()
    nav, w, to = be.simulate(px, T)
    res[k] = dict(nav=nav, w=w, to=to)

# ---------- 1. 主指标 ----------
rows = []
for k, v in res.items():
    m = be.metrics(v["nav"])
    m["策略"] = k
    m["调仓次数"] = int((v["to"] > 0).sum())
    m["年化换手率"] = v["to"].sum() / m["年数"]
    rows.append(m)
summ = pd.DataFrame(rows).set_index("策略")
summ.to_csv(OUT / "四策略回测_指标汇总.csv", encoding="utf-8-sig")
print("\n== 主指标 ==")
print(summ[["累计收益", "年化收益", "年化波动", "最大回撤", "夏普", "Calmar", "年度胜率", "年数", "调仓次数", "年化换手率"]].round(4).to_string())

# ---------- 2. 净值曲线 ----------
navdf = pd.DataFrame({k: v["nav"] for k, v in res.items()})
navdf.index.name = "date"
navdf.to_csv(OUT / "四策略回测_净值曲线.csv", encoding="utf-8-sig")

# ---------- 3. 年度收益 ----------
ann = be.annual_table({k: v["nav"] for k, v in res.items()})
ann.to_csv(OUT / "四策略回测_年度收益.csv", encoding="utf-8-sig")
print("\n== 年度收益 ==")
print((ann * 100).round(1).to_string())

# ---------- 4. 分区间 ----------
segs = {"2019-01~2021-12": ("2019-01-01", "2021-12-31"),
        "2022-01~2024-12": ("2022-01-01", "2024-12-31"),
        "2025-01~2026-12": ("2025-01-01", "2026-12-31")}
seg_rows = {}
for name, (a, b) in segs.items():
    r = {}
    for k, v in res.items():
        s = v["nav"].loc[a:b]
        if len(s) < 30:
            continue
        m = be.metrics(s / s.iloc[0])
        r[k] = dict(年化=m["年化收益"], 回撤=m["最大回撤"], 夏普=m["夏普"])
    seg_rows[name] = r
with open(OUT / "四策略回测_分区间.json", "w", encoding="utf-8") as f:
    json.dump(seg_rows, f, ensure_ascii=False, indent=1)
print("\n== 分区间年化/回撤 ==")
for name, r in seg_rows.items():
    print(name, {k: (round(x["年化"] * 100, 1), round(x["回撤"] * 100, 1)) for k, x in r.items()})

# ---------- 5. 基础资产表现 ----------
asset_rows = []
for c in ["510300", "510500", "159915", "513100", "518880", "512890", "511260", "511010"]:
    s = px[c]
    m = be.metrics(s / s.iloc[0], rf=0.02)
    asset_rows.append(dict(代码=c, 名称=be.NAME[c], 年化=m["年化收益"], 波动=m["年化波动"], 最大回撤=m["最大回撤"], 夏普=m["夏普"]))
assets = pd.DataFrame(asset_rows).set_index(["代码", "名称"])
assets.to_csv(OUT / "四策略回测_基础资产.csv", encoding="utf-8-sig")
print("\n== 基础资产 ==")
print(assets.round(3).to_string())

# ---------- 6. 成本敏感性（主策略） ----------
cost_rows = []
for k in ["XQuant全球轮动", "红利低波+纳指哑铃(8:2)", "四维轮动(月度再平衡)", "浙商多资产轮动"]:
    for sc in [0.0, 1.0, 2.0, 4.0]:
        T = MAIN[k]()
        nav, _, _ = be.simulate(px, T, fee_scale=sc)
        m = be.metrics(nav)
        cost_rows.append(dict(策略=k, 成本倍数=sc, 年化=m["年化收益"], 最大回撤=m["最大回撤"], 夏普=m["夏普"]))
costdf = pd.DataFrame(cost_rows)
costdf.to_csv(OUT / "四策略回测_成本敏感性.csv", index=False, encoding="utf-8-sig")
print("\n== 成本敏感性(年化) ==")
print(costdf.pivot(index="策略", columns="成本倍数", values="年化").round(4).to_string())

# ---------- 7. XQuant 参数网格 ----------
grid = []
for lb in [5, 10, 20, 40, 60]:
    for reb in ["D", "W", "M"]:
        for mode in ["return_vol", "return"]:
            for nc in [True, False]:
                T = be.strat_xquant(px, lb, reb, nc, mode, 1)
                nav, _, _ = be.simulate(px, T)
                m = be.metrics(nav)
                grid.append(dict(lookback=lb, 调仓=reb, 指标=mode, 转负切债=nc,
                                 年化=m["年化收益"], 回撤=m["最大回撤"], 夏普=m["夏普"], 累计=m["累计收益"]))
griddf = pd.DataFrame(grid)
griddf.to_csv(OUT / "四策略回测_XQuant参数网格.csv", index=False, encoding="utf-8-sig")
print("\n== XQuant 参数网格 TOP8(按夏普) ==")
print(griddf.sort_values("夏普", ascending=False).head(8).round(3).to_string())
print("最差3:")
print(griddf.sort_values("夏普").head(3).round(3).to_string())
print("合计参数组合:", len(griddf))

# ---------- 8. 哑铃参数网格 ----------
grid2 = []
for wd in [0.5, 0.6, 0.7, 0.8, 0.9]:
    for reb, thr in [("M", None), ("Q", None), ("W", None), ("M", 0.05), ("M", 0.03)]:
        T = be.strat_dumbbell(px, wd, 1 - wd, reb, thr)
        nav, _, _ = be.simulate(px, T)
        m = be.metrics(nav)
        grid2.append(dict(红利权重=wd, 调仓=(f"{reb}阈值{thr}" if thr else reb), 年化=m["年化收益"], 回撤=m["最大回撤"], 夏普=m["夏普"], 累计=m["累计收益"]))
grid2df = pd.DataFrame(grid2)
grid2df.to_csv(OUT / "四策略回测_哑铃参数网格.csv", index=False, encoding="utf-8-sig")
print("\n== 哑铃参数网格 ==")
print(grid2df.round(3).to_string())

# ---------- 9. 浙商参数/结构敏感性 ----------
zs = []
# 含轮动 vs 不含轮动（风险腿固定沪深300）
for topn in [1, 2]:
    for lb in [20, 60]:
        T = be.strat_zheshang(px, lb, "M", topn, ("510300", "510500", "159915", "512890"), 0.5, 0.375, 0.125)
        nav, _, _ = be.simulate(px, T)
        m = be.metrics(nav)
        zs.append(dict(版本=f"轮动top{topn}/回看{lb}", 年化=m["年化收益"], 回撤=m["最大回撤"], 夏普=m["夏普"]))
# 风险腿不轮动：固定 50% 沪深300
T = be.strat_four_dim(px, w={"510300": 0.5, "513100": 0.375, "518880": 0.125}, mode="monthly")
nav, _, _ = be.simulate(px, T)
m = be.metrics(nav)
zs.append(dict(版本="不轮动(50%沪深300)", 年化=m["年化收益"], 回撤=m["最大回撤"], 夏普=m["夏普"]))
# 风险腿固定 50% 红利低波
T = be.strat_four_dim(px, w={"512890": 0.5, "513100": 0.375, "518880": 0.125}, mode="monthly")
nav, _, _ = be.simulate(px, T)
m = be.metrics(nav)
zs.append(dict(版本="不轮动(50%红利低波)", 年化=m["年化收益"], 回撤=m["最大回撤"], 夏普=m["夏普"]))
zsdf = pd.DataFrame(zs)
zsdf.to_csv(OUT / "四策略回测_浙商敏感性.csv", index=False, encoding="utf-8-sig")
print("\n== 浙商结构敏感性 ==")
print(zsdf.round(3).to_string())

# ---------- 10. 四维结构敏感性 ----------
fd = []
for thr in [0.03, 0.05, 0.08]:
    T = be.strat_four_dim(px, mode="threshold", threshold=thr)
    nav, _, _ = be.simulate(px, T)
    m = be.metrics(nav)
    fd.append(dict(版本=f"阈值{thr}", 年化=m["年化收益"], 回撤=m["最大回撤"], 夏普=m["夏普"]))
for reb in ["M", "Q"]:
    T = be.strat_four_dim(px, mode="monthly", rebal=reb)
    nav, _, _ = be.simulate(px, T)
    m = be.metrics(nav)
    fd.append(dict(版本=f"定期{reb}", 年化=m["年化收益"], 回撤=m["最大回撤"], 夏普=m["夏普"]))
# 债券腿换成5年国债
for bond in ["511010"]:
    T = be.strat_four_dim(px, w={bond: 0.55, "512890": 0.15, "513100": 0.15, "518880": 0.15}, mode="monthly")
    nav, _, _ = be.simulate(px, T)
    m = be.metrics(nav)
    fd.append(dict(版本=f"债券腿{bond}", 年化=m["年化收益"], 回撤=m["最大回撤"], 夏普=m["夏普"]))
# 无债纯风险资产对比
T = be.strat_four_dim(px, w={"512890": 0.34, "513100": 0.33, "518880": 0.33}, mode="monthly")
nav, _, _ = be.simulate(px, T)
m = be.metrics(nav)
fd.append(dict(版本="去掉债券(三等分)", 年化=m["年化收益"], 回撤=m["最大回撤"], 夏普=m["夏普"]))
fddf = pd.DataFrame(fd)
fddf.to_csv(OUT / "四策略回测_四维敏感性.csv", index=False, encoding="utf-8-sig")
print("\n== 四维结构敏感性 ==")
print(fddf.round(3).to_string())

# 额外：各策略近1年/今年表现
extra = {}
for k, v in res.items():
    s = v["nav"]
    extra[k] = {
        "近3月": s.iloc[-1] / s.iloc[-63] - 1,
        "近1年": s.iloc[-1] / s.iloc[-243] - 1,
        "今年以来": s.iloc[-1] / s.loc[s.index.year == s.index[-1].year - 1].iloc[-1] - 1,
    }
print("\n== 近期 ==")
print((pd.DataFrame(extra).T * 100).round(1).to_string())
json.dump({k: {kk: float(vv) for kk, vv in v.items()} for k, v in extra.items()},
          open(OUT / "四策略回测_近期.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("\nDONE")
