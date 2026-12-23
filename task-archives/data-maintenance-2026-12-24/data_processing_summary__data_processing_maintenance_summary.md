# 数据处理与维护流程汇总报告

生成时间：2026-12-24T02:16:13.155366

## 一、整理后的数据范围

- 总文件数：**5891**，总大小：**0.8 GB**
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

- 定时：每日 09:30（交易日盘前）；去重：按 (source_name, sync_date, status=success) 查重 + 文件 MD5 哈希
- 同步库：`D:\新建文件夹\2026-12-18-21-58-36\sync_records.db`；日志：`D:\新建文件夹\2026-12-18-21-58-36\logs\data\daily_sync.log`
- 本次实测：5/5 数据源同步成功（新浪股票/ETF返回0条，北向/两融/龙虎榜各1条）

| 数据源 | 最近更新 | 状态 |
|---|---|---|
| 新浪股票数据 | 2026-12-24 | success |
| 新浪ETF数据 | 2026-12-24 | success |
| 通达信两融数据 | 2026-12-24 | success |
| 东方财富北向资金 | 2026-12-24 | success |
| 通达信龙虎榜 | 2026-12-24 | success |

## 四、无用数据判定与清理结果

| 规则 | 判定条件 | 动作 | 优先级 |
|---|---|---|---|
| empty_files | size=0 | delete | 1 |
| temp_files | ext in [.tmp,.temp,.bak] | delete | 1 |
| incomplete_data | CSV 缺必需字段/解析失败 | delete | 1 |
| old_logs | age>=30天 | archive | 2 |
| duplicate_files | MD5重复 | delete_oldest | 2 |
| old_backups | age>=90天 | delete | 3 |

最近一次清理清单：2026-12-24T00:41:15.207640，候选 5 个，风险分布 高=5 / 中=0 / 低=0

安全机制：删除前生成待清理清单JSON（含风险等级与处理建议），confirm=False 默认不执行；高风险项需人工确认

**实际执行清理（会话 cleanup_20261224_021452）**：依据清单 `to_cleanup_list_20261224_021455.md` 移入隔离区 **167 个文件，释放 433.14 MB**（155 个 MD5 完全重复副本 + 9 个 0 字节测试文件 + 3 个损坏/垃圾文件），重复文件组 105→0，质量问题 12→0；所有主副本均保留，隔离区可随时恢复。

另有 5 个新同步文件被规则引擎标为高风险（表头缺少 code 字段），已保留待修复，未误删。

## 五、维护计划

- daily: 数据同步(09:30)
- weekly: 清理清单分析(周一)；数据质量检查(周三)
- monthly: 归档与过期清理(月末)
- quarterly: 全面资产盘点()

## 六、后续建议

1. 执行标准化迁移（data_standardization.execute_standardization(confirm=True)）
2. 配置每日 09:30 Windows 计划任务调用 daily_data_sync.py
3. 每周一运行 data_cleanup_tool_main.py 生成待清理清单，人工确认后再执行删除
4. 修复新浪行情解析（当前股票/ETF返回0条），避免空数据落盘
5. 修正新同步数据的 CSV 表头使其符合 date/code 必需字段规范
6. 定期备份 sync_records.db 与 cleanup_records.db 日志库