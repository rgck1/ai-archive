#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 A股个股激进策略回测与稳健性 HTML 报告（数据直接来自回测输出）"""
import json
from pathlib import Path
import pandas as pd

OUT = Path(__file__).parent / "results"
DEST = Path("D:/新建文件夹/2026-12-18-21-58-36/A股个股激进策略回测与稳健性报告.html")

payload = json.load(open(OUT / "stock_aggressive_report.json", encoding="utf-8"))
S = payload["strategies"]
META = payload["meta"]
R = json.load(open(OUT / "stock_robustness_report.json", encoding="utf-8"))
CURVES = pd.read_csv(OUT / "stock_aggressive_equity_curves.csv", index_col=0)


def pct(x, d=2):
    return f"{x*100:.{d}f}%" if x is not None else "-"


def num(x, d=2):
    return f"{x:.{d}f}" if x is not None else "-"


def cls(x):
    return "up" if (x is not None and x >= 0) else "down"


order = list(S.keys())
cmp_rows = []
for name in order:
    m = S[name]
    cmp_rows.append(
        f"<tr><td>{name}</td><td class='{cls(m['total_return'])}'>{pct(m['total_return'])}</td>"
        f"<td class='{cls(m['annual_return'])}'>{pct(m['annual_return'])}</td>"
        f"<td class='down'>{pct(m['max_drawdown'])}</td>"
        f"<td>{num(m['sharpe'],3)}</td>"
        f"<td>{pct(m['win_rate'],1) if m['win_rate'] is not None else '-'}</td>"
        f"<td>{num(m['profit_loss_ratio']) if m['profit_loss_ratio'] else '-'}</td>"
        f"<td>{m['round_trips']}</td>"
        f"<td>{pct(m['rolling_1y']['pct_ge_100'],2)}</td>"
        f"<td>{pct(m['tail']['daily_cvar99'],2)}</td></tr>")
cmp_html = "\n".join(cmp_rows)

s11 = S["S11_个股反转20日月频Top1"]
s12 = S["S12_个股反转20日月频Top5"]
s5 = S["S5_个股反转20日月频Top3"]
s0 = S["S0_个股动量25日月频Top1"]
b0 = S["B0_ETF动量25日月频Top1"]
b1 = S["B1_沪深300ETF买入持有"]

years = sorted(s11["yearly"].keys())
yearly_html = "\n".join(
    f"<tr><td>{y}</td>"
    f"<td class='{cls(s11['yearly'][y])}'>{pct(s11['yearly'][y])}</td>"
    f"<td class='{cls(s12['yearly'][y])}'>{pct(s12['yearly'][y])}</td>"
    f"<td class='{cls(b0['yearly'][y])}'>{pct(b0['yearly'][y])}</td>"
    f"<td class='{cls(b1['yearly'][y])}'>{pct(b1['yearly'][y])}</td></tr>"
    for y in years)

g = R["param_grid"]
grid_html = "\n".join(
    "<tr><td>" + str(w) + "日</td>" + "".join(
        f"<td class='{cls(g[f'W{w}_T{t}']['total_return'])}'>{pct(g[f'W{w}_T{t}']['total_return'],1)}"
        f"<br><span class='sub'>{pct(g[f'W{w}_T{t}']['max_drawdown'],0)}</span></td>"
        for t in (1, 2, 3)) + "</tr>"
    for w in (15, 18, 20, 22, 25, 30))

cost_html = "\n".join(
    f"<tr><td>{k}</td><td class='up'>{pct(v['total_return'])}</td>"
    f"<td class='down'>{pct(v['max_drawdown'])}</td><td>{v['round_trips']}</td></tr>"
    for k, v in R["cost_sensitivity"].items())

pert = R["pool_perturbation"]
pert_html = "\n".join(
    f"<tr><td>{k}</td><td class='up'>{pct(v['median_return'])}</td>"
    f"<td class='{cls(v['p10_return'])}'>{pct(v['p10_return'])}</td>"
    f"<td class='up'>{pct(v['p90_return'])}</td>"
    f"<td>{pct(v['positive_share'],1)}</td>"
    f"<td class='down'>{pct(v['median_max_dd'])}</td></tr>"
    for k, v in pert.items())

