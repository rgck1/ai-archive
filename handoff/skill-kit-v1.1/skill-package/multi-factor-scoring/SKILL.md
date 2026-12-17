---
name: multi-factor-scoring
version: "1.1.0"
display_name: 多因子打分
description: 当用户要求按多个因子对股票做标准化打分、排序或行业中性化处理时使用；用户说“按PE和ROE打个分”“多因子排序”“行业中性化后比一比”时也应加载。输出各因子 z 值、综合分与排名，标注缺失与方向；防未来函数与幸存者偏差，不输出投资建议或买卖名单结论。不适用于：单一条件筛选（用 nl-stock-screener）、回测验证因子有效性（用 a-share-backtest-engine）、核查因子数值（用 data-audit-verifier）。 即使未提“打分、因子”等关键词，只要用户描述的是这类需求也应加载。
agent_created: true
---

# 多因子打分

## Purpose

把“按 PE、ROE、增速等多因子排序”固化为可复算流程：缺失处理、方向调整、标准化、行业中性化、综合分与排名。结果是研究排序，不是投资建议。

## When to use

- 用户给出因子列表与方向，要求“打分排序”
- 需要行业中性化后比较因子暴露
- 为组合优化提供输入分数

## When NOT to use

- 只需要单一条件筛选 → 用 `nl-stock-screener`
- 需要回测验证因子有效性 → 用 `a-share-backtest-engine`
- 需要核查因子数值 → 用 `data-audit-verifier`
- 结果若写成“高分就买” → 交 `compliance-output-guard`

## 前置：读取共享口径

执行前读取 `../_shared/data-contracts.md` 与 `../_shared/pitfalls.md`：
- 负 PE 的标准化无意义，需先过滤或设方向为 0/剔除。
- 因子数据有报告期与时点，必须防止未来函数。
- 缺失值取中性 0，并报告缺失数量。

## 工作流

1. **准备横截面 CSV**：含 `code,name`，其余列为因子值；可选 `industry`。
2. **设定方向**：`--direction pe_ttm:-1,roe_pct:1`；负号表示值越小越好。
3. **运行脚本**：`scripts/score.py --csv stocks.csv --factors pe_ttm,roe_pct --direction ...`。
4. **行业中性化**：提供 `--industry industry` 时，在每个行业内对 z 值再 demean。
5. **输出**：排名、综合分、各因子 z 值、缺失数、数据日期与口径说明。
6. **交付前**：标注“研究排序，非投资建议”。

## 脚本

```bash
python scripts/score.py --csv stocks.csv --factors pe_ttm,roe_pct --direction pe_ttm:-1,roe_pct:1 --out scores.csv
python scripts/score.py --csv stocks.csv --factors pe_ttm,roe_pct --industry industry --winsor 3
```

## 表述红线

允许：“综合分前 10 名如下；PE 因子缺失 12 只”。
禁止：“高分股值得买入/低分应回避/按分数配置仓位”。打分是研究排序，不是交易信号。

## 常见陷阱（Gotchas）

- 负 PE 标准化无意义，先过滤或把方向设 0/剔除。
- 缺失值取中性 0，并报告每列缺失数量；全缺失的因子不能参与打分。
- winsorize 在标准化前按分位截尾；行业中性化是在行业内对 z 值 demean。
- 必须用同一时点横截面，跨报告期混用会引入未来函数。

## 失败与降级

- 缺 `code` 或任一因子列：退出码 2 并列出缺列。
- 空表或有效样本 <3：报错或提示结果不稳定，不输出“排名 1”。
- 方向参数格式错误：退出码 2 并给出 `字段:-1` 示例。
- 通用约定见 `../_shared/execution-contract.md`：输入缺失/格式错误返回非零退出码，不静默输出空表。


## 交付前自检

- [ ] 列出因子、方向、缺失数、数据日期
- [ ] 显著性声明“研究排序，非投资建议”
- [ ] 无“高分就买/低分回避/按分数配仓位”
