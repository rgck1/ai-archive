#!/usr/bin/env python3
"""生成 Skill包全网评估与优化报告 HTML（离线单文件）。"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EDGE = json.loads((ROOT / "eval/skill_eval_report.json").read_text(encoding="utf-8"))
HAPPY = json.loads((ROOT / "eval/skill_happy_report.json").read_text(encoding="utf-8"))
TRIG = json.loads((ROOT / "eval/trigger_proxy_report.json").read_text(encoding="utf-8"))

SKILLS = [
    ("a-share-backtest-engine", "2.1.0", "回测/胜率/单只与批量", "4 条口径陷阱（qfq 失真、口径混排、未来函数、占位字段）", "backtest.example.py 实跑通过；依赖项目引擎"),
    ("etf-backtest-suite", "1.1.0", "ETF回测/定投网格哪个收益高", "4 条（IRR 方向、移动止盈首买、MACD 口径、区间不可混排）", "无独立脚本（调用项目 backtest/ 脚本）；文档与引用校验通过"),
    ("intraday-t-backtest", "1.1.0", "做T/正T反T/5分钟", "4 条（四条红线、每日一轮T、单标的局限、涨跌停未拦截）", "脚本依赖项目 backtest.py + 5 分钟 CSV，未在本轮重跑；结构校验通过"),
    ("market-quote-snapshot", "1.1.0", "行情/现价/一屏速览", "4 条（不复权快照、停牌与失败区分、盘后口径、单位）", "fetch_quotes.py：实跑通过（600000/510300）"),
    ("multi-timeframe-technicals", "1.1.0", "指标/MACD/RSI/多周期", "4 条（窗口不足填 -、周月聚合、口径隔离、qfq 失真）", "compute_indicators.py：实跑通过"),
    ("etf-nav-premium", "1.1.0", "净值/折溢价/IOPV", "4 条（单位/累计净值、规模单位、跨日近似、公式）", "fetch_nav.py：实跑通过（510300）"),
    ("etf-comparison-screen", "1.1.0", "ETF对比/排序", "4 条（净资产单位、绝对值保留原值、费率缺失、过滤为空）", "compare.py：实跑通过；新增缺列/空表校验"),
    ("nl-stock-screener", "1.1.0", "选股/中文条件筛选", "4 条（负 PE、缺失不当 0、前导零、AST 白名单）", "screen.py：实跑通过；新增缺列/空表校验"),
    ("portfolio-health-check", "1.1.0", "持仓体检/集中度/回撤", "4 条（净值排序、行业未计算、HHI 公式、估值来源）", "check.py：实跑通过"),
    ("announcement-financial-digest", "1.1.0", "读财报/公告要点/归母", "4 条（字段不可互换、单位不换算、多候选、扫描 PDF）", "extract_financials.py：实跑通过"),
    ("announcement-event-risk", "1.1.0", "公告排雷/立案减持问询", "4 条（否定句误命中、同义词重复、日期回退、PDF 无文本层）", "scan.py：实跑通过；新增空文件/全部无效校验"),
    ("compliance-output-guard", "1.1.0", "合规/荐股嫌疑/中性改写", "4 条（免责声明只降级、词表局限、矛盾表述、非中文）", "scan_text.py：实跑通过；新增空文本校验"),
    ("daily-research-brief", "1.1.0", "简报/晨会/每日汇总", "4 条（source 必填、跨日近似、无外链 JS、定时需确认）", "render_brief.py：实跑通过"),
    ("event-attribution", "1.1.0", "归因/为什么涨跌", "4 条（空 code 弱相关、置信度规则、时间戳、非因果）", "attribute.py：实跑通过；新增表头/空表校验"),
    ("multi-factor-scoring", "1.1.0", "打分/因子/行业中性化", "4 条（负 PE、缺失中性 0、winsor 顺序、同一时点）", "score.py：实跑通过"),
    ("portfolio-optimizer", "1.1.0", "权重/目标波动/波动率倒数", "4 条（百分比单位、缺失回退、缩放上限、零相关假设）", "optimize.py：修复 --help 崩溃；新增缺列/空表校验"),
    ("strategy-attribution", "1.1.0", "归因/选股择时/收益拆解", "4 条（pnl 优先、收益率之和≠组合收益、未计算、无未来数据）", "attribute.py：实跑通过"),
    ("execution-algo-planner", "1.1.0", "拆单/TWAP/VWAP/参与率", "4 条（单位一致、整手取整、跨日向上取整、参考带）", "plan.py：实跑通过"),
    ("nl-strategy-to-backtest", "1.1.0", "策略描述转配置/自然语言转回测", "4 条（关键词漏条件、未命中出骨架、不绕过引擎、常见歧义）", "translate.py：实跑通过"),
    ("paper-trading-simulator", "1.1.0", "模拟盘/纸上交易/T+1", "4 条（T+1 可卖量、整手拒单、FIFO 成本、估值近似）", "paper.py：实跑通过；新增表头/空表校验"),
    ("data-audit-verifier", "2.1.0", "核查/数字准确吗/来源", "4 条（全量不抽样、同尺寸哈希、占位值、双源不一致）", "audit_template.py：新增 --root/--out 与空目录校验，实跑通过"),
    ("investment-data-dossier", "2.1.0", "底稿/补数据/估值分位/股东户数", "4 条（负 PE 分位、ETF 单位、股东户数双源差异、两融覆盖）", "无独立脚本（调用项目取数脚本）；引用与结构校验通过"),
    ("storage-audit-cleanup", "2.1.0", "清理/瘦身/重复文件/占用", "4 条（个人目录只读、gzip 哈希核验、不碰结论数据、≤10 文件/批）", "新增内置 scripts/scan_storage.py（--root/--out），实跑通过"),
    ("strategy-consolidator", "2.1.0", "策略整合/精简/执行清单", "4 条（两两判断给依据、保留不适用、新人语言、铁律非建议）", "无脚本；模板/引用校验通过"),
    ("strategy-research-extractor", "2.1.0", "策略检索/综述/规则提取", "4 条（指标键存在性、cross_up、不可回测标注、状态机标注）", "无脚本；schema 与引用校验通过"),
]

ISSUES = [
    ("P0", "portfolio-optimizer/scripts/optimize.py --help 崩溃", "argparse help 文本含未转义 `%`（ValueError），任何 `--help` 调用直接 traceback", "改为“年化百分比口径”；补 --csv 缺列/空表校验（退出码 2）", "59/59 边界测试通过"),
    ("P0", "8 个脚本空文件/缺列时静默返回 0", "scan.py、extract_financials.py、scan_text.py、compare.py、event-attribution/attribute.py、screen.py、paper.py、optimize.py 对空输入或畸形 CSV 输出空表并 exit 0，违反“显式失败信号”", "统一改为 stderr 说明原因 + 退出码 2；空文本/全部文件不可读同样报错", "边界测试 47/62 → 59/59"),
    ("P1", "5 个 Skill 的 `_shared/` 相对路径漏写 `../`", "a-share-backtest-engine、etf-backtest-suite、intraday-t-backtest、investment-data-dossier 引用了不存在的 `_shared/pitfalls.md` 等", "统一改为 `../_shared/...`", "108 处引用全部可达，0 死链"),
    ("P1", "storage-audit-cleanup 提到不存在的 `scripts/scan_storage.py`", "Skill 不可自包含，脱离项目目录即失效；且扫描脚本只能扫项目根并写死输出位置", "新增内置 scripts/scan_storage.py（--root/--out/--no-dup-hash/--quiet，只读），同步改 SKILL.md 用法", "临时目录 3 文件/1 重复组实测通过；缺目录 exit 2"),
    ("P1", "data-audit-verifier 模板脚本无 CLI、固定扫当前目录并在 cwd 写文件", "误在项目根运行会遍历全部 CSV 并在根目录落文件，且无空目录处理", "加 argparse（--root/--out）、目录不存在/无 CSV 返回 2", "实跑：2 CSV、1 重复组、exit 0"),
    ("P2", "25 条 description 缺负向边界与隐性触发句", "多数只有“当用户…时使用”，未写“不适用于谁”、未覆盖“用户没说关键词但意图相同”的说法（调研显示模型倾向 undertrigger）", "全部重写：适用场景+口语触发说法+不适用于（改用 X）+“即使未提…也应加载”，长度 172–324 字符（上限 1024）", "触发代理：正向 51/51，负向 47/49"),
    ("P2", "全部 Skill 缺少 Gotchas / 失败降级 / 交付前自检", "反直觉事实、异常路径、完成判据散落或缺失，易出现“输出漂移/错误被吞”", "25 个各补 3 节（各 4 条陷阱、3 条降级、3–4 条可勾选自检），新增 `_shared/execution-contract.md` 统一退出码/缺失值/五步自检", "结构校验 25/25 通过；SKILL.md 61–94 行"),
    ("P2", "个人目录清理请求被写在“不适用”里，语义矛盾", "storage-audit-cleanup 旧文写“个人目录清理请求→不适用”，但实际应触发后只读扫描并拒绝直接删除", "改为“不适用于未指定范围就清理；个人目录请求先只读出报告”，安全红线保留在正文 8 条", "人工复核通过"),
    ("未改", "intraday-t-backtest 依赖项目目录 backtest/backtest.py 与分钟 CSV", "包内副本不能独立运行（缺依赖会失败）", "本轮保留并在 SKILL.md“失败与降级”写明依赖检查；未拆分为独立可运行包（须带 backtest.py 与示例数据）", "文档已注明，列为本轮限制"),
]

LIMITS = [
    "触发测试是**静态代理**（IDF n-gram 重叠），不是真实大模型触发测试；正式验证需刷新会话后用自然语言重测。剩余 2 条负向误判（“写一段产品介绍文案”命中 compliance、“筛选 PE<20 且 ROE>15”命中 multi-factor）属代理无法区分语义的已知情况，非描述错误。",
    "新装/更新 Skill 需刷新会话或重启 WorkBuddy 后才进入自动触发列表；本会话内的触发评估只能靠静态审计与脚本实跑。",
    "行情/净值脚本的真实联网测试依赖腾讯/东财接口可用性；接口改版或限流时结果会退化（脚本已有失败退出与“待核实”标注）。",
    "intraday-t-backtest 仍依赖项目 `backtest/` 目录与分钟数据，包内无法独立跑通；且其示例结果仅来自 000001 单标的，不可泛化。",
    "etf-backtest-suite、investment-data-dossier、strategy-consolidator、strategy-research-extractor 为流程型 Skill，无自带脚本，本轮只做了结构/引用/资产校验，未做数值回归。",
    "估值分位（季度采样近似）、两融覆盖率、股东户数双源差异等数据口径限制依然存在，相关 Skill 已在 Gotchas 中披露，不能靠 Skill 优化消除。",
    "合规扫描为规则词表，无法识别隐含诱导；免责声明只会降级为 review，不构成法律意见。",
    "25 个 Skill 的 description 合计约 6.2k 字符，若宿主的技能列表预算很紧，仍可能被截断；届时应优先保留高频 Skill 并压缩描述。",
]


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def main() -> int:
    edge_s = EDGE["summary"]
    happy_s = HAPPY["summary"]
    trig_s = TRIG["summary"]
    rows_issues = "".join(
        f"<tr><td><span class='tag t-{lv.lower() if lv.startswith('P') else 'keep'}'>{esc(lv)}</span></td>"
        f"<td><b>{esc(t)}</b></td><td>{esc(d)}</td><td>{esc(f)}</td><td>{esc(v)}</td></tr>"
        for lv, t, d, f, v in ISSUES
    )
    rows_skills = "".join(
        f"<tr><td><code>{esc(n)}</code></td><td>v{esc(v)}</td><td>{esc(t)}</td><td>{esc(g)}</td><td>{esc(s)}</td></tr>"
        for n, v, t, g, s in SKILLS
    )
    rows_happy = "".join(
        f"<tr><td><code>{esc(r['skill'])}</code></td><td>{esc(r['script'].split('/')[-1])}</td>"
        f"<td>{'联网' if r['kind']=='network' else '本地'}</td><td>{r['exit']}</td>"
        f"<td>{'通过' if r['pass'] else '失败'}</td><td>{'一致' if r['deterministic'] else '不一致'}</td></tr>"
        for r in HAPPY["results"]
    )
    rows_trig_fail = "".join(
        f"<tr><td>{'应触发' if r['kind']=='should_trigger' else '不应触发'}</td><td><code>{esc(r['skill'])}</code></td>"
        f"<td>{esc(r['query'])}</td><td><code>{esc(r['top1'])}</code></td></tr>"
        for r in TRIG["rows"] if not r["pass"]
    )
    limits = "".join(f"<li>{esc(x)}</li>" for x in LIMITS)

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Skill包 全网评估与优化报告</title>
<style>
:root{{--bg:#f6f7f9;--card:#fff;--ink:#1c2430;--muted:#667085;--line:#e4e7ec;--accent:#1f6feb;--good:#0f7b3d;--warn:#b54708;--bad:#b42318}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--ink);font:14px/1.65 "Microsoft YaHei","PingFang SC",system-ui,sans-serif}}
.wrap{{max-width:1180px;margin:0 auto;padding:28px 20px 60px}}
header{{margin-bottom:18px}}
h1{{font-size:24px;margin:0 0 6px}}
.meta{{color:var(--muted);font-size:12.5px}}
.kpis{{display:grid;grid-template-columns:repeat(5,1fr);gap:12px;margin:18px 0}}
.kpi{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px}}
.kpi b{{display:block;font-size:22px;letter-spacing:-.5px}}
.kpi span{{color:var(--muted);font-size:12px}}
section{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px 20px;margin:14px 0}}
h2{{font-size:17px;margin:0 0 10px}}
h3{{font-size:14px;margin:14px 0 6px}}
table{{width:100%;border-collapse:collapse;font-size:12.8px}}
th,td{{text-align:left;padding:8px 9px;border-bottom:1px solid var(--line);vertical-align:top}}
th{{background:#f9fafb;color:#475467;font-weight:600;position:sticky;top:0}}
code{{background:#f2f4f7;border-radius:4px;padding:1px 5px;font-size:12px}}
.tag{{display:inline-block;padding:1px 7px;border-radius:99px;font-size:11px;font-weight:700;color:#fff}}
.t-p0{{background:var(--bad)}} .t-p1{{background:var(--warn)}} .t-p2{{background:#475467}} .t-keep{{background:#6941c6}}
ul{{margin:6px 0 0 18px;padding:0}} li{{margin:4px 0}}
.two{{display:grid;grid-template-columns:1.15fr .85fr;gap:14px}}
.small{{color:var(--muted);font-size:12px}}
a{{color:var(--accent);text-decoration:none}}
.box{{border:1px solid var(--line);border-radius:10px;padding:10px 12px;background:#fbfcfe}}
.ok{{color:var(--good);font-weight:600}}
@media (max-width:900px){{.kpis{{grid-template-columns:repeat(2,1fr)}}.two{{grid-template-columns:1fr}}}}
</style>
</head>
<body><div class="wrap">
<header>
  <h1>Skill 包 · 全网评估与优化报告</h1>
  <div class="meta">评估日期 2026-12-16 ｜ 对象：skill-package 下 25 个投研 Skill + 2 个支撑层 ｜ 环境：Python 3.13.14（D:\\Software\\venvs\\astock-bt）｜ 性质：方法/工程评估，不构成投资建议</div>
</header>

<div class="kpis">
  <div class="kpi"><b>25</b><span>Skill 全部完成优化并升版</span></div>
  <div class="kpi"><b>{edge_s['checks_passed']}/{edge_s['checks_total']}</b><span>边界输入测试通过</span></div>
  <div class="kpi"><b>{happy_s['passed']}/{happy_s['cases']}</b><span>happy-path 通过 · {happy_s['deterministic']}/{happy_s['cases']} 重复一致</span></div>
  <div class="kpi"><b>{trig_s['pos_hit']}/{trig_s['pos_total']}</b><span>正向触发代理命中 · 负向 {trig_s['neg_ok']}/{trig_s['neg_total']}</span></div>
  <div class="kpi"><b>0</b><span>SKILL.md 引用死链（108 处检查）</span></div>
</div>

<section>
<h2>1. 结论摘要</h2>
<ul>
<li><b>触发条件</b>：25 条 description 全部重写为「适用场景 + 用户口语触发说法 + 不适用于（改用 X）+ 即使未提某某关键词也应加载」，长度 172–324 字符，远低于 1024 上限。</li>
<li><b>指令清晰度与稳定性</b>：每个 Skill 新增「常见陷阱（Gotchas）」「失败与降级」「交付前自检」三节；新增 <code>_shared/execution-contract.md</code> 统一退出码、缺失值、输出稳定性与五步自检。</li>
<li><b>边界处理</b>：修复 1 个 <code>--help</code> 崩溃、8 个脚本“空输入静默成功”、5 处共享层死链、1 处不存在的内置脚本引用、1 个无 CLI 的核查模板。</li>
<li><b>实际使用效果</b>：17 个脚本 59 项边界测试全过、17 个 happy-path 用例全过且重复运行一致；4 个流程型 Skill 无脚本，只做结构与引用校验（已列为限制）。</li>
</ul>
</section>

<section>
<h2>2. 调研依据：本轮采用的 9 条最佳实践</h2>
<div class="two">
<div class="box">
<ol style="margin:4px 0 0 18px;padding:0">
<li><b>description 是唯一常驻广告位</b>：用祈使句写用户意图，宁可稍“pushy”（模型倾向漏触发）。</li>
<li><b>写清适用 + 不适用</b>：负面边界是防误触发的关键，点名邻接 Skill。</li>
<li><b>给默认值不给菜单</b>：多工具可选时选一个默认并简述备选。</li>
<li><b>SKILL.md 精简</b>：≤500 行 / ≤5k token，长资料外置 references 且引用一级深。</li>
<li><b>Gotchas 放正文</b>：写反直觉的环境事实（如占位字段、净值 T+1），每次被纠正就追加。</li>
</ol>
</div>
<div class="box">
<ol start="6" style="margin:4px 0 0 18px;padding:0">
<li><b>具体输出模板/自检判据</b>：可检查的完成标准防跳步、防提前收尾。</li>
<li><b>异常路径与显式失败信号</b>：缺料停笔、不猜不填 0，脚本非零退出。</li>
<li><b>确定性逻辑脚本化</b>：同一输入跑两次结果一致，可回归。</li>
<li><b>评测分两层</b>：先测“该不该触发”（约 20 条含 near-miss），再测“触发后是否有效”。</li>
</ol>
</div>
</div>
<p class="small">来源：agentskills.io（Best practices / Optimizing descriptions / Evaluating skills）、Claude 平台《Skill 编写最佳实践》、WorkBuddy 官方 Skills 文档与 Skill 工坊、dev.to《How to write evals for agent skills》、华为云《Agent Skill 工程化指南》等（检索时间 2026-12-16）。</p>
</section>

<section>
<h2>3. 发现的问题、修复与验证</h2>
<table><thead><tr><th style="width:52px">级别</th><th style="width:190px">问题</th><th>现象/原因</th><th>修复</th><th style="width:150px">验证</th></tr></thead>
<tbody>{rows_issues}</tbody></table>
</section>

<section>
<h2>4. 25 个 Skill 逐项优化明细</h2>
<table><thead><tr><th style="width:200px">Skill</th><th style="width:46px">版本</th><th style="width:170px">触发/适用场景</th><th>新增 Gotchas（摘要）</th><th>脚本与测试</th></tr></thead>
<tbody>{rows_skills}</tbody></table>
<p class="small">版本号规则：次版本 +1（1.0.0→1.1.0，2.0.0→2.1.0），代表本轮结构/触发/边界优化，不改变原有回测口径与数据契约。</p>
</section>

<section>
<h2>5. 自测结果</h2>
<h3>5.1 脚本 happy-path 与重复运行一致性（17/17 通过，17/17 一致）</h3>
<table><thead><tr><th>Skill</th><th>脚本</th><th>类型</th><th>退出码</th><th>结果</th><th>重复运行</th></tr></thead>
<tbody>{rows_happy}</tbody></table>
<h3>5.2 边界输入回归（{edge_s['checks_passed']}/{edge_s['checks_total']}）</h3>
<p>每个脚本测 <code>--help</code>、文件不存在、空文件、畸形 CSV（文本类脚本不测畸形 CSV）；判定标准：非零退出且无未捕获 traceback。详见 <code>eval/skill_eval_report.json</code>。</p>
<h3>5.3 触发描述可区分性（静态代理）：正向 {trig_s['pos_hit']}/{trig_s['pos_total']}，负向 {trig_s['neg_ok']}/{trig_s['neg_total']}，邻接命中 {trig_s['neg_hit_neighbor']}</h3>
<p class="small">方法：用 IDF 加权字符 n-gram 重叠，把 51 条口语化正向请求与 49 条 near-miss 请求在 25 个 Skill 的正向描述段上排序。这是静态代理，不等同真实 LLM 触发；剩余 2 条负向误判如下：</p>
<table><thead><tr><th>类型</th><th>目标 Skill</th><th>查询</th><th>代理 Top1</th></tr></thead><tbody>{rows_trig_fail}</tbody></table>
<h3>5.4 其他校验</h3>
<ul>
<li>25/25 通过 <code>package_skill.py</code> 结构校验并重新生成 <code>dist/</code> 下 25 个 zip（无 <code>__pycache__</code>）。</li>
<li>全量脚本 <code>py_compile</code> 通过；SKILL.md 引用 108 处全部可达，0 死链。</li>
<li>用户级目录 <code>C:\\Users\\Administrator\\.workbuddy\\skills\\</code> 25 个 SKILL.md 与包内 MD5 全部一致，<code>_shared/execution-contract.md</code> 已同步。</li>
</ul>
</section>

<section>
<h2>6. 仍需关注的限制</h2>
<ul>{limits}</ul>
</section>

<section>
<h2>7. 产物清单</h2>
<ul>
<li>优化后 Skill 包：<code>skill-package/</code>（25 Skill + <code>_shared/</code> + <code>reports/</code>）；分发包 <code>skill-package/dist/*.zip</code></li>
<li>新增共享契约：<code>skill-package/_shared/execution-contract.md</code></li>
<li>新增内置脚本：<code>skill-package/storage-audit-cleanup/scripts/scan_storage.py</code></li>
<li>测试与优化脚本：<code>eval/run_skill_checks.py</code>、<code>eval/run_happy_tests.py</code>、<code>eval/trigger_proxy_tests.py</code>、<code>eval/apply_skill_optimization.py</code></li>
<li>测试记录：<code>eval/skill_eval_report.json</code>、<code>eval/skill_happy_report.json</code>、<code>eval/trigger_proxy_report.json</code></li>
<li>本报告：<code>Skill包_全网评估与优化报告.html</code>；更新记录：<code>skill-package/README.md</code>、<code>.workbuddy/memory/2026-12-16.md</code></li>
</ul>
</section>

<p class="small">说明：本报告只评估 Skill 工程实现（触发、指令、稳定性、边界、测试），所有示例数字来自脚本实跑；不构成任何投资建议、目标价或仓位意见。</p>
</div></body></html>
"""
    out = ROOT / "Skill包_全网评估与优化报告.html"
    out.write_text(html, encoding="utf-8")
    print("written", out, len(html))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