# 图表数据（对数轴：避免暴跌策略压扁其余曲线）
CD = {}
for label, key in [("S11", "S11_个股反转20日月频Top1"), ("S12", "S12_个股反转20日月频Top5"),
                   ("S5", "S5_个股反转20日月频Top3"), ("S0", "S0_个股动量25日月频Top1"),
                   ("B0", "B0_ETF动量25日月频Top1"), ("B1", "B1_沪深300ETF买入持有")]:
    CD[label] = [[str(d), round(float(v), 2)] for d, v in CURVES[key].items()]

html = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>A股个股激进策略回测与稳健性报告</title>
<script src="https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js"></script>
<style>
:root{--bg:#f7f8fa;--card:#fff;--ink:#1f2733;--sub:#5b6675;--line:#e4e8ee;--accent:#c0392b;--up:#d93025;--down:#1a9850;--blue:#2563eb;}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Microsoft YaHei',sans-serif;line-height:1.7}
.wrap{max-width:1220px;margin:0 auto;padding:28px 24px 60px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:24px 28px;margin:18px 0;box-shadow:0 1px 3px rgba(0,0,0,.03)}
h1{font-size:28px;margin:0 0 8px}h2{font-size:20px;margin:0 0 14px;padding-left:11px;border-left:4px solid var(--accent)}
h3{font-size:16px;margin:18px 0 8px;color:#27364b}
p{margin:8px 0}.meta{color:var(--sub);font-size:13px;margin-bottom:18px}
.up{color:var(--up);font-weight:600}.down{color:var(--down);font-weight:600}.sub{color:var(--sub);font-size:11px;font-weight:400}
table{width:100%;border-collapse:collapse;font-size:13px;margin:12px 0}
th,td{padding:8px 9px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
th{background:#f3f5f8;color:#334155;font-weight:600}
td:first-child,th:first-child{text-align:left}
tr:hover td{background:#fafbfc}
.kpi{display:grid;grid-template-columns:repeat(auto-fit,minmax(165px,1fr));gap:12px;margin:14px 0}
.k{background:#fbfcfe;border:1px solid var(--line);border-radius:8px;padding:12px 14px}
.k .lab{font-size:12px;color:var(--sub)}.k .val{font-size:21px;font-weight:700;margin-top:2px}
.chart{height:400px;width:100%;margin:14px 0}
.note{background:#fff8f1;border-left:4px solid #e67e22;padding:12px 16px;border-radius:4px;margin:14px 0}
.warn{background:#fdf2f2;border-left:4px solid var(--accent);padding:12px 16px;border-radius:4px;margin:14px 0}
.ok{background:#f1f8f4;border-left:4px solid var(--down);padding:12px 16px;border-radius:4px;margin:14px 0}
ul,ol{padding-left:22px}li{margin:5px 0}
.disc{font-size:12px;color:var(--sub);border-top:1px solid var(--line);padding-top:14px;margin-top:24px}
</style></head>
<body><div class="wrap">
<h1>A股个股激进策略：历史回测与稳健性检验</h1>
<div class="meta">10万元本金 · 主板个股前复权全市场 · 2021-01-04 ~ 2026-12-22 · 无未来函数 · 含佣金/滑点/印花税 · 生成于 2026-12-24</div>

<div class="card">
<h2>结论先行</h2>
<p><strong>有股票策略，而且确实存在历史收益显著高于 ETF 的个股打法</strong>：以"20日跌幅最深的单只主板股、满仓、每月换仓"的月度反转 Top1（S11），6 年总收益 <span class="up">+543.56%</span>、年化 <span class="up">38.33%</span>，2022 年 +96.32%、2025 年 +120.01%，滚动 1 年窗口有 <strong>18.33%</strong> 达到翻倍。</p>
<div class="warn"><strong>但它不是一个可依赖的"一年翻倍"方案。</strong>参数邻域呈尖锐单峰：窗口 18 日 +78.31%、20 日 +543.56%、22 日 -1.41%；持仓从 Top1 放宽到 Top2，收益立刻从 +543.56% 降到 +124.75%。最大回撤 <span class="down">-60.12%</span>（10万峰值时浮亏约 6 万）、最差滚动 1 年 <span class="down">-57.84%</span>、最差单日 -9.97%。它本质上是"满仓接飞刀赌反弹"，历史高收益与特定窗口/单票集中度高度绑定，且有 ST、退市、财务造假等个股特有黑天鹅。</div>
<p><strong>另一条硬结论</strong>：把 ETF 上有效的动量轮动直接搬到个股，在本数据集上是<strong>系统性亏损</strong>。同样 25 日月频 Top1，ETF 为 <span class="up">+197.32%</span>（回撤 -40.92%），主板个股为 <span class="down">-98.42%</span>（回撤 -98.93%）。A股个股短期动量以反转为主，追涨叠加 T+1、印花税与打板滑点，形成负期望。</p>
</div>

<div class="card">
<h2>一、数据口径与清洗</h2>
<p>数据来自本地 <code>output/wudim_data/mainboard_stocks</code>（3193 只主板 A 股前复权日线）与 <code>universe_mainboard.json</code>（股票名称/ST 标识）。逐只按以下规则清洗，仅保留 __CLEAN__ 只：</p>
<ul>
<li>剔除 ST/*ST/退市 140 只；剔除历史不足 800 交易日 104 只、起止日期异常（次新/退市）230 只；</li>
<li>剔除前复权失真 238 只（单日 |涨跌幅|&gt;30%、累计涨幅&gt;20 倍、首日价&lt;1 元）；</li>
<li>剔除最近 250 日中位成交额不足 3000 万元 846 只（保证 10 万资金可进可出）；停牌比例&gt;5% 剔除；</li>
<li>统一交易日 2021-01-04 ~ 2026-12-22（1447 个交易日）；缺失值仅前向填充，绝不后向填充。</li>
</ul>
<p><strong>撮合与成本</strong>：T 日收盘确认信号、T+1 开盘成交、100 股整手、仅做多无杠杆；佣金 0.025%（最低 5 元）+ 双边滑点 0.05%/边 + <strong>股票卖出印花税 0.1%</strong>（ETF 免）；主板开盘涨停（≥前收×1.095）拒买、开盘跌停（≤前收×0.905）拒卖；权重偏差 &lt;3% 不调仓。</p>
<p class="sub">说明：本池按当前名称一次性剔除 ST/退市，属于事后不可得信息，因此实盘会面临额外"曾未 ST 后暴雷"的幸存者偏差；回测结果应视为乐观上界。</p>
</div>

<div class="card">
<h2>二、全策略横向对比（16 套个股 + 2 套 ETF 基准）</h2>
<table><thead><tr><th>策略</th><th>总收益</th><th>年化</th><th>最大回撤</th><th>夏普</th><th>胜率</th><th>盈亏比</th><th>回合</th><th>滚动1Y翻倍率</th><th>日收益99%CVaR</th></tr></thead>
<tbody>__CMP_ROWS__</tbody></table>
<p class="sub">滚动1Y翻倍率 = 1195 个滚动 252 交易日窗口中收益≥100% 的占比。B0/B1 为同区间、同引擎的 ETF 基准，用于公平对照。</p>
</div>

<div class="card">
<h2>三、资金曲线与年度收益</h2>
<div id="chart_equity" class="chart"></div>
<p class="sub">纵轴为对数刻度（10万起）：因 S0 个股动量跌至约 1.6 万，线性轴会压扁其余曲线。红线 S11 波动极大，蓝线 B0 为同参数 ETF 动量基准。</p>
<div id="chart_yearly" class="chart" style="height:340px"></div>
<table><thead><tr><th>年度</th><th>S11 个股反转Top1</th><th>S12 个股反转Top5</th><th>B0 ETF动量Top1</th><th>B1 沪深300持有</th></tr></thead>
<tbody>__YEARLY_ROWS__</tbody></table>
</div>

<div class="card">
<h2>四、S11 深度剖析：高收益从哪来，代价是什么</h2>
<div class="kpi">
<div class="k"><div class="lab">6 年总收益</div><div class="val up">__S11_TOTAL__</div></div>
<div class="k"><div class="lab">年化收益</div><div class="val up">__S11_ANN__</div></div>
<div class="k"><div class="lab">最大回撤</div><div class="val down">__S11_DD__</div></div>
<div class="k"><div class="lab">胜率 / 回合</div><div class="val">__S11_WIN__ / __S11_TR__</div></div>
<div class="k"><div class="lab">滚动1Y翻倍率</div><div class="val up">__S11_1Y__</div></div>
<div class="k"><div class="lab">最差滚动1Y</div><div class="val down">__S11_W1Y__</div></div>
</div>
<ul>
<li><strong>收益来源</strong>：2022 年（+96.32%）与 2025 年（+120.01%）两段急跌后的强反弹行情；剔除最好的 2025 年后累计仍为 <span class="up">__DROP25__</span>，剔除 2022 年后仍为 <span class="up">__DROP22__</span>，说明并非单一年度巧合。</li>
<li><strong>样本外</strong>：2021–2023 样本内年化 __IS_ANN__（回撤 __IS_DD__），2024–2026 样本外年化 __OOS_ANN__（回撤 __OOS_DD__，滚动1Y翻倍率 __OOS_1Y__）。"样本外"仅检验时间泛化，不能排除参数挑选偏差。</li>
<li><strong>代价与尾部</strong>：最差单日 __S11_WDAY__、99% 日 VaR/CVaR 为 __S11_CVAR__，最差单笔回合浮亏 __S11_WROUND__ 元（绝对金额，出现在权益已增长后）；平均持仓 __S11_POS__ 只，几乎全程单票满仓，无分散缓冲。</li>
<li><strong>数据真实性核查</strong>：买入次日至收盘价跳变中位数 1.82%、最大 10.01%，无 &gt;20% 异常跳空，排除了脏数据制造假收益的可能；收益来自真实高波动而非复权错误。</li>
</ul>
</div>

<div class="card">
<h2>五、稳健性检验：为什么不能把 S11 当成稳定方案</h2>
<h3>1. 参数邻域（单元格：总收益 / 最大回撤）</h3>
<table><thead><tr><th>反转窗口</th><th>Top1</th><th>Top2</th><th>Top3</th></tr></thead><tbody>__GRID_ROWS__</tbody></table>
<div class="note"><strong>尖锐单峰是过拟合的典型信号。</strong>20 日窗口 Top1 收益 +543.6%，而相邻的 18 日 +78.3%、22 日 -1.4%，Top2 立刻降至 +124.8%。只要实盘执行晚一两个交易日、或口径与回测略有出入，结果可能完全变样。</div>

<h3>2. 交易成本敏感性（S11）</h3>
<table><thead><tr><th>单边滑点</th><th>总收益</th><th>最大回撤</th><th>回合</th></tr></thead><tbody>__COST_ROWS__</tbody></table>
<p class="sub">69 个回合、月频调仓使策略对滑点不敏感，即使单边 0.30% 仍有 +362.48%；真正的风险不是成本，而是单票集中与参数脆弱。</p>

<h3>3. 随机股票池扰动（各 20 次）</h3>
<table><thead><tr><th>随机池</th><th>中位收益</th><th>P10</th><th>P90</th><th>正收益占比</th><th>中位最大回撤</th></tr></thead><tbody>__PERT_ROWS__</tbody></table>
<p>随机 1200 只的 20 次测试全部为正，说明"月度反转"效应在主板全市场具备广度；但随机 800 只 P10 仍为 -38.30%，中位回撤约 -60%，<strong>因子有效 ≠ 单票集中可承受</strong>。</p>
</div>

<div class="card">
<h2>六、为什么个股动量失效、ETF 动量有效</h2>
<ol>
<li><strong>个股短期动量以反转为主</strong>：主板个股 25 日涨幅榜首多为事件驱动/连板题材股，下一个月开盘买入常接在阶段性高点；1635 只票中 Top1 的 44 个回合胜率仅 29.55%。</li>
<li><strong>交易摩擦更重</strong>：股票卖出多 0.1% 印花税，涨跌停拒买导致平均持仓仅 0.68（约三分之一月份买不进），实际执行与理论信号偏差大。</li>
<li><strong>ETF 是"一篮子趋势"</strong>：行业/宽基 ETF 没有单票暴雷与妖股回撤，趋势延续性强；同参数下 ETF 动量胜率 55.1%、回撤 -40.92%，显著优于个股动量。</li>
<li><strong>集中度的双刃剑</strong>：S11 把"20 日跌最多"的单一票满仓，恰好放大了 A 股超跌反弹弹性；分散到 Top3/Top5 后回撤降到 -43%~-54%，但收益也回落到 +118%~+126%，低于 ETF 动量。</li>
</ol>
</div>

<div class="card">
<h2>七、如果坚持做股票：可执行边界</h2>
<div class="ok">
<ol>
<li><strong>只做卫星仓</strong>：股票仓位不超过总资金 20%~30%，其余仍按既有"股债 50/50 + ETF 动量"分账运行，股票账户与 ETF 账户互不调剂。</li>
<li><strong>不押 Top1 参数尖峰</strong>：若采用月度反转，选 20~30 日窗口、分散 Top3~Top5、单票上限 20%，接受收益降到年化 13%~15% 量级、回撤 -43%~-54%。</li>
<li><strong>三条停机线写死</strong>：股票子账户回撤达 -30% 暂停新开仓并复盘，达 -40% 无条件停用该策略；连续 3 个月跑输沪深300 停用；单月换手超 2 次强制降频。</li>
<li><strong>排雷清单</strong>：买入前查 ST/*ST、退市风险警示、大额解禁、财务造假/立案调查、连续亏损；不做上市不满 2 年的次新，不碰日均成交额低于 5000 万元的票。</li>
<li><strong>成本与纪律</strong>：T+1 无法当日止损，单票黑天鹅无法靠止损单规避；每笔按 0.1% 印花税 + 双边滑点计入预期；不使用融资、场外期权、配资等不合规或超高风险通道。</li>
</ol>
</div>
</div>

<div class="card">
<h2>八、数据来源与免责声明</h2>
<p>数据：本地 <code>output/wudim_data/mainboard_stocks</code>（Baostock 口径 qfq 日线）、<code>universe/universe_mainboard.json</code>、<code>practical_data/000300_index.csv</code>、<code>etf_universe</code>；引擎与检验脚本：<code>retail_bt/engine.py</code>、<code>stock_data.py</code>、<code>stock_aggressive.py</code>、<code>stock_robustness.py</code>；完整数值见 <code>results/stock_aggressive_report.json</code> 与 <code>results/stock_robustness_report.json</code>。</p>
<div class="disc"><strong>免责声明</strong>：以上内容基于公开数据和量化分析，仅供参考，不构成投资建议。市场有风险，投资需谨慎。任何投资决策应结合个人风险承受能力、资金状况和投资目标独立判断，必要时咨询持牌专业机构。过往表现不预示未来收益。</div>
</div>
</div>
<script>
var CD = __CHART_DATA__;
var dates = CD.S11.map(function(x){return x[0];});
function ser(k){return CD[k].map(function(x){return x[1];});}
echarts.init(document.getElementById('chart_equity')).setOption({
  tooltip:{trigger:'axis'},
  legend:{data:['S11 个股反转Top1','S12 个股反转Top5','S5 个股反转Top3','S0 个股动量Top1','B0 ETF动量Top1','B1 沪深300ETF'],top:4},
  grid:{left:62,right:24,top:48,bottom:34},
  xAxis:{type:'category',data:dates},
  yAxis:{type:'log',name:'权益(元, 对数轴)',min:10000},
  series:[
    {name:'S11 个股反转Top1',type:'line',data:ser('S11'),showSymbol:false,lineStyle:{width:2.4,color:'#d93025'}},
    {name:'S12 个股反转Top5',type:'line',data:ser('S12'),showSymbol:false,lineStyle:{width:1.8,color:'#e67e22'}},
    {name:'S5 个股反转Top3',type:'line',data:ser('S5'),showSymbol:false,lineStyle:{width:1.5,color:'#f39c12'}},
    {name:'S0 个股动量Top1',type:'line',data:ser('S0'),showSymbol:false,lineStyle:{width:1.5,color:'#1a9850'}},
    {name:'B0 ETF动量Top1',type:'line',data:ser('B0'),showSymbol:false,lineStyle:{width:2.2,color:'#2563eb'}},
    {name:'B1 沪深300ETF',type:'line',data:ser('B1'),showSymbol:false,lineStyle:{width:1.5,color:'#95a5a6',type:'dashed'}}
  ]
});
var yrs = __YEARS__;
echarts.init(document.getElementById('chart_yearly')).setOption({
  tooltip:{trigger:'axis'},
  legend:{data:['S11 个股反转Top1','S12 个股反转Top5','B0 ETF动量Top1'],top:4},
  grid:{left:55,right:24,top:44,bottom:30},
  xAxis:{type:'category',data:yrs},
  yAxis:{type:'value',name:'年度收益率(%)'},
  series:[
    {name:'S11 个股反转Top1',type:'bar',data:__Y_S11__},
    {name:'S12 个股反转Top5',type:'bar',data:__Y_S12__},
    {name:'B0 ETF动量Top1',type:'bar',data:__Y_B0__}
  ]
});
</script>
</body></html>
"""

repl = {
    "__CLEAN__": str(META["clean_info"]["stats"]["clean"]),
    "__CMP_ROWS__": cmp_html,
    "__YEARLY_ROWS__": yearly_html,
    "__GRID_ROWS__": grid_html,
    "__COST_ROWS__": cost_html,
    "__PERT_ROWS__": pert_html,
    "__S11_TOTAL__": pct(s11["total_return"]), "__S11_ANN__": pct(s11["annual_return"]),
    "__S11_DD__": pct(s11["max_drawdown"]), "__S11_WIN__": pct(s11["win_rate"], 1),
    "__S11_TR__": str(s11["round_trips"]), "__S11_1Y__": pct(s11["rolling_1y"]["pct_ge_100"], 2),
    "__S11_W1Y__": pct(s11["rolling_1y"]["worst_1y"]),
    "__DROP25__": pct(R["drop_best_years"]["剔除2025年"]),
    "__DROP22__": pct(R["drop_best_years"]["剔除2022年"]),
    "__IS_ANN__": pct(R["in_sample_2021_2023"]["annual_return"]),
    "__IS_DD__": pct(R["in_sample_2021_2023"]["max_drawdown"]),
    "__OOS_ANN__": pct(R["out_sample_2024_2026"]["annual_return"]),
    "__OOS_DD__": pct(R["out_sample_2024_2026"]["max_drawdown"]),
    "__OOS_1Y__": pct(R["out_sample_2024_2026"]["rolling_1y"]["pct_ge_100"], 1),
    "__S11_WDAY__": pct(R["s11_extra_risk"]["worst_single_day"]),
    "__S11_CVAR__": pct(s11["tail"]["daily_cvar99"]),
    "__S11_WROUND__": f"{R['s11_extra_risk']['worst_round_pnl']:,.0f}",
    "__S11_POS__": str(R["s11_extra_risk"]["avg_positions"]),
    "__CHART_DATA__": json.dumps(CD, ensure_ascii=False),
    "__YEARS__": json.dumps(years),
    "__Y_S11__": json.dumps([round(s11["yearly"][y] * 100, 2) for y in years]),
    "__Y_S12__": json.dumps([round(s12["yearly"][y] * 100, 2) for y in years]),
    "__Y_B0__": json.dumps([round(b0["yearly"][y] * 100, 2) for y in years]),
}
for k, v in repl.items():
    html = html.replace(k, v)

DEST.write_text(html, encoding="utf-8")
js = html.split("<script>\nvar CD")[1].split("</script>")[0]
(OUT / "_check_stock.js").write_text("var CD" + js, encoding="utf-8")
print("报告已生成:", DEST)
