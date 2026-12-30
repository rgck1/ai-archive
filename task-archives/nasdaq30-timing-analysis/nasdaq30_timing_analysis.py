#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""纳指择时3.0（高收益）—— 调仓腿量化分析"""

import csv
from datetime import datetime
from collections import Counter

CSV = r"D:\新建文件夹\2026-12-28-00-35-15\nasdaq30_timing_legs.csv"
with open(CSV, encoding="utf-8-sig") as f:
    rows = list(csv.DictReader(f))
for r in rows:
    r["dt"] = datetime.strptime(r["日期"], "%Y-%m-%d")
    r["price"] = float(r["成交价"]) if r["成交价"] else None
rows.sort(key=lambda r: r["dt"])

print("=== 可见调仓腿统计 ===")
print("总腿数:", len(rows), Counter(r["方向"] for r in rows))
print("时间范围:", rows[0]["日期"], "~", rows[-1]["日期"])
print("价格完整:", sum(1 for r in rows if r["price"] is not None))

# 配对相邻合法 buy->sell 回合（要求方向严格交替）
trades = []
i = 0
while i < len(rows) - 1:
    if rows[i]["方向"] == "买入" and rows[i+1]["方向"] == "卖出" and rows[i]["price"] and rows[i+1]["price"]:
        b, s = rows[i], rows[i+1]
        trades.append({
            "buy": b["日期"], "buy_p": b["price"],
            "sell": s["日期"], "sell_p": s["price"],
            "days": (s["dt"] - b["dt"]).days,
            "ret": (s["price"] / b["price"] - 1) * 100,
        })
        i += 2
    else:
        i += 1

print("\n=== 完整持仓回合（相邻买入→卖出）===")
print(f"回合数: {len(trades)}")
rets = [t["ret"] for t in trades]
days = [t["days"] for t in trades]
wins = sum(1 for x in rets if x > 0)
print(f"胜率: {wins}/{len(trades)} = {wins/len(trades)*100:.1f}%")
print(f"单回合收益: 均值 {sum(rets)/len(rets):+.2f}%, 中位 {sorted(rets)[len(rets)//2]:+.2f}%, 最大 {max(rets):+.2f}%, 最小 {min(rets):+.2f}%")
print(f"持仓天数: 均值 {sum(days)/len(days):.2f} 天, 中位 {sorted(days)[len(days)//2]} 天, 最小 {min(days)} 天, 最大 {max(days)} 天")
print(f"天数分布: {dict(sorted(Counter(days).items()))}")
print(f"累计单利收益(不复利): {sum(rets):+.2f}%, 复利累乘: {(1+sum([0]) if False else __import__('math').prod(1+x/100 for x in rets)-1)*100:+.2f}%")

# 空仓期涨跌（上一卖出 -> 下一买入）
cash_moves = []
for i in range(len(rows)-1):
    if rows[i]["方向"] == "卖出" and rows[i+1]["方向"] == "买入" and rows[i]["price"] and rows[i+1]["price"]:
        cash_moves.append((rows[i]["日期"], rows[i+1]["日期"], (rows[i+1]["price"]/rows[i]["price"]-1)*100, (rows[i+1]["dt"]-rows[i]["dt"]).days))
print("\n=== 空仓期价格变化（检验是否『逢跌买、逢涨卖』）===")
cm = [x[2] for x in cash_moves]
print(f"空仓段数: {len(cm)}, 空仓期下跌占比: {sum(1 for x in cm if x<0)/len(cm)*100:.1f}%, 均值 {sum(cm)/len(cm):+.2f}%, 中位 {sorted(cm)[len(cm)//2]:+.2f}%")
print(f"空仓天数: 均值 {sum(x[3] for x in cash_moves)/len(cash_moves):.1f} 天, 中位 {sorted(x[3] for x in cash_moves)[len(cash_moves)//2]} 天")
print("空仓期跌幅最大的5段:")
for x in sorted(cash_moves, key=lambda z: z[2])[:5]:
    print(f"  {x[0]} -> {x[1]}: {x[2]:+.2f}% ({x[3]} 天)")
print("持仓期盈利最大的5个回合:")
for t in sorted(trades, key=lambda z: -z["ret"])[:5]:
    print(f"  {t['buy']} {t['buy_p']} -> {t['sell']} {t['sell_p']}: {t['ret']:+.2f}% ({t['days']} 天)")

# 按年份统计可见腿数
print("\n=== 可见腿按年份分布（样本非连续，仅反映截图覆盖）===")
print(dict(sorted(Counter(r["日期"][:4] for r in rows).items())))
