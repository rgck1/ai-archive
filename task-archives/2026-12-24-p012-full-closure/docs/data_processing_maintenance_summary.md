# 数据处理与维护流程汇总报告

生成时间：2026-12-24T02:42:19.780341

## 一、整理后的数据范围

- 总文件数：**5891**，总大小：**1.37 GB**（1405.57 MiB；按汇总字节换算，避免逐文件四舍五入低估）
- 重复文件组：0；数据质量问题：0

| 目录 | 路径 | 文件数 | 大小(MB) |
|---|---|---:|---:|
| main_data | D:\新建文件夹\2026-12-18-21-58-36\output | 5853 | 1398.72 |
| backup | D:\新建文件夹\2026-12-18-21-58-36\multi_source_backup | 6 | 0.09 |
| douyin_data | D:\新建文件夹\2026-12-18-21-58-36\douyin_new | 32 | 6.76 |

文件类型分布：financial_data=5215，python_script=39，structured_data=200，web_page=20，markdown=54，text=47，system_log=64，unknown=41，audio=44，video=32，image=135

## 二、统一结构与存放规则

标准目录：`data/{raw,processed,daily,historical,backup,temp}`、`reports/{daily,weekly,monthly,quarterly,annual}`、`logs/{system,data,errors}`、`scripts/`、`config/`

源目录映射：
- `output/` → `data_standardized/data/processed/`
- `multi_source_backup/` → `data_standardized/data/backup/`
- `douyin_new/` → `data_standardized/data/raw/douyin/`

## 三、每日自动下载与同步（避免重复导入）

- 定时：每日 09:30（交易日盘前；注册脚本 register_daily_sync_task.py）；去重：按 (source_name/sync_date/status=success) 查重 + 文件 MD5 哈希 + 空文件自动重拉
- 同步库：`D:\新建文件夹\2026-12-18-21-58-36\sync_records.db`；日志：`D:\新建文件夹\2026-12-18-21-58-36\logs\data\daily_sync.log`
- 本次实测：5/5 数据源同步成功，全部 CSV 均含 date/code 规范字段且非空；重复执行自动跳过（0重复导入）

| 数据类型 | 最新文件 | 行数 | date/code合规 |
|---|---|---:|---|
| dragon_tiger | dragon_tiger_2026-12-24.csv | 161 | 是 |
| etf | etf_2026-12-24.csv | 100 | 是 |
| margin | margin_2026-12-24.csv | 200 | 是 |
| northbound | northbound_2026-12-24.csv | 4 | 是 |
| stock | stock_2026-12-24.csv | 100 | 是 |

| 数据源 | 最近更新 | 状态 |
|---|---|---|
| 通达信龙虎榜 | 2026-12-24 | success |
| 通达信两融数据 | 2026-12-24 | success |
| 东方财富北向资金 | 2026-12-24 | success |
| 新浪ETF数据 | 2026-12-24 | success |
| 新浪股票数据 | 2026-12-24 | success |

## 四、无用数据判定与清理结果

| 规则 | 判定条件 | 动作 | 优先级 |
|---|---|---|---|
| empty_files | size=0 | delete | 1 |
| temp_files | ext in [.tmp,.temp,.bak] | delete | 1 |
| incomplete_data | CSV 缺必需字段/解析失败 | delete | 1 |
| old_logs | age>=30天 | archive | 2 |
| duplicate_files | MD5重复 | delete_oldest | 2 |
| old_backups | age>=90天 | delete | 3 |

规则引擎最近一次复查清单（非实际执行清单）：2026-12-24T00:41:15.207640，候选 5 个，风险分布 高=5 / 中=0 / 低=0；该 5 项已通过统一 CSV 结构修复，现全部合规并保留未删。实际执行清理见下段。

安全机制：删除前生成待清理清单JSON（含风险等级与处理建议），confirm=False 默认不执行；高风险项需人工确认

**实际执行清理（会话 cleanup_20261224_021452）**：依据清单 `to_cleanup_list_20261224_021455.md` 移入隔离区 **167 个文件，释放 433.14 MB**（155 个 MD5 完全重复副本 + 9 个 0 字节测试文件 + 3 个损坏/垃圾文件），重复文件组 105→0，质量问题 12→0；所有主副本均保留，隔离区可随时恢复。

此前 5 个新同步文件表头缺 code 字段的高风险项已通过统一 CSV 结构修复，现全部合规。

## 五、维护计划

- daily: 数据同步(09:30)
- weekly: 清理清单分析(周一)；数据质量检查(周三)
- monthly: 归档与过期清理(月末)
- quarterly: 全面资产盘点(data_asset_inventory_simple.py)

## 六、后续建议

1. 在沙箱外以本机 Python 运行 register_daily_sync_task.py 完成每日09:30 Windows计划任务注册（沙箱禁止 schtasks.exe）
2. 按需执行全量标准化迁移（data_standardization.execute_standardization(confirm=True)），迁移前先备份回测输入
3. 每周一运行 data_cleanup_tool_main.py 生成待清理清单，人工确认后再执行删除
4. 定期备份 sync_records.db 与 cleanup_records.db 日志库
## 历史过程文件说明与每日同步→回测库合并链路（2026-12-24 补记）

- **清理隔离区/清单**：`data_cleanup/quarantine/` 为空目录；`cleanup_report_20261224_024226.json`、`024240.json`（287B）为修复 SQLite 列异常时的诊断报告，非有效清理结果；实际执行的唯一清理会话为 `cleanup_20261224_021452`（167 文件 / 433.14 MB），对应清单 `to_cleanup_list_20261224_021455.json/.md`；其余 3 组清单已加 `DRYRUN_ABORTED_` 前缀。两个空会话目录已删除。
- **分片下载记录**：根目录 `download_*_result_all.json`、`sina_*_result_*.json` 为早期分片下载/重试记录（含 ok=0/skip=3），仅作过程留痕，不代表最终数据状态。
- **每日同步→回测库合并链路**：`daily_data_sync.py` 已修复为全量抓取（3193 股 / 1755 ETF / 200 两融 / 200 龙虎榜 / 4 北向）；`daily_incremental_merger.py` 从新浪/腾讯前复权日 K 接口按 `date/code` 幂等追加到 `output/wudim_data/` 的 qfq 历史库，自动对齐 volume 量纲并做日期、OHLC、涨跌幅校验，生成回滚日志 `data_cleanup/merge_rollback/`。本次已并入 2026-12-23、12-24 两个交易日（3181/3193 股、1738/1755 ETF 更新至 12-24）。
