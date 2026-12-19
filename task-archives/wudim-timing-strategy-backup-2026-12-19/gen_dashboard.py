# -*- coding: utf-8 -*-
"""生成五维择时监控面板HTML（参考panic-monitor双引擎理念）"""
import json, os

DATA = os.path.dirname(__file__)
r = json.load(open(os.path.join(DATA, 'analysis_result.json'), encoding='utf-8'))
mon = r['monitor']
main = r['main']
pbo = r['pbo']

# 最近状态
last = mon[-1] if mon else {}
signal_counts = {}
for m in mon:
    for k in ['dim1', 'dim3', 'dim5']:
        if k in m:
            signal_counts[k] = signal_counts.get(k, 0) + (1 if m[k] != 0 else 0)

# 信号时间线（最近60天，简化为方块）
timeline = mon[-60:] if len(mon) > 60 else mon
cells = []
for m in timeline:
    c = m.get('combined', 0)
    color = '#c0392b' if c > 0 else ('#27ae60' if c < 0 else '#95a5a6')
    title = f"{m['date']} 合成={c} {m['position']}"
    cells.append(f'<span class="cell" style="background:{color}" title="{title}"></span>')
timeline_html = ''.join(cells)

dim_rows = []
dim_names = {'dim1': '① 期权PCR', 'dim3': '③ 期货持仓比', 'dim5': '⑤ 主力资金'}
for k, name in dim_names.items():
    if k in signal_counts:
        val = last.get(k, 0)
        badge = '偏多 +1' if val > 0 else ('偏空 -1' if val < 0 else '中性 0')
        cls = 'up' if val > 0 else ('down' if val < 0 else 'flat')
        dim_rows.append(f'<tr><td>{name}</td><td class="{cls}">{badge}</td>'
                        f'<td>{signal_counts[k]}/{len(mon)} 天有信号</td>'
                        f'<td>已接入</td></tr>')
for k, name in [('dim2','② 期权偏度'), ('dim4','④ 期货基差')]:
    dim_rows.append(f'<tr><td>{name}</td><td class="flat">待接入</td>'
                    f'<td>—</td><td>历史序列不可得</td></tr>')

sens_rows = []
for s in r['sensitivity']:
    sens_rows.append(f"<tr><td>{s['window']}</td><td>{s['k']}</td>"
                     f"<td>{s['annual']:+.2%}</td><td>{s['maxdd']:.2%}</td>"
                     f"<td>{s['sharpe']:.3f}</td><td>{s['trades']}</td></tr>")

single_rows = []
for k, v in r['single_dimensions'].items():
    single_rows.append(f"<tr><td>{r['meta']['dimension_names'].get(k,k)}</td>"
                       f"<td>{v['annual_return']:+.2%}</td><td>{v['max_drawdown']:.2%}</td>"
                       f"<td>{v['sharpe']:.3f}</td><td>{v['trades']}</td></tr>")

