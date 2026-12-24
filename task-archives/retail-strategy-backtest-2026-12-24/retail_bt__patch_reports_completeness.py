#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对三份已交付回测报告做完整性补齐：
- 不改动任何已确认的回测指标、图表数据、原有章节编号与样式；
- 直接修正两处事实性不完整（动量池实际 11 只、筛选报告 46 组与 B1 基准）；
- 在免责声明前追加统一样式的「附：输入/输出/约束/边界/验收与待确认项」附录；
- 生成集中汇总《回测信息完整性审查与待确认项汇总.md》。
"""
import re
from pathlib import Path

ROOT = Path(__file__).parent.parent
BT = ROOT / "retail_bt"


def table(headers, rows):
    th = "".join(f"<th>{h}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>"


def appendix(title, inputs, outputs, constraints, boundaries, acceptance, pending, extra_notes=""):
    return f"""
<div class="card">
<h2>{title}</h2>
<div class="note"><strong>补充说明范围</strong>：本节仅补齐背景、输入输出、约束条件、边界情况、验收标准与待确认项；原有章节编号、已确认回测指标、图表与结论均保持不变。占位符 <code>【待确认：…】</code> 表示无法由本地数据或已核实资料确定的信息，未作推测填充。</div>
<h3>1. 输入</h3>
{inputs}
<h3>2. 输出</h3>
{outputs}
<h3>3. 约束条件</h3>
{constraints}
<h3>4. 边界情况与已知偏差</h3>
<ul>{''.join(f'<li>{x}</li>' for x in boundaries)}</ul>
<h3>5. 验收标准（可复核）</h3>
{acceptance}
<h3>6. 待确认项汇总</h3>
<ol>{''.join(f'<li>{x}</li>' for x in pending)}</ol>
{extra_notes}
</div>
"""


# ---------------- 主报告 ----------------
def patch_main():
    p = ROOT / "小资金散户策略方案与回测报告.html"
    t = p.read_text(encoding="utf-8")

    # 事实修正：动量轮动实际参与 11 只，而非 15 只
    old = "15 只低相关、流动性充足的场内 ETF（宽基/红利/纳指/恒生/黄金/国债/券商/消费/医药/信息/光伏/新能源/电力）"
    new = "11 只实际入池的低相关场内 ETF（宽基/中证500/深红利/恒生/黄金/国债/券商/消费/信息/光伏/电力；定义池 15 只，其中 4 只因 qfq 失真被剔除）"
    assert old in t, "主报告动量池描述未匹配"
    t = t.replace(old, new)

    old2 = "实际入池 22 只；其中动量轮动使用 15 只低相关标的。停牌/数据缺口用前值填充（仅 ffill）。"
    new2 = ("实际入池 22 只；动量轮动定义池（`ROTATION_POOL`）15 只，其中 159941/513500/512660/516160 因 qfq 失真剔除，"
            "<strong>实际参与 11 只</strong>：510300 沪深300、159922 中证500、159905 深红利、159920 恒生、518880 黄金、"
            "511010 国债、512000 券商、159928 消费、159939 信息技术、515790 光伏、159611 电力。停牌/数据缺口用前值填充（仅 ffill）。")
    assert old2 in t, "主报告数据口径段未匹配"
    t = t.replace(old2, new2)

    # 两表口径差异补注
    anchor = "注：胜率/盈亏比按「买入→卖出」配对回合 FIFO 计算；股债再平衡几乎每回合盈利，盈亏比不适用。数据来源：本地 qfq 日线回测，回测截止 2026-12-22。"
    add = (anchor + "<br><strong>两表口径说明（补充）</strong>：上表「最终候选方案对比」由 <code>final_report_data.py</code> 产出，"
           "下表「全部 11 套公开策略横向对比」由 <code>run_backtests.py</code> 产出；两处生成时点与引擎再平衡阈值版本不同，"
           "同一名称策略数值存在差异（股债 50/50：54.06%/4 回合 vs 51.51%/6 回合；沪深300买入持有年化：6.90% vs 6.93%）。"
           "本报告结论以「最终候选方案对比」为准，不混用两表数值；【待确认：是否以统一引擎版本重跑全部 11 套策略以消除两表口径差异】。")
    assert anchor in t, "主报告表注未匹配"
    t = t.replace(anchor, add)

    app = appendix(
        "附：输入、输出、约束、边界与验收标准（完整性补充）",
        table(["输入项", "内容"], [
            ["原始行情", "<code>output/wudim_data/etf_universe/</code> 27 只核心 ETF 的前复权（qfq）日线，字段 <code>date/open/high/low/close/volume</code>；区间 2019-01-02 ~ 2026-12-22"],
            ["清洗规则", "跳过中文表头 raw 文件；剔除 5 只 qfq 失真标的（159941/513100/513500/512660/516160）；实际入池 22 只，动量轮动实际参与 11 只（见第三节）"],
            ["公开资料", "第九节所列券商研报、量化平台复盘与公开回测文章；其中标注「非一手来源/需核实原文」者未作一手核验"],
        ]),
        table(["输出项", "路径"], [
            ["HTML 报告", "<code>小资金散户策略方案与回测报告.html</code>"],
            ["回测脚本", "<code>retail_bt/engine.py</code>、<code>data.py</code>、<code>strategies.py</code>、<code>run_backtests.py</code>、<code>robustness.py</code>、<code>final_candidates.py</code>、<code>final_report_data.py</code>、<code>build_report.py</code>"],
            ["结果与图表数据", "<code>retail_bt/results/strategy_metrics.json</code>、<code>strategy_comparison.csv</code>、<code>equity_curves.csv</code>、<code>robustness_report.json</code>、<code>final_candidates_metrics.json</code>、<code>final_equity_curves.csv</code>、<code>final_summary.json</code>、<code>chart_data.json</code>、<code>report_equity_curves.csv</code>、<code>A_momentum_trades.csv</code>"],
        ]),
        "<ul><li><strong>资金与权限</strong>：本金 10 万元、入市不足两年；仅 A 股现货与场内 ETF，不融资融券、不加杠杆、不参与期权/可转债/港股通/北交所（适当性门槛不满足）。</li>"
        "<li><strong>成本模型</strong>：佣金 0.025%（最低 5 元/笔）+ 双边滑点 0.05%/边；ETF 卖出免印花税；100 份整手；T+1；涨跌停拒单；权重偏差 &lt;3% 不调仓。</li>"
        "<li><strong>无未来函数</strong>：T 日收盘确认信号、T+1 开盘成交；通道类指标使用 shift(1)；停牌/数据缺口仅 ffill，绝不 bfill。</li></ul>",
        [
            "绝对动量 ≤ 0 时进攻仓空仓持币；全部候选为负时无持仓；月度调仓只在每月最后一个交易日收盘算信号。",
            "单笔金额低于 2000 元时「最低 5 元佣金」占比显著，回测已计入但实盘需向券商确认真实费率。",
            "回测未包含 ETF 规模、管理费/托管费、跟踪误差与 IOPV 折溢价；实盘跨境 ETF 溢价 &gt;2% 暂停买入为执行建议，非回测规则。",
            "本地 ETF 池不含已清盘标的，存在幸存者偏差；5 只 qfq 失真标的已剔除，但复权口径变更仍需复核。",
            "回测数据截止 2026-12-22，与报告生成日 2026-12-24 之间存在 2 个自然日未覆盖。",
            "两表口径差异已在「最终候选方案对比」表下注明；样本内 2019–2023、样本外 2024–2026、最近一年 2025-12-22 ~ 2026-12-22。",
        ],
        table(["检查项", "验收标准", "当前状态"], [
            ["区间与划分", "全区间 2019-01-02 ~ 2026-12-22，样本内/样本外/近一年明确", "满足"],
            ["无未来函数", "信号 T 日收盘、成交 T+1 开盘、指标 shift(1)、仅 ffill", "满足（代码审查）"],
            ["成本完整性", "佣金+最低 5 元+双边滑点+ETF 免印花税+整手+涨跌停拒单", "满足"],
            ["指标可复算", "<code>final_summary.json</code> 与 HTML 关键指标一致", "满足"],
            ["图表脚本", "内联 JS 通过 <code>node --check</code>", "满足"],
            ["跨表口径一致", "同名称策略在两表中数值应一致", "【待确认：存在差异，见表下口径说明】"],
            ["数据时效", "回测截止日覆盖当前交易日", "【待确认：截止 2026-12-22，未覆盖 12-23/12-24】"],
        ]),
        [
            "【待确认：券商实际 ETF 佣金费率与单笔最低收费（回测按 0.025%/最低 5 元假设）】",
            "【待确认：实盘 ETF 规模、费率、跟踪误差与 IOPV 折溢价（本地无历史面板，回测未纳入）】",
            "【待确认：第九节标注「非一手来源/需核实原文」的公开资料原文与数值】",
            "【待确认：两表同策略口径差异是否需以统一引擎版本重跑全部 11 套策略】",
            "【待确认：2026-12-22 之后（12-23、12-24）的行情增量更新】",
            "【待确认：Windows 每日 09:30 计划任务是否已由用户在沙箱外运行 <code>register_daily_sync_task.py</code> 完成注册】",
            "【待确认：用户账户实际可承受最大回撤，以及是否启用进攻仓/卫星仓】",
        ],
    )
    anchor = '<div class="disclaimer">'
    assert anchor in t
    t = t.replace(anchor, app + "\n" + anchor, 1)
    p.write_text(t, encoding="utf-8")
    print("patched main:", p.name)


# ---------------- 个股报告 ----------------
def patch_stock():
    p = ROOT / "A股个股激进策略回测与稳健性报告.html"
    t = p.read_text(encoding="utf-8")

    old = "最差单笔回合浮亏 -142,306 元（绝对金额，出现在权益已增长后）"
    new = "最差单笔回合浮亏 -142,306 元（绝对金额，出现在权益已增长后，非相对初始 10 万元本金的百分比亏损）"
    assert old in t
    t = t.replace(old, new)

    app = appendix(
        "附：输入、输出、约束、边界与验收标准（完整性补充）",
        table(["输入项", "内容"], [
            ["原始行情", "<code>output/wudim_data/mainboard_stocks/*_daily.csv</code> 3193 只主板 A 股前复权日线（Baostock 口径，含 <code>date/code/open/high/low/close/volume/adjustflag</code>）；<code>universe/universe_mainboard.json</code> 提供名称与 ST 标识"],
            ["清洗规则", "剔除 ST/*ST/退市、上市不足 800 交易日、起止日期异常、qfq 失真、近 250 日中位成交额 &lt;3000 万、停牌比例 &gt;5%，保留 1635 只"],
            ["辅助行情", "<code>practical_data/000300_index.csv</code>（沪深300择时）、<code>etf_universe</code>（B0/B1 同区间 ETF 基准）"],
            ["区间", "2021-01-04 ~ 2026-12-22，共 1447 个交易日；预热与评估区间一致"],
        ]),
        table(["输出项", "路径"], [
            ["HTML 报告", "<code>A股个股激进策略回测与稳健性报告.html</code>"],
            ["回测脚本", "<code>retail_bt/engine.py</code>（含 <code>is_etf</code> 印花税与跌停拒卖扩展）、<code>stock_data.py</code>、<code>stock_aggressive.py</code>、<code>stock_robustness.py</code>、<code>build_stock_report.py</code>"],
            ["结果与曲线", "<code>retail_bt/results/stock_aggressive_report.json</code>、<code>stock_aggressive_equity_curves.csv</code>、<code>stock_robustness_report.json</code>"],
        ]),
        "<ul><li><strong>资金与权限</strong>：10 万元本金、入市不足两年；仅主板 A 股与场内 ETF 现货，无融资、无杠杆、无期权/可转债/港股通。</li>"
        "<li><strong>成本模型</strong>：佣金 0.025%（最低 5 元/笔）+ 双边滑点 0.05%/边 + <strong>股票卖出印花税 0.1%</strong>（ETF 免）；100 股整手；T+1；开盘涨停（≥前收×1.095）拒买、跌停（≤前收×0.905）拒卖；权重偏差 &lt;3% 不调仓。</li>"
        "<li><strong>无未来函数</strong>：T 日收盘确认信号、T+1 开盘成交；缺失值仅 ffill。</li></ul>",
        [
            "按当前名称一次性剔除 ST/退市属于事后不可得信息，构成幸存者偏差，回测结果应视为乐观上界（正文第一节已声明）。",
            "退市个股历史行情是否完整、【待确认：退市股数据完备性】；T+1 制度下无法当日止损，单票黑天鹅无法靠止损单规避。",
            "滚动 1 年翻倍率基于 1195 个滚动 252 交易日窗口计算；样本内 2021–2023、样本外 2024–2026 仅检验时间泛化，不能排除参数挑选偏差。",
            "S11 参数邻域呈尖锐单峰（18 日 +78.3%、20 日 +543.6%、22 日 -1.4%），属脆弱高收益，不应作为稳定方案。",
            "回测按开盘价成交，实盘涨跌停/停牌/冲击成本会产生偏离；数据截止 2026-12-22，未覆盖 12-23/12-24。",
        ],
        table(["检查项", "验收标准", "当前状态"], [
            ["池规模与区间", "3193 只原始 → 1635 只清洗后；2021-01-04 ~ 2026-12-22（1447 交易日）", "满足"],
            ["成本完整性", "佣金+最低 5 元+双边滑点+股票卖出印花税 0.1%+涨跌停拒买/拒卖", "满足"],
            ["无未来函数", "信号 T 日收盘、成交 T+1 开盘、仅 ffill", "满足（代码审查）"],
            ["稳健性覆盖", "参数邻域 + 成本敏感性 + 随机池扰动 + 样本内外 + 买入次日跳变核查", "满足"],
            ["指标可复算", "<code>stock_aggressive_report.json</code> 与 HTML 表格一致", "满足"],
            ["图表脚本", "内联 JS 通过 <code>node --check</code>", "满足"],
            ["数据时效", "回测截止日覆盖当前交易日", "【待确认：截止 2026-12-22，未覆盖 12-23/12-24】"],
        ]),
        [
            "【待确认：ST/*ST 名单的时点口径与退市股历史数据完备性（当前按最新名称一次性剔除，含事后信息）】",
            "【待确认：实盘冲击成本、涨跌停无法成交比例与 0.05%/边滑点假设的偏离】",
            "【待确认：是否允许以不超过总资金 20%~30% 的卫星仓执行个股反转策略，以及 -30%/-40% 停机线是否由用户确认】",
            "【待确认：2026-12-22 之后（12-23、12-24）的行情增量更新】",
        ],
    )
    anchor = '<div class="card">\n<h2>八、数据来源与免责声明</h2>'
    assert anchor in t
    t = t.replace(anchor, app + "\n" + anchor, 1)
    p.write_text(t, encoding="utf-8")
    print("patched stock:", p.name)


# ---------------- 筛选报告 ----------------
def patch_screen():
    p = ROOT / "先筛选后回测_个股与ETF筛选方法实证报告.html"
    t = p.read_text(encoding="utf-8")

    app = appendix(
        "附：输入、输出、约束、边界与验收标准（完整性补充）",
        table(["输入项", "内容"], [
            ["ETF 原始池", "<code>output/wudim_data/etf_universe/</code> 1755 个 qfq 文件，清洗后 1284 只；按原始文件首日日期统一两批次 <code>volume</code> 单位（手→份）"],
            ["个股原始池", "<code>output/wudim_data/mainboard_stocks/</code> 3193 只主板股，静态清洗后 1635 只；<code>universe_mainboard.json</code> 提供名称与 ST 标识"],
            ["筛选与评估区间", "2021-01-04 ~ 2026-12-22；滚动窗口预热自 2020 年起，评估仅从 2021-01-04 开始；共 46 组（ETF 19 + 个股 25 + 基准 2）"],
            ["公开方法来源", "第一节所列东方财富/同花顺/华泰 ETF 六步框架、次方量化规则化建池、光大「流动性1500」、招商 19 因子库、聚宽多因子框架；阈值均为经验性/示例参数"],
        ]),
        table(["输出项", "路径"], [
            ["HTML 报告", "<code>先筛选后回测_个股与ETF筛选方法实证报告.html</code>"],
            ["回测脚本", "<code>retail_bt/screen_and_backtest.py</code>、<code>screened_robustness.py</code>、<code>screened_etf_robustness.py</code>、<code>build_screened_report.py</code>、<code>fix_b1_benchmark.py</code>"],
            ["结果与池规模", "<code>retail_bt/results/screened_report.json</code>（46 组）、<code>screened_equity_curves.csv</code>、<code>screened_pool_sizes.csv</code>、<code>screened_robustness_report.json</code>、<code>screened_etf_robustness_report.json</code>"],
        ]),
        "<ul><li><strong>资金与权限</strong>：10 万元本金、入市不足两年；仅现货，不融资融券、不做期权/可转债/港股通/北交所。</li>"
        "<li><strong>动态筛选约束</strong>：5 套 ETF 筛选器 + 5 套个股筛选器，每月仅用 T 日及之前行情更新候选池；不使用未来数据。</li>"
        "<li><strong>成本模型</strong>：佣金 0.025%（最低 5 元/笔）+ 双边滑点 0.05%/边；ETF 免印花税、股票卖出印花税 0.1%；100 份/股整手；T+1；涨跌停拒单；权重偏差 &lt;3% 不调仓。</li></ul>",
        [
            "ETF 规模、管理费/托管费、跟踪误差、折溢价（IOPV），以及个股 ROE/PE/PB/营收增速/机构持仓，本地均无历史面板，未纳入回测；强行使用会引入未来函数。",
            "个股按当前名称一次性剔除 ST/退市，存在幸存者偏差；ETF 池不含已清盘标的。",
            "三次数据纠错（成交量单位差 100 倍、滚动窗口负索引、筛选后压缩数组索引错位）已修正并重跑，报告全部数字为修正后结果。",
            "B1 基准已补正：原 <code>buy_hold()</code> 以预热日历首日建仓，导致评估区间内从未持仓、全 0.00%；现按评估日历首日建仓重算为 -16.51% / 年化 -3.10% / 回撤 -44.58% / 夏普 -0.172，与个股报告同区间 B1 完全一致。",
            "回测数据截止 2026-12-22，未覆盖 12-23/12-24；E3 全市场筛选收益高度集中在 2024–2025，样本内 2021–2023 仅 +0.44%。",
        ],
        table(["检查项", "验收标准", "当前状态"], [
            ["组合数量", "报告标题/KPI/结论与 JSON 结果条目数一致", "满足（46 组 = ETF 19 + 个股 25 + 基准 2）"],
            ["基准交叉验证", "B1 沪深300ETF持有与个股报告同区间 B1 数值一致", "满足（-16.51% / -3.10% / -44.58%）"],
            ["无未来函数", "筛选、打分仅用 T 日及之前行情；信号 T 日收盘、成交 T+1 开盘", "满足（代码审查）"],
            ["成本完整性", "佣金+最低 5 元+双边滑点+股票卖出印花税+整手+涨跌停拒单", "满足"],
            ["稳健性覆盖", "参数邻域 + 成本敏感性 + 随机池扰动 + 样本内外 + 剔除最佳年", "满足"],
            ["图表脚本", "内联 JS 通过 <code>node --check</code>", "满足"],
            ["数据时效", "回测截止日覆盖当前交易日", "【待确认：截止 2026-12-22，未覆盖 12-23/12-24】"],
        ]),
        [
            "【待确认：ETF 规模/费率/跟踪误差/IOPV 折溢价的历史面板来源，以及实盘下单前逐项核查】",
            "【待确认：个股财务数据（ROE/PE/PB/营收增速等）按实际公告日滞后使用的面板来源】",
            "【待确认：跨报告同名称策略的口径一致性（见主报告「两表口径说明」与待确认项）】",
            "【待确认：2026-12-22 之后（12-23、12-24）的行情增量更新】",
        ],
    )
    anchor = '<div class="card">\n<h2>八、数据与免责声明</h2>'
    assert anchor in t
    t = t.replace(anchor, app + "\n" + anchor, 1)
    p.write_text(t, encoding="utf-8")
    print("patched screen:", p.name)


def write_summary_md():
    content = """# 回测信息完整性审查与待确认项汇总

