---
name: wecom-push
version: "1.0.0"
display_name: 企微消息推送
description: 当用户要求把情报/要点/信号推送到企业微信群、配置群机器人 webhook、做推送去重与失败重放、说“推到企微”“发到群里”“通知一下”“避免重复推送”时使用；提供统一的推送出口，按内容 SHA 或 id+status 双字段去重，失败进重试队列，超长内容自动截断。不适用于：发邮件/短信（本 Skill 只做企微）、发真实交易订单（禁止）、推送到 GitHub（用 github-token-push）、生成被推送的内容本身（用对应投研 Skill）。 即使未提“企微/推送”字样，只要用户描述的是把某条情报通知到群/机器人也应加载。
agent_created: true
---

# 企微消息推送（wecom-push）

## Purpose

把“通知到企业微信群”统一为一个出口：webhook 从环境变量或安全文件读取（不落进交付物），推送前按内容 SHA 或 id+status 去重，失败留痕进重试队列，超长内容截断。配 `references/消息类型与优先级.md` 的分级规则。

## 适用场景

- 每日要点、信息雷达、调仓状态、信号告警推送到企微群
- 需要防止同一内容重复推送
- 需要失败可重放、状态迁移（pending→success）不漏报

## 触发条件

- “推到企微 / 发到群里 / 通知一下 / 发机器人”
- “别重复推 / 推送失败重试 / 消息太长截断”

## 输入参数

- **webhook**：环境变量 `WECOM_WEBHOOK`，或安全文件（默认读本地配置；**不得写进脚本/仓库/知识库**）
- **name**：推送通道名（决定 state 文件名，如 `daily_brief`、`radar`）
- **content / sha**：消息文本与内容 SHA（由调用方计算）
- **去重模式**：`should_push`（单 SHA）/ `should_push_state`（id+status 双字段）
- **force**：强制推送（忽略去重）

## 输出格式

- `should_push` → `(True/False, 原因)`；同 SHA 成功推过返回 False 并说明时间
- `mark_ok` / `mark_fail` → 写 `push_state/<name>.json`（last_ok_sha、history≤30、pending_retry）
- `pending(name)` → 待重放项
- `wb_notify_client.notify(text, kind, all_)` → `(ok, msg)`；text 截断 1500 字、kind 限 24 字

## 执行逻辑

1. 计算内容 SHA（或 id+status 键）→ `should_push` 判定是否推。
2. 未推送过：读 webhook（环境变量优先）→ `notify()` POST 到 `/api/notify` 或群机器人 webhook；成功后 `mark_ok`，失败 `mark_fail` 进重试队列。
3. 双字段去重用于状态迁移场景（如雪球调仓 pending→success）：同一 id 的 status 变化视为新事件放行一次，避免单 SHA 漏报“已成交”。
4. 消息类型分级（P0/P1/P2/条件单）按 `references/消息类型与优先级.md`，P0 立即推、低优先级按会话窗口合并；content 超 4096 字节截断。
5. cookie/风控告警用 `cookie_alert`，服务器侧有 6 小时冷却避免刷屏。

## 常见陷阱（Gotchas）

1. webhook 是敏感凭据：只从环境变量或用户本地安全文件读，绝不写入 Skill 目录、仓库、结果文件或知识库。
2. 单 SHA 去重对“内容不变但状态变”的场景会漏报，必须用 `should_push_state`（id+status）。
3. 失败不要静默吞掉：`mark_fail` 留 pending_retry，供下次或人工重放。
4. 消息超长必须截断（企微 webhook 通常 4096 字节上限）；`notify` 已截 1500 字。
5. `push_state.py` 的 STATE_DIR 默认在脚本同目录，建议用环境变量或改为工作区持久路径，避免升级 Skill 丢失去重状态。
6. 本 Skill 只发通知，不执行任何交易；不对行情做涨跌判断。

## 失败与降级

- 无 webhook 配置 → `notify` 返回 `(False, "no_config")`，提示用户配置，不假装成功。
- 网络失败 → 返回错误原文，`mark_fail` 留痕；失败静默不影响探测主流程（借鉴 wb_notify_client 设计）。
- 凭据失效/cookie → `cookie_alert` 发告警（kind=cookie，服务器冷却 6h）。
- state 文件损坏 → `_load` 返回空状态，按首次推送处理并留痕，不崩溃。

## 交付前自检

1. `push_state` 首次 should_push=True，mark_ok 后同 SHA=False，新 SHA=True，mark_fail 后 pending 非空。
2. `should_push_state` 对 id+status 变化放行一次。
3. webhook 未配置时 notify 返回 no_config 而非异常。
4. 长文本被截断到限制内。
5. Skill 目录与交付文件无 webhook/token。

## 引用

- 消息分级规则：`references/消息类型与优先级.md`
- 推送状态模块：`scripts/push_state.py`
- 通知客户端：`scripts/wb_notify_client.py`
