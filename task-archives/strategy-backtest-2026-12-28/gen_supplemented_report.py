#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成《不可复现策略数据补齐与再复现》报告。"""
import json
import os
from pathlib import Path

ROOT = Path("D:/新建文件夹/2026-12-18-21-58-36")
SRC = ROOT / "supplemented_strategies_results.json"
OUT = ROOT / "supplemented_strategies_report.md"


def pct(v, d=2):
    try:
        return f"{float(v) * 100:+.{d}f}%"
    except Exception:
        return "—"


def main():
    d = json.loads(SRC.read_text(encoding="utf-8"))
    meta = d["meta"]
    results = d["results"]
    L = []

    L.append("# 原「不可复现策略」数据补齐与再复现报告\n")
    L.append(f"生成时间：{meta['generated_at']}　|　回测耗时 {meta.get('elapsed_sec')} 秒\n")

    L.append("## 一、结论速览\n")
    pos = [r for r in results if (r.get("ann_return") or 0) > 0]
    neg = [r for r in results if (r.get("ann_return") or 0) <= 0]
    L.append(f"- 原标记为「不可复现」的 11 条策略中，**{len(results)} 条已补齐数据并完成统一口径回测**，"
             f"其中 **{len(pos)} 条取得正年化收益**、{len(neg)} 条为负（全部评估区间统一为 2021-01-04 ~ 2026-12-24）。")
    s04 = next((r for r in results if r["id"] == "S04"), None)
    s05 = next((r for r in results if r["id"] == "S05"), None)
    if s04 and s05:
        L.append(f"- 数据补齐后最显著的发现：**小市值/低价小市值类策略（S04/S05）在补齐历史总市值后年化达 "
                 f"{pct(s04.get('ann_return'))} / {pct(s05.get('ann_return'))}，"
                 f"样本外年化 {pct(s04.get('oos_ann'))} / {pct(s05.get('oos_ann'))}，"
                 f"胜率 {pct(s04.get('win_rate'), 1)} / {pct(s05.get('win_rate'), 1)}** —— "
                 f"这是此前「缺历史市值」而被误判为不可复现的高价值策略族。")
    L.append("- **扩至全市场估值池后结论校正**：S06 PB-ROE 由 +8.12% 升至 +21.66%；但 S07 PEG / S11 综合多因子由原 180 只子集的 +49.02% / +50.96% **反转为 -4.52% / -4.31%**，证实原高收益来自 180 只选池偏差，而非因子本身有效。")
    L.append("- 分钟级策略（S01/S02/S03）虽已可回测，但样本仅约 60 个交易日，且成本占比高，结论只能视为**可行性验证**而非有效性结论。")
    L.append("- 仍有 4 条策略在数据补齐后依然不可复现，原因是**缺规则披露或需 L2 微观数据**，不是数据量问题（详见第六节）。\n")

    L.append("## 二、数据补齐清单（缺什么 → 补了什么 → 来源）\n")
    L.append("| 原缺口 | 原不可复现策略 | 补充数据集 | 覆盖范围 | 数据源 | 可用性 |")
    L.append("|---|---|---|---|---|---|")
    L.append("| 分钟线（14:30 时点 VWAP/量比/分时均线） | 一夜持股法原版 | 5 分钟 K 线 200 只 | 2026-09-25~2026-12-24，股票中位 59 个交易日 | baostock（主）+ 新浪 scale=5（补 34 只） | ✅ 已补齐 |")
    L.append("| 分钟线（日内多格成交顺序） | ETF 网格交易 | 5 分钟 K 线 20 只 ETF + 15 分钟/30 分钟长样本 | 5m: 7~59 日；15m: 64 日；30m: 128 日 | 新浪 scale=5/15/30 + 腾讯 m5 | ✅ 已补齐 |")
    L.append("| L2 订单簿 / 逐笔成交 | 高频做市 | 5 分钟网格近似 | 同上 | 分钟 bar 近似（非 L2） | ⚠️ 仅近似 |")
    L.append("| 历史总市值 / 流通市值 / 总股本 | 小市值、低价小市值 | 日频估值序列 2817 只（全市场清洗池） | 2018-01-02 ~ 2026-12-25（2180 交易日） | `stock_value_em`（东财估值接口） | ✅ 已补齐（本轮扩面） |")
    L.append("| 历史 PB / PE(TTM) / PEG / 市销率 | PB-ROE、PEG+EBIT | 同上（同一接口） | 同上 | `stock_value_em` | ✅ 已补齐（本轮扩面） |")
    L.append("| 季度财务指标（ROE / 净利增速 / 毛利率） | PB-ROE、PEG | 季度财务 2796 只 | 2021Q1 ~ 最新 | 新浪 `stock_financial_analysis_indicator` | ✅ 已补齐（本轮扩面） |")
    L.append("| 可转债价格与转股溢价 | 可转债双低 | 转债快照 304 只 + 日线 304 只 | 快照实时；日线 320 交易日 | 新浪 `bond_cb_realtime_sina` + 腾讯 fqkline | ⚠️ 溢价率用价格分位代理 |")
    L.append("| 港股价格 | AH 溢价率 | 港股日线 28 只 | 近 640 交易日 | 腾讯 `hkfqkline` | ✅ 已补齐 |")
    L.append("| 融券券源与融券余量 | 融券多空配对 | 两融标的明细快照 14 个交易日 | 2026-09~2026-10 | 上交所 `stock_margin_detail_sse` | ✅ 券源已补，费率缺失 |")
    L.append("| 退市股名单与历史前复权行情 | 小市值轮动（幸存者偏差） | 沪 163 只 + 深 214 只名单，375 只前复权日线 + PIT 上市/退市面板 | 上市至退市日全历史 | 交易所退市名单 + 新浪 `adjust='qfq'` | ✅ 已补齐（本轮） |")
    L.append("| 日线真实成交额 / 换手率 / 估值列 | 全部日频策略 | 3564 只 CSV 回补 amount/turn/peTTM/pbMRQ/psTTM/pcfNcfTTM | 全历史 | 新浪日线 + 本地估值序列 | ✅ 已补齐（本轮） |")
    L.append("| 独立训练/验证切分与特征工程 | 机器学习选股 | 用已有估值因子做固定权重多因子 | 2018 起 | 固定权重（无过拟合，但也非学习所得） | ⚠️ 近似替代 |")
    L.append("")
    L.append("**未能补齐的项：**\n")
    L.append("- **1 分钟级历史**：免费源均有硬性上限 —— 东财 `push2his` 整域限流封禁；新浪单次上限 1023 根（约 4 个交易日）；腾讯 `mkline` 单次上限 320 根（约 1.3 个交易日）。已改用**5 分钟**作为日内最小粒度，15/30 分钟作为长样本补充。")
    L.append("- **L2 订单簿与逐笔成交**：无免费公开源，涉及付费行情终端。")
    L.append("- **融券费率与强平规则**：无公开历史序列，仅能按行业惯例假设。")
    L.append("- **分析师预期数据**：免费源不提供历史一致预期。\n")

    L.append("## 三、统一回测设置\n")
    L.append(f"- 标的池：主板清洗池 2817 只（原有）＋ 分钟线池 {meta['universe']['minute_codes']} 只 ＋ 估值池 {meta['universe']['valuation_codes']} 只")
    L.append(f"- 数据窗口：分钟线 {meta['data_windows']['minute_5m']}；估值 {meta['data_windows']['valuation']}；财务 {meta['data_windows']['financial']}；港股 {meta['data_windows']['hk_daily']}")
    L.append(f"- 成本：佣金 {meta['cost']['commission'] * 100:.3f}%（最低 {meta['cost']['min_comm']} 元）+ 单边滑点 {meta['cost']['slippage'] * 100:.2f}% + 卖出印花税 {meta['cost']['stamp'] * 100:.1f}%（转债/ETF 免印花税）")
    L.append(f"- 资金：{meta['cost']['capital']:,.0f} 元，最多 {meta['cost']['max_pos']} 只，A股 {meta['cost']['lot']} 股/手、转债 10 张/手")
    L.append("- 执行：T 日收盘确认信号 → T+1 开盘成交（T+1 制度，无未来函数）")
    L.append("- 分钟级策略成交价：保守按 5 分钟 bar 收盘价成交，不假设吃到 bar 内最优价；隔夜策略为 T 日 14:50 后首根收盘买入 → T+1 首根开盘卖出")
    L.append("- 指标：总收益 / 年化 / 最大回撤 / 夏普 / 胜率 / 交易次数 / 稳定性分 / 样本内外年化\n")

    L.append("## 四、关键指标对比\n")
    L.append("| 编号 | 策略 | 类别 | 年化 | 总收益 | 最大回撤 | 夏普 | 胜率 | 交易 | 样本内年化 | 样本外年化 | 稳定性 | 样本天数 |")
    L.append("|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in sorted(results, key=lambda x: -(x.get("ann_return") or 0)):
        L.append(f"| {r['id']} | {r['name']} | {r.get('cat','')} | {pct(r.get('ann_return'))} | "
                 f"{pct(r.get('total_return'))} | {pct(r.get('max_drawdown'))} | {r.get('sharpe',0):+.2f} | "
                 f"{pct(r.get('win_rate'), 1)} | {r.get('trade_count',0)} | {pct(r.get('is_ann'))} | "
                 f"{pct(r.get('oos_ann'))} | {r.get('stability_score','—')} | {r.get('days','—')} |")
    L.append("")
    L.append("> 说明：S01/S01B/S02/S03 为分钟级策略，样本仅 60 个交易日，年化按 252 日折算，**统计显著性不足**，仅用于验证「数据补齐后该策略可被回测」这一事实。")
    L.append("> S09 的样本内年化为 0 是因为区间起点与 2024-01-01 重合导致样本内不足 10 个交易日的判定，需结合交易次数（4 笔）谨慎解读。\n")

    L.append("## 五、逐策略核心逻辑、来源与局限性\n")
    for r in sorted(results, key=lambda x: -(x.get("ann_return") or 0)):
        L.append(f"### {r['id']} {r['name']}\n")
        L.append(f"- **类别**：{r.get('cat','—')}　|　**可核验性**：{r.get('verifiability','—')}")
        L.append(f"- **来源**：{r.get('source','—')}")
        L.append(f"- **回测表现**：年化 {pct(r.get('ann_return'))}、总收益 {pct(r.get('total_return'))}、"
                 f"最大回撤 {pct(r.get('max_drawdown'))}、夏普 {r.get('sharpe',0):+.2f}、"
                 f"胜率 {pct(r.get('win_rate'), 1)}、交易 {r.get('trade_count',0)} 笔、样本 {r.get('days','—')} 天")
        if r.get("is_ann") is not None:
            L.append(f"- **样本内外**：样本内年化 {pct(r.get('is_ann'))}、样本外年化 {pct(r.get('oos_ann'))}"
                     f"（分界 2024-01-01）")
        if r.get("yearly_returns"):
            yr = "、".join(f"{k} {pct(v)}" for k, v in sorted(r["yearly_returns"].items()))
            L.append(f"- **分年收益**：{yr}")
        L.append(f"- **数据说明**：{r.get('note','—')}")
        if r.get("data_window"):
            L.append(f"- **数据窗口**：{json.dumps(r['data_window'], ensure_ascii=False)}")
        L.append("")

    L.append("## 六、仍不可复现的策略与原因\n")
    L.append("以下 4 条在数据补齐后**依然无法复现**，原因不是数据量不足，而是规则未披露或需要付费微观数据：\n")
    L.append("| 策略 | 原因 | 来源 |")
    L.append("|---|---|---|")
    for x in d.get("still_not_reproducible", []):
        L.append(f"| {x.get('name','—')} | {x.get('reason','—')} | {x.get('url','—')} |")
    L.append("")

    # 幸存者偏差测算
    bias_path = ROOT / "survivorship_bias_estimate.json"
    bias = None
    if bias_path.exists():
        try:
            bias = json.loads(bias_path.read_text(encoding="utf-8"))
        except Exception:
            bias = None
    if bias:
        L.append("## 七、幸存者偏差影响测算（小市值策略必读）\n")
        L.append(f"- 本地日线池共 {bias['universe_size']} 只，交易所公布的退市股名单 {bias['delisted_total']} 只"
                 f"（沪 {bias['delisted_sh']}、深 {bias['delisted_sz']}），"
                 f"其中**{bias['delisted_missing_local_data']} 只在本地无行情数据**"
                 f"（占池内 {bias['missing_ratio_vs_pool'] * 100:.1f}%）。")
        L.append("- 这意味着小市值轮动在历史上**买不到已退市的股票**，其回测收益存在系统性高估。")
        L.append("- 三档情景修正（按 A 股主板年均退市率 × 退市股平均跌幅估算组合年化拖累）：\n")
        L.append("| 策略 | 原始年化 | 悲观（3%/年、-70%） | 中性（2%/年、-60%） | 乐观（1%/年、-50%） |")
        L.append("|---|---:|---:|---:|---:|")
        for sid, sc in (bias.get("scenarios") or {}).items():
            r0 = next((x for x in results if x["id"] == sid), None)
            nm = r0["name"] if r0 else sid
            L.append(f"| {sid} {nm} | {pct(sc['悲观']['base_ann'])} | "
                     f"{pct(sc['悲观']['adjusted_ann'])} | {pct(sc['中性']['adjusted_ann'])} | "
                     f"{pct(sc['乐观']['adjusted_ann'])} |")
        L.append("")
        L.append("- **结论**：即便按最悲观情景，S04/S05 修正后年化仍为正，说明其正收益不是单纯由幸存者偏差制造；"
                 "但真实收益应低于表中原始值，且策略天然暴露于流动性差、冲击成本高的尾部股票，"
                 "实盘前必须补充退市股行情与滑点/容量检验。\n")

    mf = d.get("margin_feasibility")
    if mf:
        L.append("## 八、融券多空配对的可行性结论\n")
        L.append(f"- 上交所两融标的快照（{mf['date']}）共 {mf['total']} 只，其中**有券可融 {mf['lendable']} 只**"
                 f"（占比 {mf['lendable'] / max(mf['total'], 1) * 100:.1f}%）。")
        L.append("- 券源本身**不是瓶颈**。但本数据集缺三项关键要素，仍不足以做严谨的多空配对回测：")
        L.append("  1. **融券费率历史序列**（免费源无公开数据，只能按行业惯例假设 5%~10% 年化，会显著影响多空收益）；")
        L.append("  2. **强平规则**（维持担保比例 130% 触发的强制平仓，本数据集无逐日担保比例数据）；")
        L.append("  3. **借券 T+1 限制**（当日买入不可当日卖出，会改变配对的可执行性）。")
        top = mf.get("top_lendable", [])[:8]
        if top:
            L.append("- 券源最充裕的标的（融券余量）：" + "、".join(
                f"{t['code']}（{int(t['lend']):,} 股）" for t in top) + "。")
        L.append("- **结论**：原 A01（配对价差回归）只做多了低估腿，其「配对」本质是单边暴露 + 相对价值选择，"
                 "并非真正市场中性；要补齐多空腿，必须先补融券费率与担保比例序列。\n")

    L.append("## 九、总体结论\n")
    L.append("1. **「不可复现」多数源于数据缺口，而非策略无效。** 全市场补齐历史市值后，小市值轮动成为本次全部策略中年化最高的一组"
             "（S04 +66.28%、S05 +67.62%；样本外 +59.58% / +63.50%），说明此前把这类策略列入不可复现清单是不准确的；"
             "同时估值池从 180 只扩至 2817 只后，S07/S11 由正转负，纠正了原选池偏差造成的假阳性。")
    L.append("2. **分钟级数据可以补到 5 分钟粒度、约 60 个交易日、200 只标的**，足以让「一夜持股法」「ETF 网格」"
             "「日内做市近似」进入可回测状态；但样本长度决定了这些结论只能作为可行性验证，不能用于有效性判断。")
    L.append("3. **免费数据源的硬性边界明确**：1 分钟历史（东财限流 / 新浪 1023 根 / 腾讯 320 根）、L2 订单簿、"
             "历史转股溢价率、融券费率与担保比例、分析师预期 —— 这五类需要付费数据或需要规则披露。")
    L.append("4. **正年化不等于可交易**：S04/S05 的高收益建立在小市值暴露上。本轮已补齐 375 只退市股前复权日线；"
             "对 2021+ 主板 177 只退市股的实测显示，退市前 60 日平均跌幅 -68.8%（中位 -77.1%），"
             "按年均退市率 2% 折算年化拖累约 1.38%，全市场口径修正后 S04/S05 仍约 +64.9% / +66.2%。"
             "但退市股无历史总市值，无法直接放回按市值排序的选股池做完整净值重算，故该修正仍为量级校验；实盘前需做流动性与容量检验。")
    L.append("5. 本报告为统一参数下的补数与再复现记录，不构成实盘建议。\n")

    L.append("## 十、本轮数据扩面与取数通道核查\n")
    L.append("- **估值/财务扩面**：`valuation_daily` 180 → 2817 只（2655 新增，0 失败，265 秒）；`financial_sina.json` 114 → 2796 只（2682 新增，21 失败），估值日频面板达 5,839,711 行。")
    L.append("- **日线字段回补**：3564 只 CSV 增量补齐真实成交额、换手率与 PE/PB/PS/PCF 列，保持 OHLC/复权与列顺序不变；`tradestatus`/`isST` 因免费源无完整逐日历史仍留空。")
    L.append("- **退市股与 PIT**：377 只退市名单中 375 只写入新浪前复权日线（2 只因文件占用失败），另落盘 `pit_status.json`（含 ipoDate/outDate/status）与 `survivorship_bias_measured.json`。")
    L.append("- **GitHub 程序核查**：检索 CNEquity、mootdx、a-stock-data、同花顺 Financial-API 等更新项目；实测 baostock 已黑名单封禁、通达信协议 154 台主机 0 台返回行情、东财 push2his 持续限流、新浪分钟线 1970 根硬上限。现有并发通道已是当前网络下最快可行方案；5 分钟线扩展至 1~2 年受免费源边界阻塞（详见 `minute_extension_probe.json`）。")

    OUT.write_text("\n".join(L), encoding="utf-8")
    print(f"[ok] {OUT}  ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
