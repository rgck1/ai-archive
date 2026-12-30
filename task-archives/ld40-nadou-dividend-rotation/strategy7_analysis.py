#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LD40-1.0纳豆红利轮动：调仓结构与持仓回合统计"""
import csv
from datetime import datetime
from statistics import mean, median
from collections import Counter

rows = list(csv.DictReader(open("strategy7_legs.csv", encoding="utf-8-sig")))
legs = []
for r in rows:
    legs.append({"d": datetime.strptime(r["date"], "%Y-%m-%d"), "code": r["code"],
                 "name": r["name"], "act": r["action"], "p": float(r["price"]),
                 "note": r["note"]})
legs.sort(key=lambda x: (x["d"], 0 if x["act"] == "SELL" else 1))
dates = sorted({l["d"] for l in legs})
print(f"调仓腿 {len(legs)} 条, 调仓日期 {len(dates)} 个")
print(f"区间: {dates[0].date()} ~ {dates[-1].date()} ({(dates[-1]-dates[0]).days} 天, {(dates[-1]-dates[0]).days/365.25:.2f} 年)")
print(f"年均调仓日期 {len(dates)/((dates[-1]-dates[0]).days/365.25):.2f} 次/年 (平台标注 3 次/年)")
print("涉及标的:", sorted({l["code"] for l in legs}))
print("买入/卖出腿:", Counter(l["act"] for l in legs))
print("同日双腿:", [d.date() for d, n in Counter(l["d"] for l in legs).items() if n > 1])

gaps = [(dates[i]-dates[i-1]).days for i in range(1, len(dates))]
print(f"\n调仓日期间隔: 中位 {median(gaps)} 天, 均值 {mean(gaps):.1f} 天, 最小 {min(gaps)}, 最大 {max(gaps)}")

# 配对完整持仓回合：BUY(code,p) -> 同一code的下一个SELL
rounds = []
for i, l in enumerate(legs):
    if l["act"] != "BUY": continue
    sells = [s for s in legs[i+1:] if s["act"] == "SELL" and s["code"] == l["code"]]
    if not sells: continue
    s = sells[0]
    days = (s["d"] - l["d"]).days
    ret = (s["p"]/l["p"] - 1) * 100
    rounds.append((l["code"], l["name"], l["d"].date(), l["p"], s["d"].date(), s["p"], days, ret))

print(f"\n完整持仓回合: {len(rounds)} 个")
wins = sum(1 for r in rounds if r[7] > 0)
print(f"胜率: {wins}/{len(rounds)} = {wins/len(rounds)*100:.1f}%")
print(f"单回合收益: 均值 {mean(r[7] for r in rounds):+.2f}%, 中位 {median(r[7] for r in rounds):+.2f}%, "
      f"最大 {max(r[7] for r in rounds):+.2f}%, 最小 {min(r[7] for r in rounds):+.2f}%")
print(f"持有天数: 中位 {median(r[6] for r in rounds)} 天, 均值 {mean(r[6] for r in rounds):.1f} 天, "
      f"范围 {min(r[6] for r in rounds)}~{max(r[6] for r in rounds)} 天")
for r in rounds:
    print(f"  {r[0]} {r[1]}: {r[2]} 买 {r[3]:.3f} -> {r[4]} 卖 {r[5]:.3f} | {r[6]:3d}天 | {r[7]:+6.2f}%")

nav = 1.0
for r in rounds:
    nav *= r[5] / r[3]
print(f"\n可见 11 个完整回合串联累计收益: {(nav-1)*100:.2f}% (净值 {nav:.3f})")
print(f"平台 2020-11-17~2026-12-30 累计收益: 426.15% (净值 5.262)")

# 各标的回合统计
by_code = {}
for r in rounds:
    by_code.setdefault(r[0], []).append(r[7])
print("\n按标的:")
for c, rs in by_code.items():
    print(f"  {c}: {len(rs)} 回合, 均值 {mean(rs):+.2f}%, 合计 {sum(rs):+.2f}%")
