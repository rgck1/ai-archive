#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第10策略 #*ZH01中证红利择时01 量化检验：股债比值阈值 vs 动量/反转"""
import csv
from datetime import datetime
from statistics import median, mean

EQ, BD = '515080', '161716'
rows = list(csv.DictReader(open('strategy10_events.csv', encoding='utf-8-sig')))
evs = []
for r in rows:
    evs.append({
        'd': datetime.strptime(r['date'], '%Y-%m-%d'),
        's': r['sell_code'], 'sp': float(r['sell_price']) if r['sell_price'] else None,
        'b': r['buy_code'], 'bp': float(r['buy_price']) if r['buy_price'] else None,
    })
evs = sorted(evs, key=lambda x: x['d'])
full = [e for e in evs if e['bp'] is not None]

print('=== 基本结构 ===')
print(f'调仓日期 {len(evs)} 个，完整双腿 {len(full)} 个；区间 {evs[0]["d"].date()} ~ {evs[-1]["d"].date()}')
print('全部为 100%↔0% 单标的切换:', all((e['s']==EQ and e['b']==BD) or (e['s']==BD and e['b']==EQ) for e in full))
gaps = [(evs[i+1]['d']-evs[i]['d']).days for i in range(len(evs)-1)]
print('调仓间隔: 中位 %d 天, 均值 %.1f 天, 最小 %d, 最大 %d' % (median(gaps), mean(gaps), min(gaps), max(gaps)))
print('间隔分布: <=30天 %d/%d, 31-90天 %d, 91-180天 %d, >180天 %d' % (
    sum(g<=30 for g in gaps), len(gaps), sum(31<=g<=90 for g in gaps), sum(91<=g<=180 for g in gaps), sum(g>180 for g in gaps)))
print('严格 A→B→A 交替:', all(evs[i]['b']==evs[i+1]['s'] for i in range(len(evs)-1)))

# 重建每个时点两标的已知价格（前向填充）
px = {}
last = {}
for e in evs:
    d = e['d']
    p = {}
    if e['sp']: p[e['s']] = e['sp']
    if e['bp']: p[e['b']] = e['bp']
    last.update(p)
    px[d] = dict(last)

print('\n=== 股债比值 515080/161716 与切换方向 ===')
print('日期        买入  股价   债价   股/债比   前次比值  比值变化  债持仓期股涨跌')
ratio_rows = []
prev_r = None
for i, e in enumerate(evs):
    p = px[e['d']]
    pe, pb = p.get(EQ), p.get(BD)
    r = pe/pb if pe and pb else None
    ratio_rows.append((e['d'], e['b'], pe, pb, r, prev_r))
    if r is not None: prev_r = r

for i, (d, b, pe, pb, r, pr) in enumerate(ratio_rows):
    chg = ''
    if i < len(ratio_rows)-1 and b == BD and pe and ratio_rows[i+1][2]:
        chg = '%+.2f%%' % ((ratio_rows[i+1][2]/pe-1)*100)
    print('%s  %s  %6.3f %6.3f  %s    %s    %s   %s' % (
        d.date(), b, pe or 0, pb or 0,
        ('%.4f'%r) if r else '   -   ',
        ('%.4f'%pr) if pr else '   -   ',
        ('%+.4f'%(r-pr)) if (r and pr) else '   -   ', chg))

valid = [x for x in ratio_rows if x[4] is not None]
ratio_buy_eq = [r for d,b,pe,pb,r,pr in valid if b==EQ]
ratio_sell_eq = [r for d,b,pe,pb,r,pr in valid if b==BD]
print('\n买股时股/债比: 均值 %.4f 中位 %.4f 范围 %.4f~%.4f (n=%d)' % (mean(ratio_buy_eq),median(ratio_buy_eq),min(ratio_buy_eq),max(ratio_buy_eq),len(ratio_buy_eq)))
print('卖股时股/债比: 均值 %.4f 中位 %.4f 范围 %.4f~%.4f (n=%d)' % (mean(ratio_sell_eq),median(ratio_sell_eq),min(ratio_sell_eq),max(ratio_sell_eq),len(ratio_sell_eq)))
all_r = [x[4] for x in valid]
print('全样本比值区间: %.4f ~ %.4f, 中位 %.4f' % (min(all_r),max(all_r),median(all_r)))
print('买/卖比值重叠区间: %.4f ~ %.4f' % (max(min(ratio_buy_eq), min(ratio_sell_eq)), min(max(ratio_buy_eq), max(ratio_sell_eq))))
best = (0, None)
for t in [x/10000 for x in range(int(min(all_r)*10000), int(max(all_r)*10000)+1)]:
    ok = sum(1 for d,b,pe,pb,r,pr in valid if (b==EQ and r<=t) or (b==BD and r>t))
    if ok > best[0]: best = (ok, t)
