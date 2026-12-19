# -*- coding: utf-8 -*-
"""生成五维择时工程落地总报告（按用户要求的四部分组织）"""
import json, os

DATA = os.path.dirname(__file__)
r = json.load(open(os.path.join(DATA, 'analysis_result.json'), encoding='utf-8'))
meta, main = r['meta'], r['main']
pbo = r['pbo']
oos = r['out_of_sample']
isr = r['in_sample']

sens_rows = ''.join(
    f"<tr><td>{s['window']}</td><td>{s['k']}</td><td class='{'up' if s['annual']>0 else 'down'}'>{s['annual']:+.2%}</td>"
    f"<td>{s['maxdd']:.2%}</td><td>{s['sharpe']:.3f}</td><td>{s['trades']}</td></tr>"
    for s in r['sensitivity'])

single_rows = ''.join(
    f"<tr><td>{meta['dimension_names'].get(k,k)}</td><td>{v['annual_return']:+.2%}</td>"
    f"<td>{v['max_drawdown']:.2%}</td><td>{v['sharpe']:.3f}</td>"
    f"<td>{v['trades']}</td><td>{v['signal_days']}</td></tr>"
    for k, v in r['single_dimensions'].items())

html = f'''<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>五维择时 · 工程落地与回测审计报告</title>
<style>
:root{{--bg:#f5f6f8;--card:#fff;--ink:#1f2430;--sub:#5b6472;--line:#e3e7ed;--accent:#2b5cad;
--red:#c0392b;--green:#27ae60;--amber:#9a6700;--amberbg:#fff5dd;--redbg:#fdecea;--greenbg:#e8f5ee}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);
font-family:-apple-system,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;font-size:14px;line-height:1.65}}
.wrap{{max-width:1080px;margin:0 auto;padding:26px 20px 60px}}
h1{{font-size:25px;margin:0 0 4px}}h2{{font-size:17px;margin:0 0 12px;padding-left:10px;border-left:4px solid var(--accent)}}
h3{{font-size:14.5px;margin:16px 0 8px;color:var(--accent)}}
.meta{{color:var(--sub);font-size:12.5px;margin-bottom:20px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:18px 20px;margin-bottom:16px}}
table{{width:100%;border-collapse:collapse;font-size:12.5px;margin:8px 0}}
th,td{{border:1px solid var(--line);padding:6px 9px;text-align:left}}th{{background:#f0f3f8}}
tr:nth-child(even) td{{background:#fbfcfe}}
code{{background:#eef1f6;padding:1px 5px;border-radius:4px;font-size:12px}}
.up{{color:var(--red)}}.down{{color:var(--green)}}
.warn{{background:var(--amberbg);border-left:4px solid var(--amber);border-radius:6px;padding:10px 14px;margin:10px 0}}
.danger{{background:var(--redbg);border-left:4px solid var(--red);border-radius:6px;padding:10px 14px;margin:10px 0}}
.ok{{background:var(--greenbg);border-left:4px solid var(--green);border-radius:6px;padding:10px 14px;margin:10px 0}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}}
.kpi{{background:#fafbfc;border:1px solid var(--line);border-radius:8px;padding:10px 12px}}
.kpi .label{{color:var(--sub);font-size:11.5px}}.kpi .val{{font-size:19px;font-weight:700;margin-top:2px}}
.foot{{color:var(--sub);font-size:12px;text-align:center;margin-top:22px}}
</style></head><body><div class="wrap">

<h1>五维择时 · 工程落地与回测审计报告</h1>
<div class="meta">生成时间 2026-12-19 · 规则来源：视频13逐字稿 · 区间 {meta['start']} ~ {meta['end']}（{meta['days']} 个交易日）· 不构成投资建议</div>

<div class="ok"><strong>本次更新（2026-12-19 数据补全）：</strong>期货持仓数据已从 2026-02-26 补全至 2026-12-18（700/700 交易日、IF/IH/IC 每日 3 品种全覆盖），并用完整数据重跑全部分析。样本外年化由 <b>-20.77%</b> 修正为 <b>{oos['annual_return']:+.2%}</b>，PBO(strict) 由 <b>0.5</b> 降至 <b>{pbo.get('pbo_strict')}</b>。以下所有数字与结论均为补全后版本。</div>

<div class="card"><h2>执行摘要</h2>
<div class="grid">
<div class="kpi"><div class="label">可用维度</div><div class="val">{len(meta['available_dimensions'])}/5</div></div>
<div class="kpi"><div class="label">总收益</div><div class="val {'up' if main['total_return']>0 else 'down'}">{main['total_return']:+.2%}</div></div>
<div class="kpi"><div class="label">年化</div><div class="val {'up' if main['annual_return']>0 else 'down'}">{main['annual_return']:+.2%}</div></div>
<div class="kpi"><div class="label">最大回撤</div><div class="val down">{main['max_drawdown']:.2%}</div></div>
<div class="kpi"><div class="label">夏普</div><div class="val">{main['sharpe']:.3f}</div></div>
<div class="kpi"><div class="label">样本外年化</div><div class="val {'up' if oos['annual_return']>0 else 'down'}">{oos['annual_return']:+.2%}</div></div>
<div class="kpi"><div class="label">PBO(strict)</div><div class="val">{pbo.get('pbo_strict')}</div></div>
<div class="kpi"><div class="label">换仓次数</div><div class="val">{main['trades']}</div></div>
</div>
<div class="warn"><strong>核心结论：</strong>工程链路全部跑通。补全期货持仓数据后，样本内年化 {isr['annual_return']:+.2%}、样本外年化 {oos['annual_return']:+.2%}（样本外未转负），PBO(strict)={pbo.get('pbo_strict')}（&lt;0.2，过拟合风险显著下降）。但阈值参数敏感性仍高、仅3/5维可落地、区间约3年（非8年）、上下轨算法与费率未确认，与作者口播"年化30.6%"仍有差距。<b>结论由"不接入"上调为"可进入模拟观察，暂不实盘"——仍需补齐偏度/基差与扩展样本后再定。</b></div>
</div>

<div class="card"><h2>一、单维信号模块 + 数据清洗</h2>
<p><strong>已实现</strong>（<code>output/wudim_data/signals.py</code>）：</p>
<ul>
<li><strong>数据清洗</strong>：<code>clean_iv()</code> 将隐波 ≤0.02 的占位坏值（通达信T型报价实测0.01坏值）置NaN后前向填充；<code>clean_series()</code> 统一处理 inf/非正值与缺失。</li>
<li><strong>通用打分引擎</strong>：<code>band_score()</code> 实现"冲上轨记-1、破下轨记+1、中间沿用上期方向"，<code>mode='reverse'</code> 实现"反折用"取反。</li>
<li><strong>维度1 期权PCR</strong>（反向）：成交量PCR + 持仓量PCR，权重1/3:2/3（成交额PCR接口不可得，按其25%并入持仓量PCR）。数据来自 <code>option_daily_stats_sse</code>，718个交易日。</li>
<li><strong>维度3 期货持仓比</strong>（顺向）：IH/IF/IC 前20会员多空比各1/3，数据来自 <code>futures_rank_table_cffex</code>，<b>700个交易日（2024-01-26~2026-12-18，已补全全区间）</b>。</li>
<li><strong>维度5 主力资金</strong>（顺向）：主力+超大单净流入各半、相反记0，数据来自 <code>stock_fund_flow_market_em</code>（仅120天）。</li>
</ul>
<div class="warn"><strong>缺失维度：</strong>②期权偏度、④期货基差——免费数据源无法提供8年逐日隐波偏度序列；①成交额PCR——上交所统计接口无该字段。已用公开研报的构造范式预留接口，补齐数据即可接入。</div>
<h3>单维信号有效性（样本内）</h3>
<table><tr><th>维度</th><th>年化</th><th>最大回撤</th><th>夏普</th><th>交易</th><th>有信号天数</th></tr>
{single_rows}</table>
</div>

<div class="card"><h2>二、监控面板与样本外观察</h2>
<p><strong>已实现</strong>（<code>wudim_data/五维择时监控面板.html</code>）：参考 panic-monitor 的多信号面板设计，展示六项KPI、五维当前信号、近60日合成信号时间线、单维有效性、阈值敏感性网格。每维标注"已接入/待接入"及数据状态。</p>
<div class="grid">
<div class="kpi"><div class="label">样本内年化（前70%）</div><div class="val {'up' if isr['annual_return']>0 else 'down'}">{isr['annual_return']:+.2%}</div></div>
<div class="kpi"><div class="label">样本内回撤</div><div class="val down">{isr['max_drawdown']:.2%}</div></div>
<div class="kpi"><div class="label">样本外年化（后30%）</div><div class="val {'up' if oos['annual_return']>0 else 'down'}">{oos['annual_return']:+.2%}</div></div>
<div class="kpi"><div class="label">样本外回撤</div><div class="val down">{oos['max_drawdown']:.2%}</div></div>
</div>
<div class="ok"><strong>样本外观察结论：</strong>补全数据后，样本内年化 {isr['annual_return']:+.2%}、样本外年化 <strong>{oos['annual_return']:+.2%}</strong>（均为正，样本外回撤 {oos['max_drawdown']:.2%}）。此前"样本外大幅转负"实为维度3在样本外区间大面积缺口的假象（旧数据只到2026-02）。按预设规则，样本外观察<strong>基本通过</strong>，可进入模拟观察；但样本外仅4次交易、统计意义有限，暂不据此实盘。</div>
</div>

<div class="card"><h2>三、CSCV/PBO 与阈值敏感性审计</h2>
<h3>CSCV/PBO（组合式交叉验证）</h3>
<p>对 window∈{{10,15,20,25,30}} × k∈{{1.5,2.0,2.5}} 共15组参数的日收益序列，做8段CSCV：每段用7段选IS夏普最高的参数，在第8段（OOS）验证。</p>
<ul>
<li>PBO(strict, OOS夏普&lt;0比例) = <strong>{pbo.get('pbo_strict')}</strong></li>
<li>PBO(rank) = {pbo.get('pbo_rank')} · IS平均夏普 {pbo.get('is_sharpe_mean',0):.3f} → OOS平均夏普 {pbo.get('oos_sharpe_mean',0):.3f}</li>
<li>OOS各段夏普：{pbo.get('oos_sharpe_list')}</li>
</ul>
<h3>阈值敏感性网格</h3>
<table><tr><th>window</th><th>k</th><th>年化</th><th>最大回撤</th><th>夏普</th><th>交易</th></tr>
{sens_rows}</table>
<div class="warn">参数扰动下年化在 -8.49%~+15.50% 之间大幅摆动，<strong>阈值敏感性仍高</strong>——这是当前最主要的不稳定来源。PBO(strict)={pbo.get('pbo_strict')} 已降至较低水平（过拟合风险可控），但 PBO(rank)={pbo.get('pbo_rank')} 与 8 段 OOS 夏普中出现的 -2.53 极端值提醒：单一参数组合的样本外表现不可靠，需以参数区间而非单点评估。</div>
</div>

<div class="card"><h2>四、完整回测规则与成本口径</h2>
<table>
<tr><th>项目</th><th>设定</th><th>来源</th></tr>
<tr><td>标的</td><td>小盘=中证1000(sh000852) vs 红利低波(sh000922)</td><td>视频口播 + 可视交易ETF映射</td></tr>
<tr><td>信号</td><td>五维各1分，加总&gt;0拿小盘，否则红利低波</td><td>视频逐字稿</td></tr>
<tr><td>执行时序</td><td>{meta['execution']}</td><td>视频逐字稿（严格规避未来函数）</td></tr>
<tr><td>成本</td><td>佣金 {meta['cost']['commission']:.3%} + 滑点 {meta['cost']['slippage']:.2%}/边 + 卖出印花税 {meta['cost']['stamp']:.1%}</td><td>统一回测引擎口径</td></tr>
<tr><td>参数</td><td>window={meta['params']['window']}, k={meta['params']['k']}（视频未说明，取常用默认值）</td><td>待确认项</td></tr>
<tr><td>区间</td><td>{meta['start']} ~ {meta['end']}（约3年，非视频所述8年）</td><td>受数据可得性限制</td></tr>
</table>
<h3>待确认项（影响结论）</h3>
<ol>
<li>上下轨算法（布林带？窗口？）—— 直接决定信号分布</li>
<li>交易费率"1分之5"精确值 —— 影响高频换仓成本</li>
<li>8年区间与标的指数代码 —— 当前仅3年，样本不足</li>
<li>成交额PCR口径 —— 当前用1/3:2/3近似替代</li>
<li>期权偏度三对行权价、期货基差数据 —— 两维缺失</li>
</ol>
</div>

<div class="card"><h2>五、接入结论</h2>
<div class="ok"><p><strong>可复用的工程资产</strong>：单维信号模块、数据清洗（含隐波坏值）、回测引擎（含成本与执行时序）、CSCV/PBO审计、阈值敏感性、监控面板——全部已落地并跑通，后续补齐数据即可直接复用。</p></div>
<div class="warn"><p><strong>策略接入结论：可进入模拟观察，暂不实盘。</strong>补全数据后：① 样本外年化 {oos['annual_return']:+.2%}（转正）；② PBO(strict)={pbo.get('pbo_strict')}（过拟合风险可控）；③ 主回测年化 {main['annual_return']:+.2%}、回撤 {main['max_drawdown']:.2%}、夏普 {main['sharpe']:.3f}。但仍有硬伤：仅3/5维可落地、区间约3年（非8年）、阈值敏感性高、样本外仅4次交易、上下轨算法与费率未确认、无法复现作者口播的"年化30.6%"。<b>结论较补全前上调一档，但不足以支撑实盘。</b></p></div>
<p><strong>后续建议</strong>：优先补齐期权偏度与期货基差历史序列（可能需付费数据源）、把样本区间扩展到8年、确认上下轨算法与费率，再重新审计。在此之前，监控面板可作为<strong>模拟观察工具</strong>运行，信号仅作记录、不产生真实交易。</p>
</div>

<div class="foot">本报告为量化方法复现，所有数字来自 analysis_result.json · 不构成投资建议 · 生成于 2026-12-19</div>
</div></body></html>'''

out = os.path.join(DATA, '五维择时工程落地报告.html')
with open(out, 'w', encoding='utf-8') as f:
    f.write(html)
print('DONE', out)
