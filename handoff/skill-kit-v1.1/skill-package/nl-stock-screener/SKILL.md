---
name: nl-stock-screener
version: "1.1.0"
display_name: 自然语言条件选股
description: 当用户要求按 PE、ROE、营收增速、股息率、市值等条件从本地股票池筛出名单，或给出“PE 低于 20 且 ROE 高于 15%”这类中文条件表达式时使用；用户说“帮我选股”“按条件筛一下”“选出股息率高的”时也应加载。仅输出客观股票池与命中字段，不附加优劣点评、买卖提示或目标价。不适用于：多因子加权打分排序（用 multi-factor-scoring）、回测验证策略（用 a-share-backtest-engine）、补数据或核查数字（用 investment-data-dossier / data-audit-verifier）。 即使未提“选股、筛选”等关键词，只要用户描述的是这类需求也应加载。
agent_created: true
---

# 自然语言条件选股

## Purpose

把中文筛选条件转成安全的受控表达式，在本地底稿 CSV 上逐行求值，输出“符合条件的股票名单 + 命中字段值”。结果是候选清单，不是投资建议。

## When to use

- 用户说“筛出 PE 低于 20 且 ROE 大于 15% 的股票”
- 需要按财务/估值/技术字段批量过滤股票池
- 为后续回测或底稿生成候选清单

## When NOT to use

- 需要对筛出结果做“好不好/能不能买”的点评 → 本 Skill 不做
- 需要回测验证策略收益 → 用 `a-share-backtest-engine`
- 需要补数据或核查数字 → 用 `investment-data-dossier` / `data-audit-verifier`
- 输出中若出现买卖/目标价/仓位词 → 交 `compliance-output-guard` 改写

## 前置：读取共享口径

执行前读取 `../_shared/data-contracts.md` 与 `../_shared/pitfalls.md`：
- PE 为负表示亏损，分位无意义；条件中应显式加 `PE>0`。
- 缺失字段不参与判断，不能当 0。
- 估值/财务字段有报告期与披露时点，结果必须附数据日期。

## 工作流

1. **确认数据源**：默认用 `backtest/主板底稿_主表.csv`（3046 行），也可用户指定同结构 CSV。
2. **转表达式**：把中文别名映射为字段名，`且/或` 转 `and/or`；别名表见 `references/screen-fields.md`。
3. **安全求值**：`scripts/screen.py` 用 AST 白名单解析，禁止调用任意函数或属性。
4. **输出名单**：代码、名称、命中字段值、数据日期、总命中数。
5. **交付前自检**：检查是否有倾向性表述，必要时过 `compliance-output-guard`。
6. **归档**：保存表达式、CSV 路径、数据日期到报告 footer。

## 脚本

```bash
python scripts/screen.py --csv backtest/主板底稿_主表.csv --expr "PE>0 and PE<20 and ROE>10" --out pool.csv
python scripts/screen.py --csv backtest/主板底稿_主表.csv --expr "营收增速>20 and 净利润增速>20"
```

## 表述红线

允许：“符合条件 37 只，名单如下；字段缺失 12 只未纳入”。
禁止：“这 37 只更优质/值得关注/建议买入/目标价 X”。筛选是条件匹配，不是投资结论。

## 常见陷阱（Gotchas）

- PE 为负表示亏损，条件里应显式加 `PE>0`，否则会筛出亏损股。
- 缺失字段不参与判断、不能当 0；被跳过的行数要在 stderr 报告。
- 中文别名按最长匹配替换；`code`/`name` 保留字符串前导零，不转数字。
- 表达式只允许白名单 AST 节点（比较/布尔/四则/常量），不接受函数调用与属性访问。

## 失败与降级

- CSV 为空、无表头或缺少表达式引用的字段：退出码 2 并指出缺失字段。
- 无命中：明确输出“命中 0 只”并保留归一化表达式，不报错也不补样本。
- 表达式语法非法：退出码 2，提示检查运算符与别名。
- 通用约定见 `../_shared/execution-contract.md`：输入缺失/格式错误返回非零退出码，不静默输出空表。


## 交付前自检

- [ ] 输出含数据日期、总命中数、字段缺失跳过数
- [ ] 归一化后的表达式随结果一并留存
- [ ] 未出现“优质/值得关注/建议买入/目标价”
