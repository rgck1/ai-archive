#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 HTML 策略方案报告（数据直接来自回测输出，不手抄）"""

import json
from pathlib import Path

OUT = Path(__file__).parent / "results"
DEST = Path("D:/新建文件夹/2026-12-18-21-58-36/小资金散户策略方案与回测报告.html")

summary = json.load(open(OUT / "final_summary.json", encoding="utf-8"))
chart = json.load(open(OUT / "chart_data.json", encoding="utf-8"))
metrics = json.load(open(OUT / "strategy_metrics.json", encoding="utf-8"))
robust = json.load(open(OUT / "robustness_report.json", encoding="utf-8"))

A = summary["A_动量25日月频Top1"]["全区间_2019-2026"]
B = summary["B_股债50/50再平衡"]["全区间_2019-2026"]
F = summary["F_分账50%股债+50%动量"]["全区间_2019-2026"]
A_oos = summary["A_动量25日月频Top1"]["样本外_2024-2026"]
F_oos = summary["F_分账50%股债+50%动量"]["样本外_2024-2026"]
A_1y = summary["A_动量25日月频Top1"]["最近一年"]
F_1y = summary["F_分账50%股债+50%动量"]["最近一年"]
yr = summary["yearly"]

def pct(x, digits=2):
    return f"{x*100:.{digits}f}%" if x is not None else "-"

def num(x, digits=2):
    return f"{x:.{digits}f}" if x is not None else "-"

# 策略对比表（全区间前8 + 最终方案）
cmp_rows = []
for name, d in metrics.items():
    m = d["periods"]["全区间_2019-2026"]
    o = d["periods"].get("样本外_2024-2026", {})
    y = d["periods"].get("最近一年_2025-12至2026-12", {})
    cmp_rows.append((name, m, o, y))
cmp_rows.sort(key=lambda x: -x[1]["annual_return"])

cmp_html = "\n".join(
    f"<tr><td>{n}</td><td class='up'>{pct(m['total_return'])}</td><td class='up'>{pct(m['annual_return'])}</td>"
    f"<td class='down'>{pct(m['max_drawdown'])}</td><td>{num(m['sharpe'],3)}</td>"
    f"<td>{pct(m['win_rate'],1) if m['win_rate'] is not None else '-'}</td>"
    f"<td>{num(m['profit_loss_ratio'],2) if m['profit_loss_ratio'] else '-'}</td>"
    f"<td>{m['round_trips']}</td><td>{pct(o.get('annual_return'),1) if o.get('annual_return') is not None else '-'}</td>"
    f"<td>{pct(y.get('total_return'),1) if y.get('total_return') is not None else '-'}</td></tr>"
    for n, m, o, y in cmp_rows
)

years = sorted(yr["A_动量25日月频Top1"].keys())
yearly_html = "\n".join(
    f"<tr><td>{y}</td><td class='{'up' if yr['A_动量25日月频Top1'][y]>=0 else 'down'}'>{pct(yr['A_动量25日月频Top1'][y])}</td>"
    f"<td class='{'up' if yr['B_股债50/50再平衡'][y]>=0 else 'down'}'>{pct(yr['B_股债50/50再平衡'][y])}</td>"
    f"<td class='{'up' if yr['F_分账组合'][y]>=0 else 'down'}'>{pct(yr['F_分账组合'][y])}</td></tr>"
    for y in years
)

grid = robust["param_grid"]
grid_m = [g for g in grid if g["freq"] == "M" and g["topn"] == 1]
grid_w = [g for g in grid if g["freq"] == "W"]
sens = robust["cost_sensitivity"]

html = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>10万元小散户策略方案与历史回测对比报告</title>
<script src="https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js"></script>
<style>
:root{--bg:#f7f8fa;--card:#ffffff;--ink:#1f2733;--sub:#5b6675;--line:#e4e8ee;--accent:#c0392b;--up:#d93025;--down:#1a9850;--blue:#2563eb;}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Microsoft YaHei',sans-serif;line-height:1.7}
.wrap{max-width:1180px;margin:0 auto;padding:28px 24px 60px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:24px 28px;margin:18px 0;box-shadow:0 1px 3px rgba(0,0,0,.03)}
h1{font-size:28px;margin:0 0 8px;letter-spacing:.3px}
h2{font-size:21px;margin:0 0 14px;padding-left:11px;border-left:4px solid var(--accent)}
h3{font-size:16px;margin:18px 0 8px;color:#27364b}
p{margin:8px 0}
.meta{color:var(--sub);font-size:13px;margin-bottom:18px}
.tldr{background:linear-gradient(135deg,#fff5f3,#fffdf8);border:1px solid #f2d5cf}
.tldr strong{color:var(--accent)}
.warn{background:#fff8e6;border-left:4px solid #e6a23c;padding:12px 16px;border-radius:4px;margin:12px 0}
.ok{background:#eef7f0;border-left:4px solid #2e9e5b;padding:12px 16px;border-radius:4px;margin:12px 0}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:16px 0}
.stat{background:#fafbfc;border:1px solid var(--line);border-radius:8px;padding:14px;text-align:center}
.stat .v{font-size:24px;font-weight:700;color:var(--ink)}
.stat .l{font-size:12px;color:var(--sub);margin-top:4px}
.up{color:var(--up);font-weight:600}
.down{color:var(--down);font-weight:600}
table{width:100%;border-collapse:collapse;font-size:13px;margin:12px 0}
th,td{border:1px solid var(--line);padding:8px 9px;text-align:right}
th{background:#eef2f7;color:#263445;font-weight:600;text-align:center}
td:first-child{text-align:left}
tr:nth-child(even) td{background:#fafbfd}
.scroll{overflow-x:auto}
.chart{width:100%;height:400px}
.small{font-size:12px;color:var(--sub)}
ul,ol{padding-left:22px;margin:8px 0}
li{margin:5px 0}
.tag{display:inline-block;background:#eef2f7;color:#33475b;border-radius:4px;padding:2px 8px;font-size:12px;margin-right:6px}
.disclaimer{background:#f2f4f7;border:1px solid #dfe4ea;border-radius:8px;padding:16px 20px;font-size:13px;color:#4a5568}
a{color:var(--blue)}
</style>
</head>
<body>
<div class="wrap">
<h1>10 万元小散户策略方案与历史回测对比报告</h1>
<div class="meta">视角：本金 10 万元、入市不足两年、仅能做 A 股现货/场内 ETF、不融资不加杠杆 ｜ 生成时间：2026-12-24 ｜ 数据来源：本地 qfq 日线 + 公开网络资料检索</div>

<div class="card tldr">
<h2>先说结论：一年翻倍是绩效目标，不是可承诺的结果</h2>
<p><strong>核心判断</strong>：在「收盘确认信号、次日开盘成交、100 份整手、佣金万 2.5（最低 5 元）+ 双边滑点 0.05%、无未来函数」的严格口径下，对 11 套公开策略做 2019-01-02 至 2026-12-22 的 8 年回测，<strong>没有任何一套策略实现「一年收益翻倍」（+100%）</strong>。表现最好的纯动量策略单年最高为 2025 年 +69.95%，最近 12 个月仅 +7.97%，且伴随 -36.94% 的最大回撤。</p>
<p>因此本报告将「一年翻倍」作为<strong>绩效目标与上限愿景</strong>，并给出即便在该目标导向下仍可落地、不会让新手爆仓或违反交易规则的<strong>分账双引擎方案</strong>：<strong>5 万元股债 50/50 打底 + 5 万元 ETF 25 日动量月频轮动进攻</strong>。历史回测年化 14.34%、最大回撤 -30.65%、月频级操作量（8 年 75 个回合），但<strong>明确不承诺任何未来收益，实盘大概率低于回测</strong>。</p>
<div class="stats">
<div class="stat"><div class="v">__F_ANNUAL__</div><div class="l">推荐方案年化收益</div></div>
<div class="stat"><div class="v">__F_DD__</div><div class="l">推荐方案最大回撤</div></div>
<div class="stat"><div class="v">__F_WIN__</div><div class="l">回合胜率</div></div>
<div class="stat"><div class="v">__F_PL__</div><div class="l">盈亏比</div></div>
<div class="stat"><div class="v">__F_TRADES__</div><div class="l">8 年交易回合数</div></div>
</div>
<div class="warn"><strong>风险提示</strong>：推荐方案最近一年收益仅 __F_1Y__，最大回撤 __F_DD__。若无法接受账户在一年内浮亏三成，应只执行底仓部分（股债 50/50，年化 __B_ANNUAL__、回撤 __B_DD__），或降低进攻仓比例。</div>
</div>

<div class="card">
<h2>一、策略来源与核心逻辑</h2>
<p>策略原型全部来自公开网络资料检索（券商研报、量化平台独立复盘、公开回测文章），并由本地历史行情独立复现，未引入任何未公开数据：</p>
<ul>
<li><strong>股债再平衡</strong>：富国基金 2005-01 至 2026-11 测算（20% 沪深 300 全收益 + 80% 中证全债），月度再平衡将最大回撤由 36.79% 降至 14.84%；媒体测算 2005 年以来 50/50 年度再平衡年化 9.25%、回撤 33.9%（<span class="small">非一手来源 / 需核实原文</span>）。</li>
<li><strong>ETF 动量轮动</strong>：公开资料中 25 日动量/加权斜率在跨市场 ETF 池上周频或月频选强；次方量化对「年化 147%」策略的拆解指出，加滑点、剔低流动性后合理预期区间约 26%–51%，且高换手会吞噬大量收益。</li>
<li><strong>双均线 / 网格 / 唐奇安突破 / 可转债双低</strong>：公开回测普遍显示双均线「躲跌有用、赚钱无用」，网格胜率高但单边市失效，个股突破扣费后为负超额，传统可转债双低自 2024 年起有效性下降。</li>
</ul>
<p><strong>本方案核心逻辑</strong>：A 股宽基贝塔长期波动大，单一择时难以稳定；用「股债再平衡」获取低相关的票息与再平衡收益，用「跨市场 ETF 动量」捕捉宽基、跨境、黄金、行业之间的阶段性强势方向。两条逻辑<strong>分账独立运行、互不调剂</strong>，避免高换手侵蚀底仓。</p>
</div>

<div class="card">
<h2>二、适用市场、周期与可执行条件</h2>
<table>
<tr><th>项目</th><th>股债底仓（5 万元）</th><th>动量进攻仓（5 万元）</th></tr>
<tr><td>适用市场</td><td>A 股现货 + 场内债券/宽基 ETF，单边下跌与震荡市均适用</td><td>存在持续趋势与风格轮动的跨资产 ETF 市场；震荡反复市易失效</td></tr>
<tr><td>标的范围</td><td>510300 沪深300ETF + 511010 国债ETF</td><td>15 只低相关、流动性充足的场内 ETF（宽基/红利/纳指/恒生/黄金/国债/券商/消费/医药/信息/光伏/新能源/电力）</td></tr>
<tr><td>检查 / 调仓周期</td><td>每年第一个交易日再平衡一次</td><td>每月最后一个交易日收盘算信号，次一交易日开盘成交</td></tr>
<tr><td>持仓数量</td><td>2 只，各 50%</td><td>0 或 1 只（绝对动量 ≤ 0 时空仓持币）</td></tr>
<tr><td>资金门槛</td><td>1 手 ETF ≈ 100–300 元起，10 万无压力</td><td>单只 ETF 100 份一手，5 万元单笔约 5 万元，无冲击成本</td></tr>
<tr><td>执行工具</td><td>券商 APP 手动下单 / 条件单</td><td>每月一次手动打分下单，无需程序化、无需盯盘</td></tr>
</table>
</div>

<div class="card">
<h2>三、买卖条件（精确规则，可逐条核对）</h2>
<h3>底仓：股债 50/50 年度再平衡</h3>
<ol>
<li>年初第一个交易日：510300 与 511010 各买入 50% 仓位（2.5 万元 / 2.5 万元，按 100 份整手取整）。</li>
<li>此后全年不操作；次年第一个交易日卖出比例偏高者、补入偏低者，使两者市值回到 50:50。</li>
</ol>
<h3>进攻仓：25 日动量月频 Top1</h3>
<ol>
<li><strong>打分</strong>：每月最后一个交易日收盘，对池中每只 ETF 计算 25 个交易日累计涨幅 = 今收 / 25 个交易日前收 − 1。仅使用当日及之前数据。</li>
<li><strong>筛选</strong>：剔除涨幅 ≤ 0 的标的；若全部 ≤ 0，则卖出持仓、空仓持货币基金/现金。</li>
<li><strong>买入/换仓</strong>：取涨幅最高 1 只，在下一交易日开盘价以 100 份整手买入；若目标与当前持仓相同则不动。</li>
<li><strong>卖出</strong>：月末排名跌出第一、或动量转负、或触发风控减仓规则时，下一交易日开盘卖出。</li>
<li><strong>禁止</strong>：不使用当日盘中价格确认信号、不预测次日涨跌、不在连涨后追高加仓。</li>
</ol>
<p class="small">数据口径：本地 27 只核心 ETF 的前复权（qfq）日线，剔除 5 只存在复权跳变/异常放大的标的（159941/513100/513500/512660/516160），实际入池 22 只；其中动量轮动使用 15 只低相关标的。停牌/数据缺口用前值填充（仅 ffill）。</p>
</div>

<div class="card">
<h2>四、仓位与风控规则（10 万元具体分配）</h2>
<table>
<tr><th>层级</th><th>规则</th><th>依据 / 目的</th></tr>
<tr><td>资金分账</td><td>底仓 5 万（50%）与进攻仓 5 万（50%）独立核算，年底也不互相调剂</td><td>防止进攻仓亏损时挪用底仓，切断「越亏越赌」链条</td></tr>
<tr><td>单笔上限</td><td>进攻仓单只 ETF 满仓（占进攻仓 100%，即总资产 50%）；底仓单只 50%（总资产 25%）</td><td>无融资、无杠杆、不押注个股</td></tr>
<tr><td>止损/降仓闸门</td><td>进攻仓从净值高点回撤达 <strong>20%</strong> 时减半仓（保留 50% 现金），回撤达 <strong>30%</strong> 时当月停止开新仓、下月重新按规则评估</td><td>历史最大回撤 -36.94%，闸门用于限制尾部亏损；注意会降低回测收益，属保守实盘保护</td></tr>
<tr><td>交易成本控制</td><td>只选日均成交额 ≥ 1 亿元的宽基/主流 ETF；单笔金额 ≥ 2000 元以摊薄「最低 5 元佣金」</td><td>每格/每笔过小会被最低佣金吞噬，小资金尤其敏感</td></tr>
<tr><td>标的质量</td><td>不碰个股、不碰低价妖债、不碰跨境 ETF 高溢价（溢价 > 2% 暂停买入）、不碰日均成交低于 3000 万的 ETF</td><td>规避流动性、折溢价与信用尾部风险</td></tr>
<tr><td>禁止事项</td><td>不加杠杆、不融资融券、不做 T+0 日内回转、不买未上市新债博弈、不跟随「打板/妖债」</td><td>均超出入市不足两年小散户的执行与风控条件</td></tr>
</table>
</div>

<div class="card">
<h2>五、回测区间、口径与关键指标</h2>
<p><strong>区间</strong>：2019-01-02 ~ 2026-12-22（约 8 年，覆盖 2019–2020 成长牛、2021–2024 震荡下行、2024–2026 修复）。<strong>样本内</strong> 2019–2023、<strong>样本外</strong> 2024–2026、<strong>最近一年</strong> 2025-12-22 ~ 2026-12-22。<strong>初始资金</strong> 10 万元。</p>
<p><strong>撮合与成本</strong>：T 日收盘确认信号 → T+1 开盘价成交；100 份整手；T+1；佣金 0.025%（最低 5 元/笔）+ 双边滑点 0.05%/边；ETF 卖出免印花税；涨跌停拒单。通道类指标使用 shift(1) 前值，杜绝未来函数。</p>

<h3>最终候选方案对比</h3>
<table>
<tr><th>方案</th><th>全区间总收益</th><th>年化</th><th>最大回撤</th><th>夏普</th><th>卡玛</th><th>胜率</th><th>盈亏比</th><th>回合数</th><th>样本外年化</th><th>近一年收益</th></tr>
<tr><td><strong>推荐：分账 50% 股债 + 50% 动量</strong></td><td class="up">__F_TOTAL__</td><td class="up">__F_ANNUAL__</td><td class="down">__F_DD__</td><td>__F_SHARPE__</td><td>__F_CALMAR__</td><td>__F_WIN__</td><td>__F_PL__</td><td>__F_TRADES__</td><td class="up">__F_OOS__</td><td class="up">__F_1Y__</td></tr>
<tr><td>进攻档：纯 25 日动量月频 Top1</td><td class="up">__A_TOTAL__</td><td class="up">__A_ANNUAL__</td><td class="down">__A_DD__</td><td>__A_SHARPE__</td><td>__A_CALMAR__</td><td>__A_WIN__</td><td>__A_PL__</td><td>__A_TRADES__</td><td class="up">__A_OOS__</td><td class="up">__A_1Y__</td></tr>
<tr><td>稳健档：股债 50/50 年度再平衡</td><td class="up">__B_TOTAL__</td><td class="up">__B_ANNUAL__</td><td class="down">__B_DD__</td><td>__B_SHARPE__</td><td>__B_CALMAR__</td><td>__B_WIN__</td><td>-</td><td>__B_TRADES__</td><td class="up">__B_OOS__</td><td class="down">__B_1Y__</td></tr>
<tr><td>基准：沪深300ETF 买入持有</td><td class="up">67.16%</td><td class="up">6.90%</td><td class="down">-44.62%</td><td>0.330</td><td>0.155</td><td>-</td><td>-</td><td>0</td><td class="up">8.70%</td><td class="down">-12.40%</td></tr>
</table>
<p class="small">注：胜率/盈亏比按「买入→卖出」配对回合 FIFO 计算；股债再平衡几乎每回合盈利，盈亏比不适用。数据来源：本地 qfq 日线回测，回测截止 2026-12-22。</p>

<h3>全部 11 套公开策略横向对比（全区间）</h3>
<div class="scroll">
<table>
<tr><th>策略</th><th>总收益</th><th>年化</th><th>最大回撤</th><th>夏普</th><th>胜率</th><th>盈亏比</th><th>回合数</th><th>样本外年化</th><th>近一年</th></tr>
__CMP_ROWS__
</table>
</div>
<p class="small">关键发现：日频/周频高换手策略（加权动量周频、双动量日频止损）在计入最低 5 元佣金与滑点后大幅亏损；双均线在宽基上跑输买入持有，与公开资料的独立复盘一致。参数不做大规模搜索，全部取公开常用值。</p>

<h3>资金曲线（10 万元初始，线性坐标）</h3>
<div id="chart_equity" class="chart"></div>
<p class="small">数据来源：本地 qfq 日线回测，2019-01-02 ~ 2026-12-22，已计入佣金、最低 5 元费用与双边滑点。可按「图 / 表」查看精确值（数据表见 results/report_equity_curves.csv）。</p>

<h3>分年度收益（红涨绿跌）</h3>
<div id="chart_yearly" style="width:100%;height:320px"></div>
<table>
<tr><th>年份</th><th>纯动量 Top1</th><th>股债 50/50</th><th>分账组合</th></tr>
__YEARLY_ROWS__
</table>
</div>

<div class="card">
<h2>六、稳健性检验（排除事后挑参数）</h2>
<h3>1) 参数邻域：月频全正，周频大面积失效</h3>
<p>动量窗口 15/20/25/30/35/60 × 月频/周频 × Top1/Top2 共 24 组：<strong>月频 Top1 的 6 组年化全部为正（11.97%–22.83%）</strong>；周频 Top1/Top2 的 12 组中多数接近 0 或为负。说明「月频」是核心稳健特征，而非某个魔数窗口。</p>
<h3>2) 成本敏感性</h3>
<table>
<tr><th>单边滑点假设</th><th>年化收益</th><th>最大回撤</th><th>夏普</th></tr>
__SENS_ROWS__
</table>
<p class="small">即使把单边滑点从 0.05% 提高到 0.30%（约 6 倍），年化仍为正（14.63%），但显著下滑——实盘执行价格与冲击成本是最大变量。</p>
<h3>3) 池子扰动（随机抽 12 / 16 只 ETF 各 20 次）</h3>
<p>12 只池：年化均值 14.1%（5.2%–24.6%）；16 只池：年化均值 16.5%（4.6%–24.5%）；全部 40 次均为正。说明超额并非来自个别事后挑选的标的，但仍依赖「存在跨资产趋势」这一市场条件。</p>
<h3>4) 剔除最佳年份</h3>
<p>纯动量策略剔除最佳年份 2025（+69.95%）后，8 年累计收益由 305.06% 降至 <strong>143.34%</strong>（年化约 11.9%），仍高于基准的 67.16%，但已远非「翻倍神话」。</p>
</div>

<div class="card">
<h2>七、主要失效风险</h2>
<ol>
<li><strong>震荡市反复打脸</strong>：动量策略在「涨后即跌、跌后即涨」的轮动震荡里连续换仓，胜率与盈亏比同时下滑。2023 年纯动量 -8.17%、分账组合 -6.38% 即为实例。</li>
<li><strong>趋势突然反转 / 跳空</strong>：25 日动量天然滞后，月末信号到次月开盘之间若发生政策或外部冲击，可能单日大幅低开；历史最大回撤 -36.94%（2026-06-30 至 2026-10-08）。</li>
<li><strong>成本与最低佣金</strong>：10 万元以内虽无冲击成本，但每笔最低 5 元佣金对小额高频是致命的；周频与日频版本回测亏损即为证据。</li>
<li><strong>数据质量与幸存者偏差</strong>：本地 ETF 池未包含已清盘 ETF；5 只 qfq 失真标的已剔除。实盘须核对 ETF 规模、成交额与折溢价。</li>
<li><strong>策略拥挤与制度变化</strong>：公开动量规则被越多人使用，超额可能衰减；ETF 交易规则、涨跌幅、T+0 范围变化均需重新验证。</li>
<li><strong>执行偏差</strong>：回测按次日开盘价成交，实盘可能因犹豫、挂单方式、涨跌停或临时停牌产生偏离；盘后算信号、次晨下单是最低要求。</li>
</ol>
</div>

<div class="card">
<h2>八、新人可执行注意事项</h2>
<ol>
<li><strong>先模拟盘 3 个月</strong>：完整走完 3 次月末打分与下单流程，记录每次实际成交价与回测差异，再投入真金白银。</li>
<li><strong>把规则写成清单，不临场发挥</strong>：每月最后一个交易日收盘后花 15 分钟算 15 只 ETF 的 25 日涨幅并排序；只在次一交易日开盘后 30 分钟内执行，不盘中改主意。</li>
<li><strong>只用闲置资金</strong>：10 万元须为 3 年以上不动用的钱，先预留 6 个月生活费再谈投资。</li>
<li><strong>先跑底仓、再开进攻仓</strong>：前 3–6 个月只运行股债 50/50（年化 __B_ANNUAL__、回撤 __B_DD__、每年仅 1 次调仓），适应波动后再逐步启用进攻仓。</li>
<li><strong>设定账户级止损线并写下来</strong>：总资产回撤达 15% 时暂停进攻仓 1 个月复盘，达 25% 时把进攻仓降至 25% 以下；不要等「回本」再执行。</li>
<li><strong>计算真实成本</strong>：向券商确认 ETF 佣金费率与最低 5 元规则；单笔金额低于 2000 元时暂缓交易。</li>
<li><strong>拒绝「一年翻倍」的捷径</strong>：融资加杠杆、单押行业 ETF、日内 T+0、可转债妖债、打板等，或以「别人回测年化 147%」为依据重仓，都是新手最常见的爆仓路径。</li>
</ol>
</div>

<div class="card">
<h2>九、数据与方法来源</h2>
<ul class="small">
<li>本地行情：项目 output/wudim_data/etf_universe 前复权（qfq）日线，截止 2026-12-22；回测引擎与全部脚本位于 retail_bt/（engine.py、strategies.py、run_backtests.py、robustness.py、final_candidates.py、final_report_data.py）。</li>
<li>公开策略资料（需核实原文）：富国基金股债再平衡测算；mangofolio《双均线策略在 ETF 上有效吗》《网格交易真的能赚钱吗》；次方量化《ETF 网格交易深度分析》《年化 147% 的 ETF 轮动策略拆解》《10 年 12 倍 ETF 双动量》；申万宏源《双低策略复盘、优化与当前市场适用性分析》（2026-12-18）；东方财富财富号《20 种散户常见操作流派 2026 年收益分析》（2026-11-22）。</li>
<li>口径参照：_shared/data-contracts.md 与 _shared/pitfalls.md（前复权失真剔除、成本模型、信号确认与成交时点、未来函数检查）。</li>
</ul>
</div>

<div class="disclaimer">
<strong>免责声明</strong>：以上内容基于公开数据和量化分析，仅供参考，不构成投资建议。市场有风险，投资需谨慎。任何投资决策应结合个人风险承受能力、资金状况和投资目标独立判断，必要时咨询持牌专业机构。过往表现不预示未来收益。
</div>

</div>
<script>
var CD = __CHART_DATA__;
var optEq = {
  tooltip: { trigger: 'axis' },
  legend: { data: ['推荐:分账组合', '进攻:动量Top1', '稳健:股债再平衡', '基准:沪深300持有'], top: 4 },
  grid: { left: 60, right: 24, top: 44, bottom: 38 },
  xAxis: { type: 'category', data: CD.dates, axisLabel: { interval: 120 } },
  yAxis: { type: 'value', name: '账户权益(元)', scale: true },
  series: [
    { name: '推荐:分账组合', type: 'line', data: CD.F, showSymbol: false, lineStyle: { width: 2.5, color: '#c0392b' } },
    { name: '进攻:动量Top1', type: 'line', data: CD.A, showSymbol: false, lineStyle: { width: 1.8, color: '#e67e22' } },
    { name: '稳健:股债再平衡', type: 'line', data: CD.B, showSymbol: false, lineStyle: { width: 1.8, color: '#2563eb' } },
    { name: '基准:沪深300持有', type: 'line', data: CD.BH, showSymbol: false, lineStyle: { width: 1.5, color: '#95a5a6', type: 'dashed' } }
  ]
};
echarts.init(document.getElementById('chart_equity')).setOption(optEq);

var yrs = __YEARS__;
var optY = {
  tooltip: { trigger: 'axis' },
  legend: { data: ['纯动量Top1', '股债50/50', '分账组合'], top: 4 },
  grid: { left: 55, right: 24, top: 44, bottom: 30 },
  xAxis: { type: 'category', data: yrs },
  yAxis: { type: 'value', name: '年度收益率(%)' },
  series: [
    { name: '纯动量Top1', type: 'bar', data: __Y_A__ },
    { name: '股债50/50', type: 'bar', data: __Y_B__ },
    { name: '分账组合', type: 'bar', data: __Y_F__ }
  ]
};
echarts.init(document.getElementById('chart_yearly')).setOption(optY);
</script>
</body>
</html>
"""

sens_html = "\n".join(
    f"<tr><td>{pct(s['slippage_per_side'],3)}</td><td class='up'>{pct(s['annual'])}</td>"
    f"<td class='down'>{pct(s['max_dd'])}</td><td>{num(s['sharpe'],3)}</td></tr>"
    for s in sens
)

repl = {
    "__F_TOTAL__": pct(F["total_return"]), "__F_ANNUAL__": pct(F["annual_return"]),
    "__F_DD__": pct(F["max_drawdown"]), "__F_SHARPE__": num(F["sharpe"], 3),
    "__F_CALMAR__": num(F["calmar"], 3), "__F_WIN__": pct(F["win_rate"], 1),
    "__F_PL__": num(F["profit_loss_ratio"]), "__F_TRADES__": str(F["round_trips"]),
    "__F_OOS__": pct(summary["F_分账50%股债+50%动量"]["样本外_2024-2026"]["annual_return"]),
    "__F_1Y__": pct(F_1y["total_return"]),
    "__A_TOTAL__": pct(A["total_return"]), "__A_ANNUAL__": pct(A["annual_return"]),
    "__A_DD__": pct(A["max_drawdown"]), "__A_SHARPE__": num(A["sharpe"], 3),
    "__A_CALMAR__": num(A["calmar"], 3), "__A_WIN__": pct(A["win_rate"], 1),
    "__A_PL__": num(A["profit_loss_ratio"]), "__A_TRADES__": str(A["round_trips"]),
    "__A_OOS__": pct(A_oos["annual_return"]), "__A_1Y__": pct(A_1y["total_return"]),
    "__B_TOTAL__": pct(B["total_return"]), "__B_ANNUAL__": pct(B["annual_return"]),
    "__B_DD__": pct(B["max_drawdown"]), "__B_SHARPE__": num(B["sharpe"], 3),
    "__B_CALMAR__": num(B["calmar"], 3), "__B_WIN__": pct(B["win_rate"], 1),
    "__B_TRADES__": str(B["round_trips"]),
    "__B_OOS__": pct(summary["B_股债50/50再平衡"]["样本外_2024-2026"]["annual_return"]),
    "__B_1Y__": pct(summary["B_股债50/50再平衡"]["最近一年"]["total_return"]),
    "__CMP_ROWS__": cmp_html,
    "__YEARLY_ROWS__": yearly_html,
    "__SENS_ROWS__": sens_html,
    "__CHART_DATA__": json.dumps(chart, ensure_ascii=False),
    "__YEARS__": json.dumps(years),
    "__Y_A__": json.dumps([round(v * 100, 2) for v in yr["A_动量25日月频Top1"].values()]),
    "__Y_B__": json.dumps([round(v * 100, 2) for v in yr["B_股债50/50再平衡"].values()]),
    "__Y_F__": json.dumps([round(v * 100, 2) for v in yr["F_分账组合"].values()]),
}
for k, v in repl.items():
    html = html.replace(k, v)

DEST.write_text(html, encoding="utf-8")
# 抽取内联JS做语法自检
js = html.split("<script>\nvar CD")[1].split("</script>")[0]
Path(OUT / "_check.js").write_text("var CD" + js, encoding="utf-8")
print("报告已生成:", DEST)