print('单一比值阈值最优判别: %d/%d = %.1f%% (阈值 %.4f, 买股<=阈值)' % (best[0], len(valid), best[0]/len(valid)*100, best[1]))

v2 = [x for x in valid if x[5] is not None]
down_buy = sum(1 for d,b,pe,pb,r,pr in v2 if b==EQ and r<pr)
up_buy = sum(1 for d,b,pe,pb,r,pr in v2 if b==EQ and r>pr)
down_sell = sum(1 for d,b,pe,pb,r,pr in v2 if b==BD and r<pr)
up_sell = sum(1 for d,b,pe,pb,r,pr in v2 if b==BD and r>pr)
print('\n比值变化方向: 买股时比值下降 %d / 上升 %d；卖股时比值下降 %d / 上升 %d' % (down_buy,up_buy,down_sell,up_sell))

print('\n=== 股自身涨跌与切换方向 ===')
eq_moves = []
for i in range(1, len(evs)):
    p0, p1 = px[evs[i-1]['d']].get(EQ), px[evs[i]['d']].get(EQ)
    if p0 and p1: eq_moves.append((evs[i]['d'], evs[i]['b'], (p1/p0-1)*100))
for d,b,m in eq_moves:
    print('  %s  买入%s  前一段股涨跌 %+.2f%%' % (d.date(), b, m))
buy_eq_after_down = sum(1 for d,b,m in eq_moves if b==EQ and m<0)
buy_eq_total = sum(1 for d,b,m in eq_moves if b==EQ)
sell_eq_after_up = sum(1 for d,b,m in eq_moves if b==BD and m>0)
sell_eq_total = sum(1 for d,b,m in eq_moves if b==BD)
print('买股前股下跌: %d/%d = %.1f%%；卖股前股上涨: %d/%d = %.1f%%' % (
    buy_eq_after_down,buy_eq_total,buy_eq_after_down/buy_eq_total*100,
    sell_eq_after_up,sell_eq_total,sell_eq_after_up/sell_eq_total*100))

print('\n=== 回合收益与净值串联 ===')
nav = 1.0
rounds = []
for i in range(len(evs)-1):
    e, n = evs[i], evs[i+1]
    if e['bp'] is None: continue
    p0, p1 = px[e['d']].get(e['b']), px[n['d']].get(e['b'])
    if not p0 or not p1: continue
    r = (p1/p0-1)*100
    hold = (n['d']-e['d']).days
    nav *= (1+r/100)
    rounds.append((e['d'].date(), n['d'].date(), e['b'], hold, r, nav))
    print('%s -> %s  持%s %3d天  %+7.2f%%  nav=%.4f' % (e['d'].date(), n['d'].date(), e['b'], hold, r, nav))
eqr = [x[4] for x in rounds if x[2]==EQ]
bdr = [x[4] for x in rounds if x[2]==BD]
print('可见区间复利串联: %+.2f%% (2021-02-23~2026-08-25，不含首尾未平仓段)' % ((nav-1)*100))
print('股回合 n=%d 胜率 %.1f%% 均值 %+.2f%% 中位 %+.2f%% 最大 %+.2f%% 最小 %+.2f%%' % (
    len(eqr), sum(x>0 for x in eqr)/len(eqr)*100, mean(eqr), median(eqr), max(eqr), min(eqr)))
print('债回合 n=%d 胜率 %.1f%% 均值 %+.2f%% 中位 %+.2f%%' % (
    len(bdr), sum(x>0 for x in bdr)/len(bdr)*100, mean(bdr), median(bdr)))
print('股持仓中位持有天数 %d，债持仓中位持有天数 %d' % (
    median([x[3] for x in rounds if x[2]==EQ]), median([x[3] for x in rounds if x[2]==BD])))
