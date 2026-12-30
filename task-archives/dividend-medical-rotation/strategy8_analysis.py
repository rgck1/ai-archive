#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""红利标普医疗轮动：股债仓位结构与切换节奏检验"""
import csv
from datetime import datetime
from statistics import mean, median
from collections import Counter, defaultdict

BOND = "161716"
rows = list(csv.DictReader(open("strategy8_legs.csv", encoding="utf-8-sig")))
legs = []
for r in rows:
    legs.append({"d": datetime.strptime(r["date"], "%Y-%m-%d"), "code": r["code"],
                 "name": r["name"], "fw": float(r["from_wt"]), "tw": float(r["to_wt"]),
                 "p": float(r["price"]), "note": r["note"]})
legs.sort(key=lambda x: (x["d"], x["fw"] - x["tw"]))  # SELL(fw>tw) 在前
dates = sorted({l["d"] for l in legs})
print(f"调仓腿 {len(legs)} 条, 调仓日期 {len(dates)} 个")
print(f"区间: {dates[0].date()} ~ {dates[-1].date()} ({(dates[-1]-dates[0]).days} 天, {(dates[-1]-dates[0]).days/365.25:.2f} 年)")
print(f"年均调仓日期 {len(dates)/((dates[-1]-dates[0]).days/365.25):.2f} 次/年 (平台标注 16 次/年)")
print("标的:", sorted({(l['code'], l['name']) for l in legs}))
print("债券腿占比:", sum(1 for l in legs if l["code"] == BOND), "/", len(legs),
      f"= {sum(1 for l in legs if l['code']==BOND)/len(legs)*100:.1f}%")
print("含债券腿的调仓日期:", sum(1 for d in dates if any(l["code"]==BOND for l in legs if l["d"]==d)),
      "/", len(dates))

gaps = [(dates[i]-dates[i-1]).days for i in range(1, len(dates))]
print(f"\n调仓日期间隔: 中位 {median(gaps)} 天, 均值 {mean(gaps):.1f} 天, 最小 {min(gaps)}, 最大 {max(gaps)}")
print("  1~3天间隔占比:", sum(1 for g in gaps if g <= 3), "/", len(gaps),
      f"= {sum(1 for g in gaps if g<=3)/len(gaps)*100:.1f}%")
print("  间隔分布:", dict(sorted(Counter(gaps).items())))

# 按日期聚合债券目标权重
bond_wt = {}
for d in dates:
    dl = [l for l in legs if l["d"] == d]
    bond_wt[d] = sum(l["tw"] for l in dl if l["code"] == BOND)
print("\n债券目标权重分布（按调仓日期）:")
print(" ", dict(sorted(Counter(round(v, 2) for v in bond_wt.values()).items())))
print("  100%债日期:", sum(1 for v in bond_wt.values() if v >= 99.9),
      " 0%债日期:", sum(1 for v in bond_wt.values() if v <= 0.1),
      " 部分债日期:", sum(1 for v in bond_wt.values() if 0.1 < v < 99.9))

# 关键证据：债券价格几乎不变却反向切换
print("\n[关键检验] 相邻调仓中债券腿价格变动 vs 切换方向")
same_price_rev = 0
flips = 0
for i in range(1, len(dates)):
    d0, d1 = dates[i-1], dates[i]
    b0 = [l for l in legs if l["d"]==d0 and l["code"]==BOND]
    b1 = [l for l in legs if l["d"]==d1 and l["code"]==BOND]
    if not b0 or not b1: continue
    p0, p1 = b0[-1]["p"], b1[-1]["p"]
    w0, w1 = b0[-1]["tw"], b1[-1]["tw"]
    if (w0 >= 99.9 and w1 <= 0.1) or (w0 <= 0.1 and w1 >= 99.9):
        flips += 1
        if abs(p1 - p0) <= 0.005:
            same_price_rev += 1
            print(f"  {d0.date()} 债{w0:.0f}%@{p0:.3f} -> {d1.date()} 债{w1:.0f}%@{p1:.3f} (债价变动 {p1-p0:+.3f})")
print(f"  100%↔0% 债切换 {flips} 次, 其中债价变动≤0.005 的 {same_price_rev} 次 ({same_price_rev/flips*100:.1f}%)")

# 2023-11 高频段 161126 回合
print("\n[2023-11 高频段] 161126 标普医疗LOF ↔ 161716 招商双债LOF 回合")
h = [l for l in legs if dates[0] <= l["d"] <= datetime(2023, 12, 15)]
rounds = []
for i, l in enumerate(h):
    if l["code"] != "161126" or l["tw"] < 99.9: continue
    sell = next((s for s in h[i+1:] if s["code"]=="161126" and s["fw"]>=99.9), None)
    if sell:
        rounds.append((l["d"].date(), l["p"], sell["d"].date(), sell["p"],
                       (sell["d"]-l["d"]).days, (sell["p"]/l["p"]-1)*100))
for r in rounds:
    print(f"  {r[0]} 买 {r[1]:.3f} -> {r[2]} 卖 {r[3]:.3f} | {r[4]}天 | {r[5]:+.2f}%")
print(f"  合计 {len(rounds)} 回合, 胜率 {sum(1 for r in rounds if r[5]>0)}/{len(rounds)}, "
      f"均值 {mean(r[5] for r in rounds):+.2f}%, 持有中位 {median(r[4] for r in rounds)} 天")

# 债券价格区间
bps = [l["p"] for l in legs if l["code"]==BOND]
print(f"\n债券161716成交价区间: {min(bps):.3f} ~ {max(bps):.3f} (单调上行, 全期仅 {(max(bps)/min(bps)-1)*100:.1f}%)")