审查时间：2026-12-24 ｜ 审查对象：三份已交付回测报告及其结果文件 ｜ 原则：保持原有结构、格式与已确认指标不变，不编造无法确定的信息。

## 一、本次直接补齐 / 修正的内容

| 报告 | 位置 | 补齐 / 修正内容 |
|---|---|---|
| 小资金散户策略方案与回测报告.html | 二、适用市场表；三、数据口径段 | 动量轮动实际参与标的由「15 只」修正为「11 只」（定义池 15 只，159941/513500/512660/516160 因 qfq 失真剔除），并列出 11 只完整代码与名称 |
| 小资金散户策略方案与回测报告.html | 五、最终候选方案对比表下 | 补两表口径说明：与 11 套策略横向表的股债再平衡/沪深300持有数值差异及不混用原则 |
| A股个股激进策略回测与稳健性报告.html | 四、S11 代价与尾部 | 补注 -142,306 元为绝对金额，非相对初始 10 万元本金的百分比亏损 |
| 先筛选后回测_个股与ETF筛选方法实证报告.html | 标题/meta/KPI/结论 | 回测组数由「48 组」修正为实际「46 组」（ETF 19 + 个股 25 + 基准 2），与 `results/screened_report.json` 一致 |
| 先筛选后回测_个股与ETF筛选方法实证报告.html | 三、ETF 全结果表 B1 行 | 重算失效基准：原全 0.00% 由 `buy_hold()` 在预热日历首日建仓导致；重算后 -16.51% / 年化 -3.10% / 回撤 -44.58% / 夏普 -0.172，与个股报告同区间 B1 完全一致；同步更新 `screened_report.json` 与 `screened_equity_curves.csv`，并修复 `screen_and_backtest.py` |
| 三份报告 | 免责声明前 | 各追加「附：输入、输出、约束、边界与验收标准（完整性补充）」，含输入清单、输出清单、约束条件、边界情况与已知偏差、可复核验收标准 |

