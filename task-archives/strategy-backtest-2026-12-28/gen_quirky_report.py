#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""根据 quirky_strategies_results.json 生成对比报告 Markdown"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
d = json.loads((ROOT / "quirky_strategies_results.json").read_text(encoding="utf-8"))
m, b = d["meta"], d["meta"]["benchmark"]
rows = sorted([r for r in d["results"] if not r["id"].startswith("BENCH")], key=lambda x: x["rank"])
b2 = next(r for r in d["results"] if r["id"] == "BENCH_EQ")
c = m["cost"]
L = ["# 网上非常规（奇葩）量化股票策略 · 统一口径回测与有效性排序", ""]
L += ["## 一、统一回测口径（与现有回测完全一致）", "",
      "| 项目 | 设定 |", "|---|---|",
      f"| 标的池 | {m['universe']} |",
      f"| 预热 / 评估区间 | {m['warmup']} → {m['eval_start']} ~ {m['eval_end']}（{m['trading_days']} 交易日） |",
      f"| 成交规则 | {m['execution']} |",
      f"| 初始资金 / 整手 / 持仓上限 | ¥{m['capital']:,.0f} / {m['lot']} 股 / {m['max_pos']} 只 |",
      f"| 交易成本 | 佣金 {c['commission_rate']*100:.3f}%（最低¥{c['min_commission']}）+ 单边滑点 {c['slippage_per_side']*100:.2f}% + 卖出印花税 {c['stamp_duty_sell']*100:.1f}% |",
      f"| 主基准 | 沪深300ETF(510300) 买入持有：年化 {b['ann_return']*100:.2f}%、最大回撤 {b['max_drawdown']*100:.2f}%、夏普 {b['sharpe']:.3f} |",
      f"| 辅助基准 | 等权流动性Top20：年化 {b2['ann_return']*100:.2f}%、最大回撤 {b2['max_drawdown']*100:.2f}%、夏普 {b2['sharpe']:.3f} |",
      ""]
L += ["## 二、有效性排序与核心指标", "",
      "| 排名 | 编号 | 策略 | 类别 | 年化收益 | 总收益 | 最大回撤 | 夏普 | 胜率 | 交易次数 | 稳定性分 | 综合分 | 跑赢基准 |",
      "|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
for r in rows:
    L.append(f"| {r['rank']} | {r['id']} | {r['name']} | {r['cat']} | {r['ann_return']*100:+.2f}% | "
             f"{r['total_return']*100:+.2f}% | {r['max_drawdown']*100:.2f}% | {r['sharpe']:+.2f} | "
             f"{r['win_rate']*100:.1f}% | {r['trade_count']} | {r['stability_score']:.1f} | "
             f"{r['effectiveness_score']:.1f} | {'✅' if r['beat_bench'] else '❌'} |")
L += ["", "> 稳定性分 = 年度胜率×30 + 月度胜率×25 + 滚动20日胜率×20 + 样本内外同向×25（满分100）。",
      "> 综合分 = 夏普25 + 稳定性20 + 年化20 + 回撤控制20 + 相对基准超额15。", ""]
L += ["## 三、来源与可复现规则", ""]
for r in rows:
    L.append(f"### {r['rank']}. {r['id']} {r['name']}（{r['cat']}）")
    L.append(f"- 来源：{r['source']}")
    if r.get("url"):
        L.append(f"- 链接：{r['url']}")
    L.append(f"- 规则：{r['rule']}")
    L.append("- 分年收益：" + ", ".join(f"{k}:{v*100:+.1f}%" for k, v in r["yearly_returns"].items()))
    L.append(f"- 样本内(2021–2023) 年化 {r['is_ann']*100:+.2f}% / 样本外(2024–2026) 年化 "
             f"{r['oos_ann']*100:+.2f}%；备注：{r['note']}")
    L.append("")
L += ["## 四、结论",
      "1. **12 个可复现非常规策略中，仅 1 个（Q03 国庆先抑后扬）在年化与夏普上同时跑赢沪深300ETF基准**："
      "年化 −0.64% vs −3.08%，最大回撤 −18.74% vs −44.74%，夏普 −0.03 vs −0.075；但样本仅 6 次交易、"
      "年化仍为负，不足以证明稳定有效性，只具备「节前减仓/节后短期持有」的风险控制参考价值。",
      "2. **代码玄学类（Q05 尾号8、Q06 回避4）相对接近基准，但无稳健超额**：Q05 稳定性分 41.2 略高于基准 40.8，"
      "年化却落后 3.67pct；与学术原文的「特定历史区间有效」一致，2021–2026 已失效。",
      "3. **日历异象（Q01 黑周四、Q02 只持周二）在统一成本下显著为负**：Q01 每周 Toggle 产生 295 次交易，"
      "换手与印花税吞噬了原始统计中的「周四效应」，印证独立复核「2021–2025 周四平均转正 + 成本吃光超额」的结论。",
      "4. **涨停/跌停/隔夜/热词/超跌类高频事件策略全部大幅跑输**：年化 −41% ~ −53%，最大回撤 −96% ~ −99%。"
      "根源是「次日开盘价已包含全部溢价」+ 单边 0.05% 滑点与 0.1% 印花税的高频摩擦，与 PandaAI 对「一夜持股法」、"
      "41,861 个首板独立复现、huiceyixia 12.4 万次首板回测的结论高度一致。",
      "5. **总体判断**：网上流传的「奇葩量化策略」多数是阶段性筹码结构的事后归因，不具备跨周期可交易性；"
      "在当前统一成本与 T+1 约束下，不建议将其中任何一个直接用于实盘。已将该结论与全部 12 条策略、净值曲线、"
      "来源链接接入工作台「奇葩策略实验室」，支持切换、复现与新增策略后自动重排。",
      "",
      f"---\n生成时间：{m['generated_at']} ｜ 脚本：`quirky_strategies_backtest.py` ｜ 结果：`quirky_strategies_results.json`"]
(ROOT / "quirky_strategies_report.md").write_text("\n".join(L), encoding="utf-8")
print("report written", len("\n".join(L)))
