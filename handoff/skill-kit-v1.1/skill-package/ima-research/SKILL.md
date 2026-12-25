---
name: ima-research
version: "1.0.0"
display_name: IMA 投研情报检索
description: 当用户要求检索券商研报/公告、查某只票或某行业的研报观点、生成 A股知识库每日要点、说“查一下研报怎么说”“这个行业景气度如何”“每日要点”“情报检索”时使用；通过已连接的 ima 知识库按已验证的 9 库清单与 13 板块 folder_id 精确检索，避免重复试错。不适用于：查实时行情（用 market-quote-snapshot）、查个股基本面/估值（用 investment-data-dossier）、查本地文档（用资料库/obsidian）、推送通知（用 wecom-push）。 即使未提“研报/IMA”等关键词，只要用户描述的是从知识库找投研观点、生成每日情报要点也应加载。
agent_created: true
---

# IMA 投研情报检索（ima-research）

## Purpose

把已验证的 IMA 知识库检索配置固化为可复用流程：9 个订阅库的用途/相关度、最全研报库的 13 板块 folder_id、研报按需检索的标准调用、A股库每日要点的“当日新增判断规则”。只做客观情报检索与要点整理，不给买卖结论。

## 适用场景

- 选股池/观察池某票要查券商观点、盈利预测、核心逻辑
- 查某行业景气度、某主题研报支撑（如 ETF 轮动、反内卷）
- 生成 A股证券知识库每日要点（新闻/公告/研报三板块）
- 需要从法定公告库做补充核验

## 触发条件

- “查研报怎么说 / 券商观点 / 行业景气度 / 找策略研报”
- “每日要点 / 今日情报 / A股库更新了什么”

## 前置：读取配置

执行前读 `references/IMA检索与每日要点工作流.md`（含 9 库清单、13 板块 folder_id、三个 A股板块 folder_id、query 模板、当日判断规则）。`references/ima-snapshot.json` 是账号与库清单快照（2026-12-07），仅供参考，实际以 MCP 返回为准。

## 输入参数

- **检索式**：自然语言问题（如“贵州茅台 600519 最新研报 盈利预测”）
- **库**（可选）：默认研报库 `ima_kb_Ac5Mloiq`；公告核验用 `ima_kb_bG5vkbO3`；每日要点用 A股库 `ima_kb_ZXqIMut2`
- **板块 folder_id**（可选）：13 板块之一，用于精确限定
- **top_k**：默认 5（上限 100）

## 输出格式

1. 命中列表：标题、正文分片 snippet、研报日期（`media_meta.created_at`）、`url`（ima 客户端可打开）
2. 相关度：可用 `score.rerank_score` 内部排序（>0.95 高相关，~0.7 一般），**不必展示给用户**
3. 每日要点：按新闻/公告/研报三板块分组，每条注明来源与时间；当日新增按 `time_wording` 纯时刻规则判定
4. 元信息：检索库、板块、截止时点、检索式

## 执行逻辑

1. **研报检索**：用 `mcp__ima-mcp__search_knowledge_chunk_pro`（正文语义检索），参数 `knowledge_base_ids:["ima_kb_Ac5Mloiq"]`、`query`、`top_k:5`；需要限时板块时传对应 folder_id。**不要用 `search_knowledge_base`**（只搜库名/描述，搜不到正文）。
2. **公告核验**：用公告库 `ima_kb_bG5vkbO3` 补法定公告全文。
3. **每日要点**：对 A股库三个板块用 `get_knowledge_list` 按 `UPDATE_TS_DESC_SORT_TYPE` 排序，看 `time_wording`——纯时刻（如 `15:00`）=当天入库保留；`昨天`/`11/26` =历史跳过。`create_time_filter` 实测拿不到当日数据，不要用。
4. 输出只列客观要点与来源；涉及利润增长须提示核对扣非口径、警惕一次性收益（研报以看多为常态）。

## 常见陷阱（Gotchas）

1. `search_knowledge_base` 搜不到正文，查内容必须用 `search_knowledge_chunk_pro`。
2. `top_k` 上限 100、`knowledge_base_ids` 最多 20 个。
3. `rerank_score`/`doc_id` 不必展示给用户。
4. 当日新增判断靠 `time_wording` 纯时刻规则，`create_time_filter` 不可靠。
5. 研报普遍看多，凡“利润增长”要核对扣非口径，警惕资产重估等一次性收益粉饰。
6. 定时任务「A股库每日要点·生成并推送企业微信」ID `109c442e-...` 已存在，不要重复创建。
7. 输出文件历史路径为 `D:/我的工作台/第二大脑/...`，本机若不存在需改到当前工作区，不要硬写旧路径。

## 失败与降级

- ima 连接器未连接 → 提示用户连接，不编造研报内容。
- `search_knowledge_chunk_pro` 无命中 → 换更宽泛 query 或去掉 folder_id 限制，仍无则标注“未检索到相关研报”，不填 0。
- 库 ID 失效（快照过期）→ 以 MCP `get_knowledge_base_list` 实时结果为准，并提醒更新 references 快照。
- 当日判断拿不到 time_wording → 标注“无法判定是否当日新增”，不推测。

## 交付前自检

1. 读 references 拿到正确的库 ID 与 folder_id。
2. 用 chunk_pro 而非 base 检索；返回含 snippet 与日期。
3. 每日要点只用 time_wording 判当日，三板块分组。
4. 输出无买卖建议、无目标价；研报观点标注来源与日期。
5. 未展示 rerank_score/doc_id。

## 引用

- 完整工作流与配置：`references/IMA检索与每日要点工作流.md`
- 账号库快照：`references/ima-snapshot.json`
- 推送：`../wecom-push/SKILL.md`
