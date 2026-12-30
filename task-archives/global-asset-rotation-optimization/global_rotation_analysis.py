#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""简单高效全球资产轮动优化版 —— 调仓记录量化分析"""

import csv
from collections import Counter, defaultdict
from datetime import datetime

CSV = r"D:\新建文件夹\2026-12-28-00-35-15\global_rotation_events.csv"
BOND = "161716"

with open(CSV, encoding="utf-8-sig") as f:
    rows = list(csv.DictReader(f))

for r in rows:
    r["dt"] = datetime.strptime(r["日期"], "%Y-%m-%d")

rows_asc = sorted(rows, key=lambda r: r["dt"])
complete = [r for r in rows_asc if r["买入成交价"]]

print("=== 基本统计 ===")
print(f"总事件数: {len(rows_asc)} (完整 {len(complete)}, 推断 {len(rows_asc)-len(complete)})")
print(f"时间跨度: {rows_asc[0]['日期']} ~ {rows_asc[-1]['日期']} = {(rows_asc[-1]['dt']-rows_asc[0]['dt']).days} 天")
intervals = [(rows_asc[i]["dt"] - rows_asc[i-1]["dt"]).days for i in range(1, len(rows_asc))]
intervals_sorted = sorted(intervals)
print(f"相邻调仓间隔: 均值 {sum(intervals)/len(intervals):.2f} 天, 中位数 {intervals_sorted[len(intervals_sorted)//2]} 天, 最小 {min(intervals)} 天, 最大 {max(intervals)} 天")
print(f"年化调仓频率(按407天): {len(rows_asc)/((rows_asc[-1]['dt']-rows_asc[0]['dt']).days/365):.1f} 次/年")

print("\n=== 涉及债券LOF(161716)的比例 ===")
inv_bond = [r for r in rows_asc if r["卖出代码"] == BOND or r["买入代码"] == BOND]
print(f"涉及161716: {len(inv_bond)}/{len(rows_asc)} = {len(inv_bond)/len(rows_asc)*100:.1f}%")
sell_bond = [r for r in rows_asc if r["卖出代码"] == BOND]
buy_bond = [r for r in rows_asc if r["买入代码"] == BOND]
print(f"卖出161716(离开债基/进入风险资产): {len(sell_bond)} 次")
print(f"买入161716(回到债基/避险): {len(buy_bond)} 次")
both_risk = [r for r in rows_asc if r["卖出代码"] != BOND and r["买入代码"] != BOND]
print(f"风险资产直接切换(不含债基): {len(both_risk)} 次")
for r in both_risk:
    print(f"  {r['日期']}: {r['卖出名称']} -> {r['买入名称']}")

print("\n=== 标的出现频次 ===")
names = {}
for r in rows_asc:
    names[r["卖出代码"]] = r["卖出名称"]
    names[r["买入代码"]] = r["买入名称"]
sell_c, buy_c = Counter(r["卖出代码"] for r in rows_asc), Counter(r["买入代码"] for r in rows_asc)
for code in sorted(names, key=lambda c: -(sell_c[c]+buy_c[c])):
    print(f"  {code} {names[code]}: 卖出 {sell_c[code]:2d}, 买入 {buy_c[code]:2d}, 合计 {sell_c[code]+buy_c[code]:2d}")

print("\n=== 反转(隔次立即切回上一标的)统计 ===")
# 事件 e[i]: A->B; 事件 e[i+1]: B->A  => 持仓 B 仅维持一个间隔
rev = 0
for i in range(len(rows_asc)-1):
    if rows_asc[i]["买入代码"] == rows_asc[i+1]["卖出代码"] and rows_asc[i]["卖出代码"] == rows_asc[i+1]["买入代码"]:
        rev += 1
print(f"立即反转次数: {rev}/{len(rows_asc)-1} = {rev/(len(rows_asc)-1)*100:.1f}%")

print("\n=== 单次持仓周期统计(按完整事件配对) ===")
holds = defaultdict(list)
trade_ret = []
for i in range(len(complete)-1):
    buy_ev, sell_ev = complete[i], complete[i+1]
    code = buy_ev["买入代码"]
    days = (sell_ev["dt"] - buy_ev["dt"]).days
    holds[code].append(days)
    if code == sell_ev["卖出代码"]:
        ret = (float(sell_ev["卖出成交价"]) / float(buy_ev["买入成交价"]) - 1) * 100
        trade_ret.append((code, names[code], buy_ev["日期"], sell_ev["日期"], days, ret))
all_days = [d for v in holds.values() for d in v]
all_days_s = sorted(all_days)
print(f"持仓段数: {len(all_days)}, 均值 {sum(all_days)/len(all_days):.2f} 天, 中位数 {all_days_s[len(all_days_s)//2]} 天, 最小 {min(all_days)} 天, 最大 {max(all_days)} 天")
for code, ds in sorted(holds.items(), key=lambda kv: -len(kv[1])):
    print(f"  {code} {names[code]}: {len(ds)} 段, 均值 {sum(ds)/len(ds):.1f} 天, 中位 {sorted(ds)[len(ds)//2]} 天")

print("\n=== 完整回合价格收益(未复权，仅近似) ===")
if trade_ret:
    wins = sum(1 for t in trade_ret if t[5] > 0)
    print(f"回合数 {len(trade_ret)}, 盈利 {wins} ({wins/len(trade_ret)*100:.1f}%), 平均 {sum(t[5] for t in trade_ret)/len(trade_ret):.2f}%, 中位 {sorted(t[5] for t in trade_ret)[len(trade_ret)//2]:.2f}%")
    by_code = defaultdict(list)
    for t in trade_ret:
        by_code[t[0]].append(t[5])
    for code, rs in sorted(by_code.items(), key=lambda kv: -len(kv[1])):
        print(f"  {code} {names[code]}: {len(rs)} 回合, 胜率 {sum(1 for x in rs if x>0)/len(rs)*100:.0f}%, 均值 {sum(rs)/len(rs):+.2f}%")

print("\n=== 转移矩阵(卖出 -> 买入) ===")
trans = defaultdict(Counter)
for r in rows_asc:
    trans[r["卖出代码"]][r["买入代码"]] += 1
for src, cnt in sorted(trans.items(), key=lambda kv: -sum(kv[1].values())):
    parts = [f"{names[dst]}:{n}" for dst, n in cnt.most_common()]
    print(f"  {names[src]}({src}) -> " + ", ".join(parts))