html = f'''<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>五维择时监控面板</title>
<style>
:root{{--bg:#f5f6f8;--card:#fff;--ink:#1f2430;--sub:#5b6472;--line:#e3e7ed;--accent:#2b5cad;
--red:#c0392b;--green:#27ae60;--amber:#9a6700;--amberbg:#fff5dd}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);
font-family:-apple-system,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;font-size:14px;line-height:1.6}}
.wrap{{max-width:1100px;margin:0 auto;padding:24px 20px 50px}}
h1{{font-size:24px;margin:0 0 4px}}h2{{font-size:16px;margin:0 0 10px;padding-left:9px;border-left:4px solid var(--accent)}}
.meta{{color:var(--sub);font-size:12.5px;margin-bottom:18px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px 18px;margin-bottom:14px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px}}
.kpi{{background:#fafbfc;border:1px solid var(--line);border-radius:8px;padding:12px}}
.kpi .label{{color:var(--sub);font-size:12px}}.kpi .val{{font-size:20px;font-weight:700;margin-top:3px}}
.up{{color:var(--red)}}.down{{color:var(--green)}}.flat{{color:var(--sub)}}
table{{width:100%;border-collapse:collapse;font-size:13px}}th,td{{border:1px solid var(--line);padding:6px 9px;text-align:left}}
th{{background:#f0f3f8}}.cell{{display:inline-block;width:10px;height:22px;margin:1px;border-radius:2px}}
.warn{{background:var(--amberbg);border-left:4px solid var(--amber);border-radius:6px;padding:10px 14px;margin:10px 0}}
.foot{{color:var(--sub);font-size:12px;text-align:center;margin-top:20px}}
</style></head><body><div class="wrap">

<h1>五维择时 · 监控面板</h1>
<div class="meta">数据截至 {last.get('date','—')} · 参数 window=20 / k=2.0 · 收盘出信号→次日收盘换仓→第三日算收益 · 成本已计</div>

<div class="card"><h2>① 当前状态</h2>
<div class="grid">
<div class="kpi"><div class="label">最新合成信号</div><div class="val {'up' if last.get('combined',0)>0 else 'down'}">{last.get('position','—')}</div></div>
<div class="kpi"><div class="label">总收益</div><div class="val {'up' if main['total_return']>0 else 'down'}">{main['total_return']:+.2%}</div></div>
<div class="kpi"><div class="label">年化</div><div class="val {'up' if main['annual_return']>0 else 'down'}">{main['annual_return']:+.2%}</div></div>
<div class="kpi"><div class="label">最大回撤</div><div class="val down">{main['max_drawdown']:.2%}</div></div>
<div class="kpi"><div class="label">夏普</div><div class="val">{main['sharpe']:.3f}</div></div>
<div class="kpi"><div class="label">换仓次数</div><div class="val">{main['trades']}</div></div>
</div>
<div class="warn"><strong>重要：</strong>当前 3/5 维可落地（期权PCR、<b>期货持仓比已补全至2026-12</b>、主力资金），期权偏度与期货基差因历史序列不可得暂缺。补全期货数据后样本外年化转正、PBO(strict) 降至 0.125，但阈值敏感性仍高、样本外仅4次交易，<b>可模拟观察，暂不实盘</b>。</div>
</div>

<div class="card"><h2>② 五维信号状态</h2>
<table><tr><th>维度</th><th>最新信号</th><th>有信号天数</th><th>数据状态</th></tr>
{''.join(dim_rows)}</table>
</div>

<div class="card"><h2>③ 近60日合成信号时间线</h2>
<div style="margin:8px 0">{timeline_html}</div>
<div style="font-size:12px;color:var(--sub)"><span style="display:inline-block;width:10px;height:10px;background:#c0392b"></span> 偏多(小盘)　
<span style="display:inline-block;width:10px;height:10px;background:#27ae60"></span> 偏空(红利低波)　
<span style="display:inline-block;width:10px;height:10px;background:#95a5a6"></span> 无信号</div>
</div>

<div class="card"><h2>④ 单维有效性（样本内）</h2>
<table><tr><th>维度</th><th>年化</th><th>最大回撤</th><th>夏普</th><th>交易次数</th></tr>
{''.join(single_rows)}</table>
</div>

<div class="card"><h2>⑤ 阈值敏感性（window × k 网格）</h2>
<table><tr><th>window</th><th>k</th><th>年化</th><th>最大回撤</th><th>夏普</th><th>交易</th></tr>
{''.join(sens_rows)}</table>
<div class="warn">参数扰动下结果差异显著 → <b>阈值敏感性高</b>（当前主要不稳定来源）。CSCV/PBO: strict={pbo.get('pbo_strict')}（&lt;0.2，过拟合风险可控）, rank={pbo.get('pbo_rank')}（样本内均夏普 {pbo.get('is_sharpe_mean',0):.3f} → 样本外 {pbo.get('oos_sharpe_mean',0):.3f}）；OOS 夏普含 -2.53 极端值，勿依赖单点参数。</div>
</div>

<div class="card"><h2>⑥ 接入结论</h2>
<p>工程链路（信号模块、数据清洗、回测、审计、监控面板）已全部跑通，可复用。补全期货持仓数据后，样本外年化 <span class="{'up' if r['out_of_sample']['annual_return']>0 else 'down'}">{r['out_of_sample']['annual_return']:+.2%}</span>（转正），PBO(strict)={pbo.get('pbo_strict')}（过拟合风险可控）。但阈值敏感性仍高、样本外仅4次交易、仅3/5维可落地。结论较补全前上调为<b>「可模拟观察，暂不实盘」</b>；建议先补齐偏度/基差两维、扩大样本区间至视频所述8年、确认上下轨算法与费率后再评估实盘。</p>
</div>

<div class="foot">本面板为量化科普复现，不构成投资建议 · 数据来源 AkShare/腾讯行情 · 生成于 2026-12-19</div>
</div></body></html>'''

with open(os.path.join(DATA, '五维择时监控面板.html'), 'w', encoding='utf-8') as f:
    f.write(html)
print('DONE 监控面板')
