---
name: etf-comparison-screen
version: "1.1.0"
display_name: ETF筛选横向对比
description: 当用户要求按费率、规模、成交额、折溢价、跟踪误差等客观字段对多只 ETF 做横向对比或排序时使用；用户说“这几只ETF排个序”“同主题ETF横向比一下”“按规模/流动性对比”时也应加载。只按用户指定字段排名并标注缺失，不输出“选哪只更好”的主观结论或买卖建议。不适用于：查单只 ETF 的净值/折溢价明细（用 etf-nav-premium）、ETF 收益回测排名（用 etf-backtest-suite）、判断哪只值得买（本 Skill 不提供）。 即使未提“对比、排序”等关键词，只要用户描述的是这类需求也应加载。
agent_created: true
---

# ETF筛选横向对比

## Purpose

把 ETF 横向比较固化为“指定字段 + 排序 + 缺失标注”的客观表：净资产规模、日均成交额、折溢价绝对值、年化波动、费率、历史净值点数等。排序是字段排名，不是投资优选。

## When to use

- 用户给出一组 ETF，要求“按规模/流动性/折溢价排个序”
- 需要对比同主题 ETF 的客观字段
- 为 ETF 回测或简报提供候选表

## When NOT to use

- 需要单位净值/累计净值/折溢价明细 → 用 `etf-nav-premium`
- 需要 ETF 回测收益 → 用 `etf-backtest-suite`
- 需要判断“哪只更值得买” → 本 Skill 不提供
- 结论若出现买卖/目标价/仓位词 → 交 `compliance-output-guard`

## 前置：读取共享口径

执行前读取 `../_shared/data-contracts.md` 与 `../_shared/pitfalls.md`：
- `net_asset_latest_yi` 是净资产（亿元），不是份额。
- `premium_discount_pct` 是百分比，取绝对值时保留原值列。
- 费率字段常缺失，缺失必须标注，不能填 0。

## 工作流

1. **确认数据源**：默认 `backtest/ETF底稿_主表.csv`（25 只），也可用户指定同结构 CSV。
2. **选择字段**：`--sort` 指定排序字段，默认 `net_asset_latest_yi`。
3. **运行脚本**：`scripts/compare.py`，输出排序表与缺失字段。
4. **交叉核对**：需要净值时并行调用 `etf-nav-premium`；需要收益排名时用 `etf-backtest-suite`。
5. **交付**：表格 + 数据日期 + 排序字段 + 缺失说明；不写“优选/推荐”。

## 脚本

```bash
python scripts/compare.py --csv backtest/ETF底稿_主表.csv --sort vol_avg_20d --top 10
python scripts/compare.py --csv backtest/ETF底稿_主表.csv --codes 510300,159919 --sort premium_abs
```

## 表述红线

允许：“按净资产规模降序，510300 排第 1；费率字段 25 只中 23 只缺失”。
禁止：“规模最大的 510300 最优选/建议配置/流动性最好所以可以买”。字段排名不等于投资结论。

## 常见陷阱（Gotchas）

- `net_asset_latest_yi` 是净资产（亿元），不是份额。
- `premium_discount_pct` 按绝对值排序时，输出表仍保留原值列，避免把正负折溢价混为一谈。
- 费率字段常缺失，不能当 0 参与排序，缺失行排在末尾并标注。
- `--codes` 过滤后可能没有匹配行，应报错而不是输出空表。

## 失败与降级

- CSV 缺少 `code` 或排序字段：退出码 2 并打印当前表头。
- 文件为空或筛选后无数据：退出码 2，不返回“成功 0 行”。
- 排序字段缺失的行单独计数并展示在末尾。
- 通用约定见 `../_shared/execution-contract.md`：输入缺失/格式错误返回非零退出码，不静默输出空表。


## 交付前自检

- [ ] 写明排序字段、方向、总行数与缺失数量
- [ ] 表内同时保留原始值与绝对值（如适用）
- [ ] 未出现“优选/推荐/最优选”类结论
