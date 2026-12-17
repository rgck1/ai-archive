# 分钟级行情获取口径

## 数据源

- 主用：**baostock** 公开历史行情，`frequency=5`（5 分钟），`adjustflag=1`（后复权）。
- 备选：通达信 MCP 分钟线（抽样校验用）；腾讯分钟接口（如需，注意复权口径）。
- 环境当前 venv 为纯标准库，baostock 未安装；获取分钟数据需临时装包或外部下载后落 CSV。若装 baostock，遵守"软件装 D 盘"规则（`pip install --target D:\Software\...` 或 venv 内装但缓存指向 `D:\Software\pip-cache`）。

## CSV 格式（脚本 `load_min()` 期望）

列名：`date,time,open,high,low,close,volume,amount`
- `date`：`YYYY-MM-DD`
- `time`：含日期时间戳 `YYYY-MM-DD HH:MM:SS`，脚本取 `[11:16]` 得 `HH:MM`
- 价格：**后复权**；`amount` 字段保留但**不用于 VWAP**（未复权，见 strategy-spec.md）

## 获取要点

1. baostock 查询代码格式：`000001.SZ`（带市场后缀），与日线股票池的 `sz_000001` 命名不同，注意转换。
2. 后复权 `adjustflag=1` 必须显式指定；默认不复权会污染 VWAP 与成本基准。
3. 按交易日分组落盘，脚本自动聚合成日线基准，无需另下日线。
4. 数据量：单只 7 年 5 分钟约 8 万根 / 9MB；批量做T按需下载，控制规模。

## 与日线口径的关系

- **同源自洽**：做T用的分钟数据与买入持有基准必须来自同一份分钟数据（脚本 `aggregate_daily()` 完成聚合），禁止做T用一份源、基准用另一份源——跨源复权/时间戳差异会导致对比失真。
- 若只需日线级做T近似（无分钟数据），用 `a-share-backtest-engine` 日线口径，但须明确标注"日线近似"，不能声称分钟级实做。
