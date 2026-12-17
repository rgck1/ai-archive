---
name: multi-timeframe-technicals
version: "1.1.0"
display_name: 多周期技术指标
description: 当用户要求对股票、ETF或指数生成日线/周线/月线/分钟线的 MA、EMA、MACD、RSI、BOLL、ATR 技术指标表，或要求跨周期对比、形态事实描述时使用；用户说“帮我算个MACD/RSI”“加一下均线和布林带”“日周月指标对照”时也应加载。固定复权口径后输出数值表，只描述指标计算结果，不把金叉死叉、超买超卖转写成买卖建议。不适用于：实时行情快照（用 market-quote-snapshot）、分钟级做T回测（用 intraday-t-backtest）、策略收益验证（用 a-share-backtest-engine）、问能不能买卖（本 Skill 不提供）。 即使未提“指标、MACD”等关键词，只要用户描述的是这类需求也应加载。
agent_created: true
---

# 多周期技术指标

## Purpose

把“算指标”固化为可复现脚本：输入统一 OHLCV CSV，按日/周/月/分钟聚合后输出 MA5/10/20/60、EMA12/26、DIF/DEA/MACD 柱、RSI14、BOLL(20,2)、ATR14。结果是一张数值表，不是交易信号。

## When to use

- 用户给出行情 CSV，要求“加指标”“算 MACD/RSI/布林带”
- 需要同一标的的日/周/月多周期指标对照
- 为研报/底稿提供客观技术面数据

## When NOT to use

- 需要实时现价速览 → 用 `market-quote-snapshot`
- 需要分钟级做T回测与成交约束 → 用 `intraday-t-backtest`
- 需要验证策略收益 → 用 `a-share-backtest-engine`
- 需要判断“能不能买/卖” → 本 Skill 不提供，也不得转写为建议

## 前置：读取共享口径

执行前读取 `../_shared/data-contracts.md` 与 `../_shared/pitfalls.md`：
- 明确输入文件复权口径（qfq / raw / hfq），输出表头必须写明 `adjust`。
- qfq 长历史（>5 年）可能失真，先按 pitfalls 剔除异常标的。
- 不同复权口径的序列不可混算或横向排名。

## 工作流

1. **确认输入**：CSV 至少含 `date,open,high,low,close,volume`；分钟数据可含 `datetime`。
2. **确认周期**：`daily` 直接用；`weekly` 按 ISO 周聚合；`monthly` 按自然月聚合；`minute` 原样使用。
3. **运行脚本**：`scripts/compute_indicators.py`，输出 CSV 指标表。
4. **核对**：抽查首末行与空值规则；前 n-1 根不足窗口的指标必须为 `-`，不得填 0。
5. **交付**：附参数说明、复权口径、区间、样本数；叙述句过 `compliance-output-guard`。
6. **报告**：如需 HTML，用 `../reports/report-templates.md` 的仪表盘风/研报风模板。

## 指标口径

公式与边界见 `references/indicator-definitions.md`。固定参数：
- MA：5 / 10 / 20 / 60
- MACD：EMA12 - EMA26 = DIF；DIF 的 9 日 EMA = DEA；柱 = 2 × (DIF - DEA)
- RSI：Wilder 平滑，14 日
- BOLL：20 日均线 ± 2 × 总体标准差
- ATR：Wilder 平滑，14 日

## 脚本

```bash
# 日线
python scripts/compute_indicators.py data/sh600000_qfq.csv --freq daily --adjust qfq --out ind_daily.csv

# 周线 / 月线
python scripts/compute_indicators.py data/sh600000_qfq.csv --freq weekly --adjust qfq --out ind_weekly.csv
python scripts/compute_indicators.py data/sh600000_qfq.csv --freq monthly --adjust qfq --out ind_monthly.csv
```

## 表述红线

允许：“MACD 柱由正转负”“RSI14 为 71.2”“收盘价位于 BOLL 上轨之上”。
禁止：“金叉买入”“超卖可抄底”“突破确认上涨趋势”“建议加仓”。指标只描述事实，不预测方向。

## 常见陷阱（Gotchas）

- 窗口不足的指标必须输出 `-`，不能填 0，否则会被误读为真实信号。
- 周线按 ISO 周、月线按自然月聚合；分钟数据需 `datetime` 列。
- 不同复权口径的序列不可混算或横向排名，表头必须带 adjust/freq。
- qfq 长历史（>5 年）先检查失真，必要时剔除异常标的。

## 失败与降级

- CSV 缺少 `date/open/high/low/close/volume`：报错并列出缺列，不静默输出全空表。
- 行数少于最长窗口（60）：照常输出但对不足窗口的列填 `-`，并在报告注明样本不足。
- 文件不存在或为空：非零退出并提示路径。
- 通用约定见 `../_shared/execution-contract.md`：输入缺失/格式错误返回非零退出码，不静默输出空表。


## 交付前自检

- [ ] 表头含 adjust、freq、参数说明
- [ ] 前 n-1 根为 `-`，无 0 填充
- [ ] 叙述未出现金叉买入/超卖抄底等表述
