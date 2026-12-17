# 接口 → 字段 → 单位 → 报告期 映射表

取数前先确认列名存在；批量接口自定义列若含不存在字段会整体失败（历史教训：分红接口的 PLAN 列）。

| 维度 | reportName / 接口 | 关键字段 | 单位 | 报告期/频率 |
|---|---|---|---|---|
| 估值快照 | RPT_VALUEANALYSIS_DET | PE_TTM, PB_MRQ, PS_TTM, PCF_OCF, PEG, TOTAL_MARKET_CAP | 倍数 / 元 | 按交易日，约5582条/日 |
| 业绩财务 | RPT_LICO_FN_CPD | EPS, BPS, ROE, GROSS_PROFIT_RATIO, revenue/yoy, netprofit/yoy | 元 / % | 按 REPORT_DATE 季报 |
| 资产负债表 | RPT_DMSK_FN_BALANCE | TOTAL_ASSETS, TOTAL_LIABILITIES 等 | 元→亿元 | 按 REPORT_DATE |
| 利润表 | RPT_DMSK_FN_INCOME | 营收/净利润等 | 元→亿元 | 按 REPORT_DATE |
| 现金流表 | RPT_DMSK_FN_CASHFLOW | NETCASH_OPERATE 等 | 元→亿元 | 按 REPORT_DATE |
| 股东户数 | RPT_HOLDERNUM_DET / F10 gdrs | HOLDER_NUM / HOLDER_TOTAL_NUM | 户 | 按季末，截面值 |
| 两融 | 东财融资融券明细 | 融资余额、融券余额 | 元→亿元 | 按交易日 |
| 公告事件 | 东财公告接口 | 标题、类型、日期 | — | 近180天按日期 |
| 分红送配 | RPT_SHAREBONUS_DET | PRETAX_BONUS_RMB | 元/10股 | 按 REPORT_DATE |
| ETF基金 | fund.eastmoney.com/pingzhongdata/CODE.js | Data_netWorthTrend, Data_fluctuationScale, Data_holderStructure, Data_assetAllocation, stockCodesNew | 净值/亿元/占比 | 日频净值 + 季度规模 |

## 变换规则

- 股息率 = PRETAX_BONUS_RMB / 10 / 最新收盘价 × 100%
- 市值亿元 = TOTAL_MARKET_CAP / 1e8；三表金额亿元 = 原值 / 1e8
- 估值分位 = 当前值在季末采样序列中的百分位；PE<0 时置空
- ETF 折溢价 = (收盘价 − 单位净值) / 单位净值 × 100%
