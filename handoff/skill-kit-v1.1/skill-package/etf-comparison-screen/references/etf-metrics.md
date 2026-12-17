# ETF 横向对比字段字典

| 排序键 | 主表列 | 单位 | 说明 |
|---|---|---|---|
| `net_asset_latest_yi` | `net_asset_latest_yi` | 亿元 | 基金净资产，不是申赎份额 |
| `vol_avg_20d` | `vol_avg_20d` | 元/手等原值 | 20 日均成交额，流动性参考 |
| `premium_abs` | `premium_discount_pct` | % | 脚本取绝对值；原折溢价方向见原列 |
| `ann_vol_60d_pct` | `ann_vol_60d_pct` | % | 60 日年化波动 |
| `syl_1y` / `syl_3y` | `syl_1y` / `syl_3y` | % | 区间收益，历史值 |
| `fee_rate` | `fee_rate` | %/无 | 管理费+托管费；常缺，需补官网核对 |
| `holder_inst_pct` | `holder_inst_pct` | % | 机构持有比例，定期披露 |

## 缺失处理

- 排序字段为空的行排在末尾，不按 0 处理。
- `missing_fields` 列出每只基金缺失的关键字段，交付时必须展示。
- 费率缺失率较高，不得用 0 填充后做“低费率排名”。

## 对比边界

排序仅表示按某一客观字段的位置，不代表综合优劣。若要综合打分，需用户明确权重并由 `multi-factor-scoring` 执行；本 Skill 不自行合成“优选”结论。
