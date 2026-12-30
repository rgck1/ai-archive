#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SP0001-3.0国泰商品：调仓结构、持有周期与切换收益统计"""
import csv
from datetime import datetime
from statistics import median, mean

CSV = "strategy6_events.csv"
COMM = "160216"
BOND = "161716"

with open(CSV, "r", encoding="utf-8-sig") as f:
    rows = list(csv.DictReader(f))

# 按日期升序
evs = []
for r in rows:
    d = datetime.strptime(r["date"], "%Y-%m-%d")
    evs.append({
        "date": d, "sell": r["sell_code"], "sp": r["sell_price"],
        "buy": r["buy_code"], "bp": r["buy_price"], "note": r["note"]
    })
evs.sort(key=lambda x: x["date"])
print(f"完整双腿调仓事件: {len(evs)}")
print(f"区间: {evs[0]['date'].date()} ~ {evs[-1]['date'].date()}")
span_days = (evs[-1]["date"] - evs[0]["date"]).days
print(f"跨度: {span_days} 天 ({span_days/365.25:.2f} 年), 年均调仓 {len(evs)/(span_days/365.25):.1f} 次/年")

print("\n[1] 结构检验")
print("  全部为 100%↔0% 双腿切换:", all(e["sell"] != e["buy"] for e in evs))
print("  涉及 160216 的比例:", sum(1 for e in evs if COMM in (e["sell"], e["buy"])) / len(evs))
print("  涉及 161716 的比例:", sum(1 for e in evs if BOND in (e["sell"], e["buy"])) / len(evs))
print("  其他标的:", sorted({c for e in evs for c in (e["sell"], e["buy"])} - {COMM, BOND}))

gaps = [(evs[i]["date"] - evs[i-1]["date"]).days for i in range(1, len(evs))]
print(f"\n[2] 调仓间隔: 中位 {median(gaps)} 天, 均值 {mean(gaps):.1f} 天, 最小 {min(gaps)}, 最大 {max(gaps)}")
from collections import Counter
print("  间隔分布:", dict(sorted(Counter(gaps).items())))
# 方向反转 A→B→A
rev = sum(1 for i in range(1, len(evs)) if evs[i]["buy"] == evs[i-1]["sell"])
print(f"  隔次立即反转 (A→B→A): {rev}/{len(evs)-1} = {rev/(len(evs)-1)*100:.1f}%")

print("\n[3] 完整持仓回合（买价→下一事件卖价，含跨页缺失剔除）")
rounds = {"160216": [], "161716": []}
for i in range(len(evs)-1):
    e, nxt = evs[i], evs[i+1]
    held = e["buy"]
    if not e["bp"] or not nxt["sp"] or nxt["sell"] != held:
        continue
    days = (nxt["date"] - e["date"]).days
    ret = (float(nxt["sp"]) / float(e["bp"]) - 1) * 100
    rounds[held].append((e["date"].date(), nxt["date"].date(), days, ret,
                         float(e["bp"]), float(nxt["sp"])))
for k, lst in rounds.items():
    if not lst: continue
    wins = sum(1 for x in lst if x[3] > 0)
    print(f"  {k}: {len(lst)} 回合, 胜率 {wins/len(lst)*100:.1f}%, 均值 {mean(x[3] for x in lst):+.2f}%, "
          f"中位 {median(x[3] for x in lst):+.2f}%, 最大 {max(x[3] for x in lst):+.2f}%, "
          f"最小 {min(x[3] for x in lst):+.2f}%, 持有中位 {median(x[2] for x in lst)} 天")
    for x in lst:
        print(f"    {x[0]} 买 {x[4]:.3f} -> {x[1]} 卖 {x[5]:.3f} | {x[2]:3d}天 | {x[3]:+6.2f}%")

# 累计复利（按完整回合串联，缺失段跳过）
nav = 1.0
for i in range(len(evs)-1):
    e, nxt = evs[i], evs[i+1]
    if e["bp"] and nxt["sp"] and nxt["sell"] == e["buy"]:
        nav *= float(nxt["sp"]) / float(e["bp"])
print(f"\n[4] 可见完整回合串联累计收益（不含缺失段、不含费用）: {(nav-1)*100:.2f}%")

print("\n[5] 价格区间")
for code in (COMM, BOND):
    ps = [float(e[k]) for e in evs for k in ("sp","bp") if e[k] and e[("sell" if k=="sp" else "buy")]==code]
    print(f"  {code}: {min(ps):.3f} ~ {max(ps):.3f}, 首末 {ps[0]:.3f} -> {ps[-1]:.3f}")
