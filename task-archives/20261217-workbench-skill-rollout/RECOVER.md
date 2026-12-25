# RECOVER — 恢复命令

## 1. 拉取归档包并逐文件校验（在任意机器的新目录执行）

```bash
python "C:/Users/Administrator/.workbuddy/skills/task-resume/scripts/fetch_task.py" \
  "https://raw.githubusercontent.com/rgck1/ai-archive/main/task-archives/20261217-workbench-skill-rollout" \
  "D:/新建文件夹/2026-12-02-21-55-42/task-resume-drill-20261217"
```

若 raw 域名被拦截，附加 API 回退参数（公开读，无需令牌）：

```bash
python "C:/Users/Administrator/.workbuddy/skills/task-resume/scripts/fetch_task.py" \
  "https://raw.githubusercontent.com/rgck1/ai-archive/main/task-archives/20261217-workbench-skill-rollout" \
  "D:/新建文件夹/2026-12-02-21-55-42/task-resume-drill-20261217" \
  --repo rgck1/ai-archive --bundle task-archives/20261217-workbench-skill-rollout --branch main
```

期望输出：`ALL_MATCH = True`

## 2. 恢复后阅读顺序

1. `CONTEXT.md` — 背景与目标
2. `STATUS.md` — 已完成/未完成与关键决策
3. `TASKS.md` — 待办清单
4. `RECOVER.md` — 本文件

## 3. 重新打包（修改四件套后）

```bash
python "C:/Users/Administrator/.workbuddy/skills/task-archive/scripts/pack_task.py" \
  "D:/新建文件夹/2026-12-02-21-55-42/task-archives/20261217-workbench-skill-rollout" \
  --task-id "20261217-workbench-skill-rollout" \
  --title "投资工作台Skill落地与交接演练" \
  --workspace "D:/新建文件夹/2026-12-02-21-55-42"
```

期望输出：`ALL_MATCH_READY = True`

## 4. 重新上传（需要 Contents: read & write 令牌）

```bash
python "D:/新建文件夹/2026-12-02-21-55-42/eval/push_and_verify.py" \
  --repo rgck1/ai-archive --branch main \
  --src "D:/新建文件夹/2026-12-02-21-55-42/task-archives/20261217-workbench-skill-rollout" \
  --prefix "task-archives/20261217-workbench-skill-rollout" \
  --message "docs: add workbench rollout task archive" <令牌文件路径>
```
