#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成《先筛选后回测：个股与ETF筛选方法实证报告》HTML"""
import json
from pathlib import Path
import pandas as pd

OUT = Path(__file__).parent / "results"
DEST = Path("D:/新建文件夹/2026-12-18-21-58-36/先筛选后回测_个股与ETF筛选方法实证报告.html")

P = json.load(open(OUT / "screened_report.json", encoding="utf-8"))
R = json.load(open(OUT / "screened_robustness_report.json", encoding="utf-8"))
RE = json.load(open(OUT / "screened_etf_robustness_report.json", encoding="utf-8"))
CURVES = pd.read_csv(OUT / "screened_equity_curves.csv", index_col=0)
M, META, POOLS = P["results"], P["meta"], P["pool_sizes"]


def pct(x, d=2):
    return f"{x*100:.{d}f}%" if x is not None else "-"


def num(x, d=2):
    return f"{x:.{d}f}" if x is not None else "-"


def cls(x):
    return "up" if (x is not None and x >= 0) else "down"


def table_rows(keys):
    out = []
    for k in keys:
        m = M[k]
        ps = POOLS.get(k, {})
        pool = f"{ps['min']}~{ps['max']} (均{ps['mean']})" if ps else "-"
        out.append(
            f"<tr><td>{k.replace('|', ' / ')}</td><td class='{cls(m['total_return'])}'>{pct(m['total_return'])}</td>"
            f"<td class='{cls(m['annual_return'])}'>{pct(m['annual_return'])}</td>"
            f"<td class='down'>{pct(m['max_drawdown'])}</td>"
            f"<td>{num(m['sharpe'],3)}</td>"
            f"<td>{pct(m['win_rate'],1) if m['win_rate'] is not None else '-'}</td>"
            f"<td>{m['round_trips']}</td><td>{pool}</td></tr>")
    return "\n".join(out)


etf_keys = [k for k in M if k.startswith("ETF|")]
bench_keys = [k for k in M if k.startswith("BENCH|")]
stk_keys = [k for k in M if k.startswith("STK|")]
etf_sorted = sorted(etf_keys, key=lambda k: -M[k]["total_return"])
stk_sorted = sorted(stk_keys, key=lambda k: -M[k]["total_return"])

# 稳健性表
grid_e3 = RE["参数邻域"]
e3_grid_html = "\n".join(
    "<tr><td>" + tag.replace("dev", "偏离≤").replace("_ret", " / 60日涨幅≤") + "</td>" +
    "".join(f"<td class='{cls(v['total_return'])}'>{pct(v['total_return'],1)}</td>"
            for v in row.values()) + "</tr>"
    for tag, row in grid_e3.items())
e3_cost_html = "\n".join(
    f"<tr><td>{k}</td><td class='{cls(v['total_return'])}'>{pct(v['total_return'])}</td>"
    f"<td class='down'>{pct(v['max_drawdown'])}</td><td>{v['round_trips']}</td></tr>"
    for k, v in RE["成本敏感性"].items())

grid_s = R["低波阈值x持仓数网格"]
s_grid_html = "\n".join(
    "<tr><td>" + k.replace("剔除", "剔除").replace("_T", " / Top") + "</td>"
    f"<td class='{cls(v['total_return'])}'>{pct(v['total_return'],1)}</td>"
    f"<td class='down'>{pct(v['max_drawdown'],1)}</td>"
    f"<td>{v['round_trips']}</td></tr>"
    for k, v in grid_s.items())

# 图表数据（对数轴）
CD = {}
for tag, key in [
    ("B0", "BENCH|B0_人工核心池动量Top1"),
    ("E3", "ETF|E3_3000万_反追高|M25_T3"),
    ("E1", "ETF|E1_3000万|M25_T3"),
    ("E5", "ETF|E5_低相关0.7|M25_T3"),
    ("S1T1", "STK|S1_刚性|R20_T1"),
    ("S1T3", "STK|S1_刚性|R20_T3"),
    ("S4T1", "STK|S4_反妖股|R20_T1"),
]:
    CD[tag] = [[str(d), round(float(v), 2)] for d, v in CURVES[key].items()]
