---
name: portfolio-health-check
version: "1.1.0"
display_name: 持仓体检
description: 当用户要求检查持仓的集中度、行业暴露、回撤或波动分位，或提供本地持仓文件要求做风险自查时使用；用户说“看看我的持仓分散不分散”“最大回撤多少”“持仓体检”时也应加载。只输出客观风险指标与缺失标注，不给调仓建议、仓位建议或买卖指令。不适用于：收益归因到行业/风格（用 strategy-attribution）、组合权重重分配（用 portfolio-optimizer）、接券商账户同步持仓（本 Skill 只读本地文件）。 即使未提“体检、集中度”等关键词，只要用户描述的是这类需求也应加载。
agent_created: true
---

# 持仓体检

## Purpose

把“持仓风险自查”固化为可复算指标：单一标的/行业集中度、HHI 与有效持仓数、组合净值最大回撤、年化波动与当前回撤分位。结果仅供自查，不含任何调仓结论。

## When to use

- 用户给出本地持仓 CSV，要求“看看集中度高不高/回撤多大”
- 需要把持仓与组合净值序列对齐做风险扫描
- 为每日简报提供持仓风险章节

## When NOT to use

- 需要接券商账户自动同步 → 本 Skill 只读本地文件
- 需要“怎么调/减哪只/加哪只” → 本 Skill 不提供
- 需要收益归因到行业/风格 → 用 `strategy-attribution`
- 需要回测策略 → 用 `a-share-backtest-engine`

## 前置：读取共享口径

执行前读取 `../_shared/data-contracts.md` 与 `../_shared/pitfalls.md`：
- 持仓市值必须明确来源与日期，禁止用占位字段。
- 历史行情中的 `turn/isST` 为占位值，不可用于风险计算。
- 波动与回撤基于用户提供的净值序列，数据缺失标 `未计算`。

## 工作流

1. **读取持仓**：CSV 至少含 `code,name`；市值用 `market_value` 或 `shares × price`。
2. **可选行业字段**：有 `industry` 才算行业集中度，否则标 `未计算`。
3. **可选净值序列**：`--history` 提供 `date,value` CSV，才计算回撤/波动/分位。
4. **运行脚本**：`scripts/check.py`，输出汇总表。
5. **交付**：附持仓日期、数据来源、缺失项；叙述句过 `compliance-output-guard`。

## 脚本

```bash
python scripts/check.py --holdings holdings.csv
python scripts/check.py --holdings holdings.csv --history equity.csv --out health.json
```

## 指标口径

见 `references/risk-metrics.md`。固定口径：HHI=Σ权重²，有效持仓数=1/HHI；年化波动=日收益标准差×√242；分位为当前回撤在历史回撤序列中的百分位。

## 表述红线

允许：“第一大持仓权重 18.2%，HHI 0.091，最大回撤 -12.4%”。
禁止：“集中度过高应减仓/建议分散/风险太大赶紧卖”。体检只报告数值。

## 常见陷阱（Gotchas）

- 净值序列必须先按日期排序再算回撤，否则回撤会被算成 0（已修过的 bug）。
- 无 `industry` 字段时行业集中度为“未计算”，不是 0%。
- HHI=Σ权重²，有效持仓数=1/HHI；年化波动=日收益标准差×√242。
- 持仓估值用用户提供的 price/shares，不替用户补实时价或成本价。

## 失败与降级

- 持仓缺 `code`，或既无 `market_value` 也无 `shares×price`：报错并指出缺失行号。
- `--history` 缺 `date`/`value` 或空表：报错，回撤/波动标“未计算”。
- 文件不存在：非零退出，不输出空体检表。
- 通用约定见 `../_shared/execution-contract.md`：输入缺失/格式错误返回非零退出码，不静默输出空表。


## 交付前自检

- [ ] 注明持仓日期、估值来源、缺失项
- [ ] 行业/回撤/波动缺失时写“未计算”而非 0
- [ ] 未出现调仓/减仓/加仓建议