## 二、待确认项汇总（统一占位符 `【待确认：…】`）

### 1. 数据时效与增量
- 【待确认：三份回测数据均截止 2026-12-22，未覆盖 2026-12-23、12-24 两个交易日，是否需要增量更新并重跑】

### 2. 口径与可复算性
- 【待确认：主报告两表同名称策略数值差异（股债 50/50 54.06%/4 回合 vs 51.51%/6 回合；沪深300买入持有年化 6.90% vs 6.93%）是否需以统一引擎版本重跑全部 11 套策略】

### 3. 本地缺失的历史面板（无法回测，实盘须核查）
- 【待确认：ETF 规模、管理费/托管费、跟踪误差、IOPV 折溢价的历史面板来源】
- 【待确认：个股财务数据（ROE/PE/PB/营收增速/机构持仓）按实际公告日滞后使用的面板来源】

### 4. 数据与信息偏差
- 【待确认：主报告第九节标注「非一手来源/需核实原文」的公开资料原文与数值】
- 【待确认：个股清洗按当前名称一次性剔除 ST/退市所引入的幸存者偏差程度，以及退市股历史行情完备性】

### 5. 实盘执行与用户决策
- 【待确认：券商实际 ETF/股票佣金费率与单笔最低收费（回测按 0.025%/最低 5 元假设）】
- 【待确认：实盘冲击成本、涨跌停无法成交比例与 0.05%/边滑点假设的偏离】
- 【待确认：用户账户实际可承受最大回撤；是否启用进攻仓/个股卫星仓及 -30%/-40% 停机线】
- 【待确认：Windows 每日 09:30 计划任务是否已由用户在沙箱外运行 `register_daily_sync_task.py` 完成注册】

## 三、验收结论

- 三份报告均已完成输入/输出/约束/边界/验收标准补齐，原有章节编号、已确认指标、图表数据未改动。
- 两处事实性不完整已修正（动量池 11 只、筛选报告 46 组），B1 基准已重算并与独立报告交叉一致。
- 上表所列 `【待确认：…】` 项均无法由现有本地数据或已核实资料确定，未作推测填充，待用户确认或补充数据源后处理。

> **免责声明**：以上内容基于公开数据和量化分析，仅供参考，不构成投资建议。市场有风险，投资需谨慎。任何投资决策应结合个人风险承受能力、资金状况和投资目标独立判断，必要时咨询持牌专业机构。过往表现不预示未来收益。
"""
    (ROOT / "回测信息完整性审查与待确认项汇总.md").write_text(content, encoding="utf-8")
    print("wrote summary md")


if __name__ == "__main__":
    patch_main()
    patch_stock()
    patch_screen()
    write_summary_md()
