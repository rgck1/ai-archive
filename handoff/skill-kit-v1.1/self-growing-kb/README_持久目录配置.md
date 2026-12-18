# self-growing-kb 持久目录配置

> 2026-12-18 起规则数据不再放 Skill 目录，避免升级覆盖。

## 环境变量（Windows 用户级，已设置）

- `KB_DATA_DIR` = `D://Software//self-growing-kb-data//data`
- `KB_CAND_DIR` = `D://Software//self-growing-kb-data//candidates`
- `KB_RULES_MD` = `D://Software//self-growing-kb-data//rules.md`

## 脚本默认路径

`kb.py` 的 fallback 已改为 `D:/Software/self-growing-kb-data/`，环境变量优先级更高。

## 数据文件

- `rules.jsonl` 权威规则内核（9 条，含健康细节，不上传公开仓库）
- `events.jsonl` / `signals.jsonl` 只追加事件流与信号流
- `candidates.jsonl` / `apply-log.jsonl` 审批留痕
- `seed-rules.md` / `seed-rules.jsonl` 种子原文

## 恢复

1. 复制本目录到 `D:/Software/self-growing-kb-data/`
2. 设置上列三个环境变量
3. `python kb.py status` 应显示 9 条生效规则
4. 注意：本公开仓库只提供脱敏快照，完整原文请用本地备份或私有仓库。