years = sorted(M["BENCH|B0_人工核心池动量Top1"]["yearly"].keys())
Y_B0 = [round(M["BENCH|B0_人工核心池动量Top1"]["yearly"][y] * 100, 2) for y in years]
Y_E3 = [round(M["ETF|E3_3000万_反追高|M25_T3"]["yearly"].get(y, 0) * 100, 2) for y in years]
Y_S1 = [round(M["STK|S1_刚性|R20_T1"]["yearly"].get(y, 0) * 100, 2) for y in years]

html = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>先筛选后回测：个股与ETF筛选方法实证报告</title>
<script src="https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js"></script>
<style>
:root{--bg:#f7f8fa;--card:#fff;--ink:#1f2733;--sub:#5b6675;--line:#e4e8ee;--accent:#c0392b;--up:#d93025;--down:#1a9850;--blue:#2563eb;}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Microsoft YaHei',sans-serif;line-height:1.7}
.wrap{max-width:1240px;margin:0 auto;padding:28px 24px 60px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:24px 28px;margin:18px 0;box-shadow:0 1px 3px rgba(0,0,0,.03)}
h1{font-size:28px;margin:0 0 8px}h2{font-size:20px;margin:0 0 14px;padding-left:11px;border-left:4px solid var(--accent)}
h3{font-size:16px;margin:18px 0 8px;color:#27364b}
p{margin:8px 0}.meta{color:var(--sub);font-size:13px;margin-bottom:18px}
.up{color:var(--up);font-weight:600}.down{color:var(--down);font-weight:600}
table{width:100%;border-collapse:collapse;font-size:12.5px;margin:12px 0}
th,td{padding:7px 8px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
th{background:#f3f5f8;color:#334155;font-weight:600}
td:first-child,th:first-child{text-align:left}
tr:hover td{background:#fafbfc}
.kpi{display:grid;grid-template-columns:repeat(auto-fit,minmax(165px,1fr));gap:12px;margin:14px 0}
.k{background:#fbfcfe;border:1px solid var(--line);border-radius:8px;padding:12px 14px}
.k .lab{font-size:12px;color:var(--sub)}.k .val{font-size:20px;font-weight:700;margin-top:2px}
.chart{height:400px;width:100%;margin:14px 0}
.note{background:#fff8f1;border-left:4px solid #e67e22;padding:12px 16px;border-radius:4px;margin:14px 0}
.warn{background:#fdf2f2;border-left:4px solid var(--accent);padding:12px 16px;border-radius:4px;margin:14px 0}
.ok{background:#f1f8f4;border-left:4px solid var(--down);padding:12px 16px;border-radius:4px;margin:14px 0}
ul,ol{padding-left:22px}li{margin:5px 0}
.disc{font-size:12px;color:var(--sub);border-top:1px solid var(--line);padding-top:14px;margin-top:24px}
code{background:#f1f3f6;padding:1px 5px;border-radius:3px;font-size:12px}
</style></head>
<body><div class="wrap">
<h1>先筛选、后回测：A股个股与ETF筛选方法实证</h1>
<div class="meta">10万元本金 · 2021-01-04 ~ 2026-12-22 · 48 组「筛选器 × 策略」滚动回测 · 无未来函数 · 含佣金/滑点/印花税 · 生成于 2026-12-24</div>

<div class="card">
<h2>结论先行</h2>
<div class="kpi">
<div class="k"><div class="lab">回测组合数</div><div class="val">48</div></div>
<div class="k"><div class="lab">ETF 最优（人工大类精选）</div><div class="val up">+224.24%</div></div>
<div class="k"><div class="lab">ETF 最优（全市场机械筛）</div><div class="val up">+121.27%</div></div>
<div class="k"><div class="lab">个股最优（刚性动态筛+反转Top1）</div><div class="val up">+300.25%</div></div>
<div class="k"><div class="lab">个股最优回撤</div><div class="val down">-61.45%</div></div>
</div>
<p><strong>筛选确实有用，但"怎么筛"远比"筛多严"重要。</strong>本次按公开资料实现了 5 套 ETF 筛选器与 5 套个股筛选器，每月仅用 T 日及之前行情动态更新池子，再在筛后池内跑动量、反转、低波、多因子等策略，共 48 组。</p>
<ul>
<li><strong>ETF：全市场机械筛选全面跑输人工大类精选。</strong>按成交额≥3000万/1亿、低相关去重、反追高等规则从 1284 只 ETF 动态建池，最优组合 <code>E3_3000万_反追高|M25_T3</code> 为 <span class="up">+121.27%</span>（年化 14.84%、回撤 -41.85%），而按"宽基/行业/跨境/黄金/债券"人工精选大类旗舰的 <code>B0</code> 为 <span class="up">+224.24%</span>（年化 22.75%、回撤 -36.93%）。原因：机械成交额排序会把同质跨境高波动 ETF 留在池内、把低相关债券/黄金/宽基旗舰挤出。</li>
<li><strong>个股：刚性动态筛 + 20 日反转 Top1 收益最高</strong>（<span class="up">+300.25%</span>、年化 27.34%），但最大回撤 <span class="down">-61.45%</span>、单票集中，与上一轮 S11 结论一致，仍属高波动脆弱策略；分散到 Top3 后 <span class="up">+88.02%</span>、回撤 -51.40%。</li>
<li><strong>越筛越严 ≠ 越好。</strong>个股加"低波30%/趋势质量/量价确认"等柔性筛后，多数策略反而变差；ETF 把成交额门槛从 3000 万提到 1 亿，动量 Top1 从 -25.42% 恶化到 -32.23%。这与公开资料"剔除过度会降低 Alpha 空间"一致。</li>
</ul>
<div class="warn"><strong>诚实说明</strong>：网上筛选方法里的 ETF 规模、管理费/托管费、跟踪误差、折溢价（IOPV），以及个股 ROE/PE/PB/营收增速/机构持仓，本地均无历史面板，<strong>无法纳入回测</strong>。本次只实现可用历史行情无未来函数计算的维度；实盘下单前仍须按公开六步框架逐项核查这些指标。</div>
</div>

<div class="card">
<h2>一、网上检索到的筛选方法（来源与本地可实现性）</h2>
<table><thead><tr><th>类别</th><th>公开方法与常见阈值</th><th>来源</th><th>本地回测</th></tr></thead><tbody>
<tr><td>ETF 六步框架</td><td>规模≥2亿；日均成交额≥3000万（舒适区&gt;1亿）；管理费+托管费≤0.5%（宽基≤0.2%）；年化跟踪误差≤1%（优秀&lt;0.5%）；|折溢价|≤0.5%；同指数选旗舰</td><td>东方财富财富号《如何选择一只优质的ETF》、同花顺《选ETF关键看这几个指标》、华泰证券《ETF智投系列之九》</td><td>仅实现成交额≥3000万/1亿；其余无历史面板</td></tr>
<tr><td>ETF 规则化建池</td><td>日均成交额≥1000万；行情完整≥60%；剔除年化波动&lt;1.5%类现金；低相关贪心（相关&lt;0.5）；同质簇(&gt;0.97)只留最大</td><td>次方量化《从零搭一个资产配置策略》《A股ETF量化策略全景盘点》</td><td>已实现波动率≥1.5%、低相关贪心 0.5/0.7/0.97、上市≥250日</td></tr>
<tr><td>个股刚性优化</td><td>剔除 ST/*ST/退市、上市不足180日、长期停牌、低流动性、极小市值；过去60日成交额排名前1500（光大"流动性1500"）</td><td>光大证券《高质量股票池构造体系》、聚宽社区多因子框架</td><td>已实现静态清洗1635只 + 月度动态成交额≥3000万、股价2~50元</td></tr>
<tr><td>个股量价柔性因子</td><td>20/60日反转、240日动量（排除近20日）、20/60日低波动、换手与量价确认、反追高（偏离均线惩罚）、MAD去极值+标准化</td><td>招商证券《公募新规量化观察之二》19因子库、中银量化行业轮动、开源多因子设计方案</td><td>已实现20/60/240日动量与反转、低波、量价确认、反追高复合打分</td></tr>
<tr><td>个股基本面因子</td><td>ROE&gt;5%、PE&lt;30且&gt;0、营收增速10%~50%、毛利率≥25%、近4季自由现金流为正，行业内排名+市值/行业中性化</td><td>聚宽《基于价值投资理念的量化选股策略》、中金/中证指数方法文件</td><td><strong>未实现</strong>：本地无分公告日历史财务面板，强行使用会有未来函数</td></tr>
</tbody></table>
<p class="sub">口径：所有阈值均为公开资料中的经验性/示例参数，非统一强制标准；融资融券、期权、可转债等工具 10 万元且入市不足两年的散户不满足适当性门槛，本回测仅用现货。</p>
</div>

<div class="card">
<h2>二、资金曲线与年度收益</h2>
<div id="chart_eq" class="chart"></div>
<p class="sub">纵轴为对数刻度（10万起）：个股反转 Top1 最高达约 40 万，而部分动量组合跌至 2 万以下，线性轴会压扁对比。蓝线 B0 为人工大类精选核心池基准。</p>
<div id="chart_yr" class="chart" style="height:320px"></div>
</div>

<div class="card">
<h2>三、ETF 筛选 × 策略 全结果（按收益排序）</h2>
<p>ETF 原始池 1755 个 qfq 文件，清洗后 __ETF_N__ 只；滚动筛选器每月按近 60 日成交额、波动率、相关性和反追高更新候选池（池规模见末列）。</p>
<table><thead><tr><th>筛选器 / 策略</th><th>总收益</th><th>年化</th><th>最大回撤</th><th>夏普</th><th>胜率</th><th>回合</th><th>池规模(最小~最大)</th></tr></thead>
<tbody>__ETF_ROWS__</tbody></table>
<div class="note"><strong>对比解读</strong>：全市场机械筛的最佳组合 <code>E3|M25_T3</code> 虽达 +121.27%，但样本内 2021–2023 仅 __E3_IS__、样本外 2024–2026 __E3_OOS__，收益高度集中在 2024–2025；而人工大类精选 <code>B0</code> 在 2021 +52.63%、2025 +69.92%，跨年度更均衡。低相关贪心 0.7（E5）把回撤压到 -32.98%（M25_T3），但收益仅 +34.04%，体现"分散降波动也降弹性"。</div>
</div>

<div class="card">
<h2>四、个股筛选 × 策略 全结果（按收益排序）</h2>
<p>个股原始池 3193 只主板股，静态清洗后 __STK_N__ 只；月度动态筛叠加 5 套规则，策略覆盖反转、动量、低波与 5 因子等权复合打分。</p>
<table><thead><tr><th>筛选器 / 策略</th><th>总收益</th><th>年化</th><th>最大回撤</th><th>夏普</th><th>胜率</th><th>回合</th><th>池规模(最小~最大)</th></tr></thead>
<tbody>__STK_ROWS__</tbody></table>
<div class="warn"><strong>筛选有效性边界</strong>：刚性筛（S1）+ 20 日反转 Top1 达 +300.25%，与上一轮静态池 20 日反转 Top1（+543.56%）方向一致但收益更低、回撤 -61.45%，说明动态流动性筛挤掉了部分极端反弹小票；Top3/Top5 分散后收益降至 +88.02%/+36.30%、回撤 -51.40%/-46.51%。而 S2 低波、S3 趋势质量、S4 反妖股、S5 量价确认这四类"更严"的柔性筛，在修复索引 bug 后多数组合跑输 S1，说明<strong>过度收紧个股池会削弱反转 Alpha</strong>。</div>
<h3>低波阈值 × 持仓数邻域（多因子复合打分，检验"筛更严是否更好"）</h3>
<table><thead><tr><th>筛选 / 持仓</th><th>总收益</th><th>最大回撤</th><th>回合</th></tr></thead><tbody>__S_GRID__</tbody></table>
<p class="sub">剔除高波 20%~40% 的多数组合为负收益，样本内 +10.27%、样本外 -13.21%，剔除最佳年后回落，不支持"低波预筛 + 复合打分"在本数据集上稳定有效。</p>
</div>

<div class="card">
<h2>五、稳健性检验：E3 全市场 ETF 反追高筛选</h2>
<h3>1. 反追高阈值 × 动量窗口/持仓数（总收益）</h3>
<table><thead><tr><th>反追高阈值</th><th>W20_T3</th><th>W25_T1</th><th>W25_T3</th><th>W25_T5</th><th>W30_T3</th></tr></thead><tbody>__E3_GRID__</tbody></table>
<p class="sub">0.25~0.40 的偏离/涨幅上限形成 +89%~+127% 的连续正收益带，但 dev0.20 骤降至 +29.26%、无约束为 +49.04%，且收益集中在 2024–2026，样本外检验不能排除时段与参数选择的共同作用。</p>
<h3>2. 成本敏感性（E3|M25_T3）</h3>
<table><thead><tr><th>单边滑点</th><th>总收益</th><th>最大回撤</th><th>回合</th></tr></thead><tbody>__E3_COST__</tbody></table>
<p class="sub">剔除 2025 年仍 __E3_D25__、剔除 2024 年仍 __E3_D24__；成本升至单边 0.30% 仍 +66.41%，说明月频 196 回合对滑点不敏感，核心风险是时段依赖而非交易成本。</p>
</div>

<div class="card">
<h2>六、执行中的三次数据纠错（如实记录）</h2>
<ol>
<li><strong>成交量单位不一致</strong>：本地 ETF 来自两个下载批次，2018 批次 <code>volume</code> 为"手"、2020 批次为"份"，相差 100 倍。按原始文件首日日期统一为"份"后，510300/511010 等旗舰 ETF 才正确进入流动性筛选池。</li>
<li><strong>滚动窗口负索引</strong>：月度首个调仓日距数据起点不足 60 交易日，负切片造成前段筛选错位；改为加载 2020 年起历史做预热、回测评估仍从 2021-01-04 开始，并加窗口下界保护。</li>
<li><strong>筛选后压缩数组索引错位</strong>：打分返回压缩数组却用压缩位置取原代码表，导致选中标的与筛选池不一致；修正为 <code>idx[j]</code> 映射后，E6 与人工基准 B0 的关系、个股低波多因子结果才恢复合理。本报告全部数字均为修正后重跑结果。</li>
</ol>
</div>

<div class="card">
<h2>七、给 10 万元散户的可执行建议</h2>
<div class="ok">
<ol>
<li><strong>ETF 用"大类精选 + 公开六步核查"，不要全市场按成交额机械筛。</strong>先定宽基/行业/跨境/黄金/债券大类，每类选规模≥2亿、日均成交额≥3000万、费率低、跟踪误差小的旗舰；组合内大类保持低相关，再跑月频动量或股债再平衡。</li>
<li><strong>个股只做小仓位卫星，且别指望靠"筛得更严"提收益。</strong>刚性排雷（ST/次新/低流动性/股价异常）必须做；低波、趋势质量、量价确认等柔性筛容易过度收紧，本轮无一稳定胜过简单刚性筛。</li>
<li><strong>真想搏高弹性，也要写死停机线</strong>：单票不超过 20%、卫星仓回撤 -30% 停新开仓、-40% 无条件停用；不接受 -60% 波动就不要碰单票反转 Top1。</li>
<li><strong>先模拟盘再实盘</strong>：本报告所有筛选均为历史滚动规则，未包含规模、费率、折溢价、财务公告等实盘必查项；且财务数据须按实际公告日滞后使用，实盘需补查并预留滑点。</li>
</ol>
</div>
</div>

<div class="card">
<h2>八、数据与免责声明</h2>
<p>数据：本地 <code>output/wudim_data/etf_universe</code>（1284 只清洗后 qfq ETF）、<code>mainboard_stocks</code>（1635 只清洗后 qfq 主板股）、<code>universe_mainboard.json</code>；脚本：<code>retail_bt/screen_and_backtest.py</code>、<code>screened_robustness.py</code>、<code>screened_etf_robustness.py</code>；完整数值见 <code>results/screened_report.json</code> 及两份稳健性报告。</p>
<div class="disc"><strong>免责声明</strong>：以上内容基于公开数据和量化分析，仅供参考，不构成投资建议。市场有风险，投资需谨慎。任何投资决策应结合个人风险承受能力、资金状况和投资目标独立判断，必要时咨询持牌专业机构。过往表现不预示未来收益。</div>
</div>
</div>
<script>
var CD = __CHART_DATA__;
var dates = CD.B0.map(function(x){return x[0];});
function ser(k){return CD[k].map(function(x){return x[1];});}
echarts.init(document.getElementById('chart_eq')).setOption({
  tooltip:{trigger:'axis'},
  legend:{data:['B0 人工大类精选','E3 全市场反追高Top3','E1 全市场流动性Top3','E5 低相关0.7 Top3','S1 个股反转Top1','S1 个股反转Top3','S4 反妖股反转Top1'],top:4},
  grid:{left:62,right:24,top:52,bottom:34},
  xAxis:{type:'category',data:dates},
  yAxis:{type:'log',name:'权益(元, 对数轴)',min:10000},
  series:[
    {name:'B0 人工大类精选',type:'line',data:ser('B0'),showSymbol:false,lineStyle:{width:2.6,color:'#2563eb'}},
    {name:'E3 全市场反追高Top3',type:'line',data:ser('E3'),showSymbol:false,lineStyle:{width:2.0,color:'#e67e22'}},
    {name:'E1 全市场流动性Top3',type:'line',data:ser('E1'),showSymbol:false,lineStyle:{width:1.5,color:'#f39c12'}},
    {name:'E5 低相关0.7 Top3',type:'line',data:ser('E5'),showSymbol:false,lineStyle:{width:1.5,color:'#7f8c8d'}},
    {name:'S1 个股反转Top1',type:'line',data:ser('S1T1'),showSymbol:false,lineStyle:{width:2.2,color:'#d93025'}},
    {name:'S1 个股反转Top3',type:'line',data:ser('S1T3'),showSymbol:false,lineStyle:{width:1.6,color:'#c0392b'}},
    {name:'S4 反妖股反转Top1',type:'line',data:ser('S4T1'),showSymbol:false,lineStyle:{width:1.4,color:'#1a9850'}}
  ]
});
echarts.init(document.getElementById('chart_yr')).setOption({
  tooltip:{trigger:'axis'},
  legend:{data:['B0 人工大类精选','E3 全市场反追高Top3','S1 个股反转Top1'],top:4},
  grid:{left:55,right:24,top:44,bottom:30},
  xAxis:{type:'category',data:__YEARS__},
  yAxis:{type:'value',name:'年度收益率(%)'},
  series:[
    {name:'B0 人工大类精选',type:'bar',data:__Y_B0__},
    {name:'E3 全市场反追高Top3',type:'bar',data:__Y_E3__},
    {name:'S1 个股反转Top1',type:'bar',data:__Y_S1__}
  ]
});
</script>
</body></html>
"""

repl = {
    "__ETF_N__": str(META["etf_universe_clean"]),
    "__STK_N__": str(META["stock_universe_clean"]),
    "__ETF_ROWS__": table_rows(etf_sorted + bench_keys),
    "__STK_ROWS__": table_rows(stk_sorted),
    "__E3_IS__": pct(RE["样本内2021-2023"]["total_return"]),
    "__E3_OOS__": pct(RE["样本外2024-2026"]["total_return"]),
    "__E3_GRID__": e3_grid_html,
    "__E3_COST__": e3_cost_html,
    "__E3_D25__": pct(RE["剔除最佳年"]["剔除2025年"]),
    "__E3_D24__": pct(RE["剔除最佳年"]["剔除2024年"]),
    "__S_GRID__": s_grid_html,
    "__CHART_DATA__": json.dumps(CD, ensure_ascii=False),
    "__YEARS__": json.dumps(years),
    "__Y_B0__": json.dumps(Y_B0),
    "__Y_E3__": json.dumps(Y_E3),
    "__Y_S1__": json.dumps(Y_S1),
}
for k, v in repl.items():
    html = html.replace(k, v)

DEST.write_text(html, encoding="utf-8")
js = html.split("<script>\nvar CD")[1].split("</script>")[0]
(OUT / "_check_screened.js").write_text("var CD" + js, encoding="utf-8")
print("报告已生成:", DEST)
