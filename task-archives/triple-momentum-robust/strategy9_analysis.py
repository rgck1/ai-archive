# -*- coding: utf-8 -*-
"""第9策略「三重动量稳健」调仓结构与股债相除假设检验"""
import csv
from collections import defaultdict, Counter
from datetime import datetime
import statistics as st

RISK = {'513100', '518880'}
BOND = {'511090', '161119'}
NAME = {'513100': '纳指ETF国泰', '518880': '黄金ETF华安',
        '511090': '30年国债ETF鹏扬', '161119': '易方达新综债LOF'}

rows = list(csv.DictReader(open('strategy9_legs.csv', encoding='utf-8-sig')))
bydate = defaultdict(list)
for r in rows:
    bydate[r['date']].append(r)
dates = sorted(bydate)
print('腿数:', len(rows), '调仓日期数:', len(dates),
      '区间:', dates[0], '~', dates[-1])
print('各日期腿数分布:', dict(Counter(len(bydate[d]) for d in dates)))

# 重建每次调仓后的目标仓位
port = {}
port_after = {}
for d in dates:
    legs = bydate[d]
    for r in legs:
        code = r['code']
        wb = float(r['w_before']) if r['w_before'] else 0
        wa = float(r['w_after']) if r['w_after'] else 0
        # 校验卖腿与调仓前持仓一致
        if r['side'] == 'sell' and code in port and abs(port[code] - wb) > 0.2:
            print('  警告: 权重不连续', d, code, port[code], wb)
        port[code] = wa
    # 归一化（利润漂移导致合计略偏离100）
    tot = sum(port.values())
    port_after[d] = {k: v / tot * 100 for k, v in port.items() if v > 0.01}

print('\n=== 调仓后组合结构 ===')
struct = Counter()
bond_w = []
risk_w = []
for d in dates:
    p = port_after[d]
    bw = sum(v for k, v in p.items() if k in BOND)
    rw = sum(v for k, v in p.items() if k in RISK)
    bond_w.append(bw); risk_w.append(rw)
    n = len(p)
    struct[n] += 1
    print(f"{d}  n={n}  " + '  '.join(f"{NAME[k]}:{v:.1f}%" for k, v in sorted(p.items()))
          + f"  | 债{bw:.1f}% 风险{rw:.1f}%")

print('\n持仓标的数分布:', dict(struct))
print('债券总权重档位(四舍五入到5%):', dict(Counter(round(x/5)*5 for x in bond_w)))
print('债券权重 均值%.1f%% 中位%.1f%% 最小%.1f%% 最大%.1f%%'
      % (st.mean(bond_w), st.median(bond_w), min(bond_w), max(bond_w)))

# 债券配对比率：若股债比值连续映射，债券权重应随股债相对价格平滑变化
# 检验：50/50 档位下债券腿切换(511090<->161119)与风险腿切换的独立性
print('\n=== 同日风险腿与债券腿联动 ===')
bond_switch = risk_switch = both = neither = 0
for i in range(1, len(dates)):
    p0, p1 = port_after[dates[i-1]], port_after[dates[i]]
    b0 = set(p0) & BOND; b1 = set(p1) & BOND
    r0 = set(p0) & RISK; r1 = set(p1) & RISK
    bs = b0 != b1; rs = r0 != r1
    if bs and rs: both += 1
    elif bs: bond_switch += 1
    elif rs: risk_switch += 1
    else: neither += 1
print(f'仅债券腿切换 {bond_switch}, 仅风险腿切换 {risk_switch}, 两者同时切换 {both}, 仅权重微调 {neither}')

# 切换间隔
gaps = [(datetime.strptime(dates[i], '%Y-%m-%d') - datetime.strptime(dates[i-1], '%Y-%m-%d')).days
        for i in range(1, len(dates))]
print('\n调仓间隔: 均值%.1f天 中位%.1f天 最小%d 最大%d; <=15天 %d/%d=%.1f%%'
      % (st.mean(gaps), st.median(gaps), min(gaps), max(gaps),
         sum(g<=15 for g in gaps), len(gaps), sum(g<=15 for g in gaps)/len(gaps)*100))

# 股债切换间隔（债券总权重 crosses 50% 或 0/100）
sb_dates = [dates[0]] + [dates[i] for i in range(1, len(dates))
                         if abs(bond_w[i] - bond_w[i-1]) > 20]
sb_gaps = [(datetime.strptime(sb_dates[i], '%Y-%m-%d') - datetime.strptime(sb_dates[i-1], '%Y-%m-%d')).days
           for i in range(1, len(sb_dates))]
print('股债大比例切换次数:', len(sb_gaps), '间隔中位%.1f天 均值%.1f天'
      % (st.median(sb_gaps), st.mean(sb_gaps)))

# 债券价格变动敏感度：100%<->0%股债切换时债券价格变动
print('\n=== 股债大切换时债券/风险资产价格变动 ===')
px = defaultdict(dict)
for r in rows:
    if r['price']:
        px[r['date']][r['code']] = float(r['price'])
for d in sb_dates[1:]:
    i = dates.index(d)
    prev = dates[i-1]
    # 上一持仓的债券与风险价格 vs 本日对应价格
    old_b = [k for k in port_after[prev] if k in BOND]
    new_b = [k for k in port_after[d] if k in BOND]
    old_r = [k for k in port_after[prev] if k in RISK]
    new_r = [k for k in port_after[d] if k in RISK]
    def chg(codes_a, codes_b):
        # 取同代码两日价格变化
        out = []
        for c in set(codes_a) & set(codes_b):
            if c in px.get(prev, {}) and c in px.get(d, {}):
                out.append(f"{c}:{(px[d][c]/px[prev][c]-1)*100:+.2f}%")
        return ','.join(out) or '-'
    print(f"{prev}->{d} 债{bond_w[i-1]:.0f}%->{bond_w[i]:.0f}%  债券价变[{chg(old_b,new_b)}] 风险价变[{chg(old_r,new_r)}]")

# 按腿统计买卖价格与隐含持有收益（同标的连续买->卖）
print('\n=== 同标的持仓回合（按可见买卖价）===')
rounds = []
for code in sorted(NAME):
    seq = [(r['date'], float(r['price']), r['side']) for r in rows
           if r['code'] == code and r['price']]
    seq.sort()
    entry = None
    for d, p, side in seq:
        if side == 'buy' and entry is None:
            entry = (d, p)
        elif side == 'sell' and entry is not None:
            ret = (p / entry[1] - 1) * 100
            days = (datetime.strptime(d, '%Y-%m-%d') - datetime.strptime(entry[0], '%Y-%m-%d')).days
            rounds.append((code, entry[0], d, days, ret))
            entry = None
for code, d0, d1, days, ret in sorted(rounds, key=lambda x: x[1]):
    print(f"  {NAME[code]:<12} {d0}->{d1}  {days:>3}天  {ret:+7.2f}%")
print('回合数=%d 胜率=%.1f%% 均值%+.2f%% 中位%+.2f%%'
      % (len(rounds), sum(1 for x in rounds if x[4]>0)/len(rounds)*100,
         st.mean(x[4] for x in rounds), st.median(x[4] for x in rounds)))
for code in sorted(NAME):
    rs = [x[4] for x in rounds if x[0]==code]
    if rs:
        print(f'  {NAME[code]}: {len(rs)}次 胜率{sum(1 for x in rs if x>0)/len(rs)*100:.1f}% 均值{st.mean(rs):+.2f}%')
