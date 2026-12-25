---
name: portfolio-optimizer
version: "1.1.0"
display_name: 组合优化
description: 当用户要求按等权、波动率倒数（inverse-vol）或目标波动生成组合权重研究模拟时使用；用户说“按波动率倒数分一下权重”“目标波动10%怎么配”“等权对比一下”时也应加载。输出权重表与现金比例，披露零相关假设与缺失处理；仅作研究模拟，不输出配置建议或实盘下单指令。不适用于：完整均值方差优化（本 Skill 为简化版，需扩展协方差数据）、仓位建议或实盘下单、持仓集中度体检（用 portfolio-health-check）。 即使未提“权重、优化”等关键词，只要用户描述的是这类需求也应加载。
agent_created: true
---

# 组合优化

## Purpose

把“权重怎么分”做成透明可复算的研究模拟：等权、波动率倒数、目标波动缩放三种方法。每个结果都附假设、缺失项与现金比例，避免被误读为配置建议。

## When to use

- 用户要求“按波动率倒数分配权重/目标波动 10% 怎么配”
- 为多因子打分结果生成研究权重
- 组合再平衡方法对比

## When NOT to use

- 需要真实均值方差优化（含协方差矩阵）→ 本 Skill 为简化版，需扩展数据源
- 需要“建议配多少仓位/买哪些” → 本 Skill 不提供
- 需要实盘下单 → 本 Skill 不接任何交易接口
- 结果含买卖/仓位建议词 → 交 `compliance-output-guard`

## 前置：读取共享口径

执行前读取 `../_shared/data-contracts.md` 与 `../_shared/pitfalls.md`：
- 波动率单位统一为年化百分比（如 20 表示 20%）。
- 缺失波动率不能填 0，按等权回退并标注。
- 所有权重均为研究模拟，不代表适合用户风险承受能力。

## 工作流

1. **准备输入 CSV**：`code,name,expected_return,volatility`；可选 `score`。
2. **选择方法**：`equal` / `inv_vol` / `target_vol`。
3. **运行脚本**：`scripts/optimize.py --csv assets.csv --method inv_vol --out weights.csv`。
4. **核对假设**：零相关近似、无交易成本、无约束（除目标波动缩放）。
5. **输出**：权重表、现金比例、缺失项、假设说明、研究性质声明。

## 脚本

```bash
python scripts/optimize.py --csv assets.csv --method equal
python scripts/optimize.py --csv assets.csv --method target_vol --target 10 --out weights.csv
```

## 表述红线

允许：“目标波动 10% 方法下，A 权重 32.1%，现金 18.4%（零相关假设）”。
禁止：“建议按此比例配置/这个组合最优/应该买入 A”。权重表只是模拟结果。

## 常见陷阱（Gotchas）

- 波动率单位是年化百分比（20 表示 20%），不是小数。
- 缺失或 ≤0 的波动率按等权回退并在 stderr 标注，不能当 0 参与倒数。
- 目标波动高于组合原波动时缩放系数上限为 1，多余部分留现金。
- 零相关假设会低估分散效果，报告必须写明。

## 失败与降级

- 缺 `code`/`volatility` 列、空表或无数据行：退出码 2。
- `--target <= 0` 或方法非法：报错退出，不静默用默认值。
- 全部波动率缺失：回退等权并明确提示。
- 通用约定见 `../_shared/execution-contract.md`：输入缺失/格式错误返回非零退出码，不静默输出空表。


## 交付前自检

- [ ] 权重合计 + 现金 = 100%
- [ ] 写明方法、目标波动、零相关假设
- [ ] 无“建议配置/最优组合/应该买入”
