---
name: factor-validation
version: "1.0.0"
display_name: 因子验证与统计检验
description: 当用户要求判断一个策略/因子是否真的有效、防过拟合、做安慰剂检验/多重比较校正/样本外验证、说“这个因子靠谱吗”“回测结果可信吗”“怎么防止过拟合”“看看统计显著性”时使用；解决“结果可不可信”，与 a-share-backtest-engine 的“跑出结果”互补。按 12 条门槛（7 硬 + 5 软）判定，硬门槛任一不过直接否决。不适用于：跑回测出净值（用 a-share-backtest-engine）、归因分解（用 strategy-attribution）、交易执行（禁止真实下单）。 即使未提“因子/检验”字样，只要用户质疑一个回测结果是否可信、是否过拟合也应加载。
agent_created: true
---

# 因子验证与统计检验（factor-validation）

## Purpose

把“策略/因子结果能不能信”固化为一套可审计门槛：12 条审查项（7 硬门槛任一不过直接否决上线，5 软门槛不过需标注风险由用户拍板）、逐日 mark-to-market 口径、安慰剂检验 pct≥0.90、BH-FDR 多重比较 q=0.10、Walk-Forward 滚动验证。补本地回测 Skill 缺失的“有效性验证”环节。

## 适用场景

- 回测跑出漂亮结果，需判断是否过拟合/口径错误
- 上线前对抗式审查（12 条清单）
- 多因子多重比较校正（BH-FDR / Bonferroni）
- 样本外、参数邻域、安慰剂、DSR/PBO 稳健性检验

## 触发条件

- “这因子靠谱吗 / 回测结果可信吗 / 防过拟合”
- “安慰剂检验 / 多重比较 / 样本外 / 统计显著性 / DSR/PBO”

## 前置：读取门槛口径

执行前读 `references/检验设计与门槛.md`（12 条清单、各检验通过门槛）与 `references/接手必读.md`（纪律与已知结论）。**关键前提：全部基于逐日 mark-to-market 净值口径；禁止引用旧平摊口径数字（夏普 5.62、日胜率 65.6% 等）作通过依据。**

## 输入参数

- **门槛判定（零依赖，可本地跑）**：`scripts/gate_check.py <result.json> [--out report.md]`，result.json 字段见脚本 docstring，缺字段判 UNKNOWN
- **重检验脚本（需 numpy/pandas + 数据文件）**：
  - `scripts/mtm_engine.py`：逐日 mark-to-market 净值引擎（依赖 xbx_engine）
  - `scripts/f2_backtest.py`：参数邻域回测
  - `scripts/dsr_pbo_check.py`：DSR / CSCV-PBO（输入 npz 日收益序列）
  - `scripts/bh_fdr_check.py`：BH-FDR(q=0.10) + Bonferroni（只读结果 JSON，零第三方依赖但需 numpy 环境路径）
  - `scripts/walk_forward.py`：滚动验证（依赖 v3_perm/v3_s02_deepdive/xbx_engine）
- 这些重脚本原路径硬编码 `D:/我的工作台/02.输出区`，使用前需按本机实际改路径，或将依赖模块一并放入同目录

## 输出格式

- `gate_check.py`：控制台逐条 `[PASS/FAIL/UNKNOWN] 类别 门槛` + 结论（否决/需用户拍板/通过）+ 可选 Markdown 报告
- 结论口径：硬门槛不过→“否决”；仅软门槛不过或有 UNKNOWN→“需用户拍板/补数据”；全过→“通过”
- 重检验脚本产出各自 JSON/Markdown 结果；引用时必须标口径与数据截止时点

## 执行逻辑

1. **先判口径**：确认结果是否逐日 MTM；若沿用平摊口径，直接判定不可信、停止后续。
2. **零依赖门槛判定**：把已知项填进 result.json，跑 `gate_check.py` 得到 PASS/FAIL/UNKNOWN 与结论。
3. **按需重检验**：若用户要实际重跑，检查本机 numpy/pandas 与数据文件是否齐备；齐备则在改好路径后运行对应脚本，不齐备则明确告知缺什么，不用空结果冒充通过。
4. **多重比较**：多因子/多试验必须做 BH-FDR(q=0.10) 或 Bonferroni；p = 1 - pct（安慰剂离散经验单尾 p 值），比较用 round(p,6)+1e-9 容差。
5. **安慰剂**：真实因子在随机分布中 pct≥0.90 才算有效；事件类因子追加逐年安慰剂；事件总数<20 统计不足，降级为描述性。
6. 结论不写“已验证有效”——历史事实源明确六组因子全部未过门槛；复用方法论，但展示时按实际判定结果。

## 常见陷阱（Gotchas）

1. 旧平摊口径把 20 日总收益平摊成固定日收益，夏普虚高约 √20、回撤隐藏——任何该口径数字一律不采信。
2. 硬门槛 1–7 任一不过直接否决，不要因为“其他指标好”放行。
3. p 值是离散经验值（1-pct），浮点边界用容差处理，否则临界样本误判。
4. 重检验脚本硬编码旧路径与依赖模块，直接跑会失败；先核对路径与依赖。
5. 本 Skill 不给买卖建议；“通过”只表示统计门槛达到，不构成投资建议。
6. UNKNOWN 不得以 0 或前值填充；数据不足就是不足。

## 失败与降级

- result.json 缺字段 → 对应门槛判 UNKNOWN，结论“需用户拍板/补数据”，不猜测。
- numpy/pandas 缺失或路径不符 → 明确列出缺失项，建议用 gate_check.py 做口径层判定，重检验待环境就绪。
- npz/结果文件不存在 → 报文件名，不生成假的通过报告。
- 脚本运行异常 → stderr 给可定位原因，不裸抛 traceback。

## 交付前自检

1. `gate_check.py --help` 正常；一份全 True 样例 → 结论“通过”。
2. 一份含 placebo_pct=0.85 的样例 → G5 FAIL、结论“否决”。
3. 一份缺字段样例 → 对应 UNKNOWN，不以 0 代替。
4. 报告中不出现旧平摊口径数字作为通过依据。
5. 输出无买卖建议、无目标价。

## 引用

- 检验设计与门槛：`references/检验设计与门槛.md`
- 接手必读：`references/接手必读.md`
- 回测 Skill：`../a-share-backtest-engine/SKILL.md`
