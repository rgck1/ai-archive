# 自生长 AI 知识库 · 可运行系统

本目录是「自生长 AI 知识库 · 落地决策清单」的实现，按 4 项拍板决定构建：

| 决定 | 采纳结果 |
|---|---|
| 决策 1 默认模式 | A 辅助一致性。默认严格按规则执行，挑战仅在用户说出「挑战我」时触发 |
| 决策 2 信号范围 | 采纳建议、修改词句、删除内容、重复提问，四类全采；会议录音原文与未授权第三方对话不采集 |
| 决策 3 落地形态 | A 可运行系统。纯 Python 标准库，无第三方依赖，适配本机 Python 3.13 |
| 决策 4 存储位置 | ai-archive 仓库为唯一真相源，本地目录为工作副本，ima 知识库单向镜像 |

## 目录结构

```
self-growing-kb/
├── README.md                  本说明
├── scripts/
│   ├── kb.py                  核心引擎（9 个子命令）
│   └── visualize.py           可视化看板生成器
├── data/
│   ├── seed-rules.md          原始 9 条硬性规则备份，init 的种子来源
│   ├── rules.jsonl            规则内核（可演进，状态四选一）
│   ├── events.jsonl           事件流，只追加
│   ├── signals.jsonl          信号流，只追加
│   ├── candidates.jsonl       候选变更，带审批状态
│   ├── apply-log.jsonl        审批记录，只追加
│   ├── meta.json              ID 计数器与编译游标
│   ├── ima-snapshot.json      ima 知识库元数据快照
│   └── github-snapshot.json   GitHub 仓库结构快照
└── candidates/
    └── YYYY-MM-DD.md          每日编译产出的人类可读待审批清单
```

## 五层闭环映射

| 层 | 实现 | 命令 |
|---|---|---|
| 0 规则内核 | `data/rules.jsonl`，每条含内容、原话、时间、情境标签、置信度、状态 | `read` / `apply` |
| 1 事件流 | `data/events.jsonl`，只追加，含判断、情境、证据 | `event` |
| 2 信号采集 | `data/signals.jsonl`，显式 `signal --explicit`，隐式 `reflect` | `signal` / `reflect` |
| 3 每日编译 | 比对新信号与现有规则，产出候选，不自动生效 | `compile` |
| 4 应用回流 | 工作前 `read`，工作后 `reflect`，决策进 `event` | `read` / `reflect` |

## 核心安全设计

1. AI 不能自行升级规则。`compile` 只产出候选，`apply` 由人批准后才改变规则内核。
2. 原始资料不可逆修改。`events.jsonl`、`signals.jsonl`、`apply-log.jsonl` 只追加。
3. 隐私红线前置。所有写入口调用 `guard()` 拦截令牌、手机号、身份证、邮箱，公开仓库不留敏感信息。
4. 状态四选一：生效 / 存疑 / 被取代 / 已废弃。规则永不物理删除，历史可追溯。
5. 重复审批被拒绝。已处理候选不可再次 `apply`。

## 常用命令（完整可复制）

### 工作前读规则

```bash
python "D:/我的工作台/02.输出区/ai-archive/self-growing-kb/scripts/kb.py" read
```

### 记录一条决策事件

```bash
python "D:/我的工作台/02.输出区/ai-archive/self-growing-kb/scripts/kb.py" event --type decision --content "本次决定采用本地文件作为真相源" --context "搭建自生长知识库" --evidence "决策清单第4项"
```

### 显式确认一条信号

```bash
python "D:/我的工作台/02.输出区/ai-archive/self-growing-kb/scripts/kb.py" signal --kind adopt --rule-id R001 --detail "本次严格按安全红线执行" --explicit
```

### 工作后回流

```bash
python "D:/我的工作台/02.输出区/ai-archive/self-growing-kb/scripts/kb.py" reflect --rule-id R002 --adopted --detail "扫描个人目录只出报告，未做任何删改"
```

### 编译新信号并查看候选

```bash
python "D:/我的工作台/02.输出区/ai-archive/self-growing-kb/scripts/kb.py" compile
python "D:/我的工作台/02.输出区/ai-archive/self-growing-kb/scripts/kb.py" status
```

### 批准或驳回候选

```bash
python "D:/我的工作台/02.输出区/ai-archive/self-growing-kb/scripts/kb.py" apply --candidate C0001 --approve --reason "证据充分，情境标签匹配"
python "D:/我的工作台/02.输出区/ai-archive/self-growing-kb/scripts/kb.py" apply --candidate C0001 --reject --reason "证据不足，观察后再定"
```

### 显式挑战模式

```bash
python "D:/我的工作台/02.输出区/ai-archive/self-growing-kb/scripts/kb.py" challenge
python "D:/我的工作台/02.输出区/ai-archive/self-growing-kb/scripts/kb.py" challenge --rule-id R002
```

### 生成第二大脑可视化看板

```bash
python "D:/我的工作台/02.输出区/ai-archive/self-growing-kb/scripts/visualize.py"
```

### 同步到 GitHub 并核对

```bash
python "D:/我的工作台/工作台联动/sync_ai_archive_auto.py"
python "D:/我的工作台/工作台联动/sync_ai_archive_auto.py" --verify
```

## 与 ima 知识库的关系

ima 是只读镜像与检索入口，不参与真相源写入。当前连接器提供列举、检索、读正文，缺少全量导出与图谱能力，因此采用「快照 + 可视化」路径：

1. 通过 MCP 拉取知识库清单与条目元数据，写入 `data/ima-snapshot.json`。
2. `visualize.py` 读取快照与规则内核，生成自包含 HTML 看板。
3. 需要刷新时重新拉取快照，再跑一次 `visualize.py`。

## 测试隔离

系统支持三个环境变量，用于在不污染生产数据的前提下做回归测试：

| 变量 | 作用 | 默认值 |
|---|---|---|
| `KB_DATA_DIR` | 数据文件目录 | `self-growing-kb/data` |
| `KB_CAND_DIR` | 候选清单目录 | `self-growing-kb/candidates` |
| `KB_RULES_MD` | rules.md 路径 | `ai-archive/rules.md` |

测试前把 `seed-rules.md` 复制到临时 data 目录，再设置三个变量指向临时目录。切勿直接对生产数据做审批测试。

## 已知边界

1. ima 订阅库条目数极大（最大的超过 140 万条），快照只记录元数据，不抓正文。
2. GitHub 连接器在当前会话只能读，写入走本机凭据脚本 `sync_ai_archive_auto.py`。
3. `compile` 的聚合规则是确定性最小集，语义判断由 `candidate` 命令人工登记，避免 AI 自行脑补。
4. 规则变更保留旧版快照在 `history` 字段，但 `rules.md` 生成区只显示当前版本，旧版需读 `rules.jsonl`。
