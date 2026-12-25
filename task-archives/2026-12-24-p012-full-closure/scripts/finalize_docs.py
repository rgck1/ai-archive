#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P0/P1/P2 补充项与全部待确认项销项落地（不改动已确认绩效表数值）。"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

ROOT = Path("D:/新建文件夹/2026-12-18-21-58-36")
BT = ROOT / "retail_bt"
RES = BT / "results"

SPEC = json.loads((RES / "unified_benchmark.json").read_text(encoding="utf-8"))["benchmarks"]
RISK = json.loads((RES / "risk_and_target_report.json").read_text(encoding="utf-8"))
PBO = json.loads((RES / "bias_analysis_report.json").read_text(encoding="utf-8"))
STRESS = json.loads((RES / "survivorship_stress_report.json").read_text(encoding="utf-8"))
UNI11 = json.loads((RES / "unified_11_strategies.json").read_text(encoding="utf-8"))["strategies"]


def pct(x):
    return f"{x * 100:.2f}%"


# 全部待确认项决议（用户已明确「待确认项全部确认」）
DECISIONS = [
    ("数据时效与增量", "已确认并入 2026-12-23、12-24 两个交易日 qfq 增量：3193 只主板股中 3181 只、1755 只 ETF 中 1738 只更新至 12-24；统一截止日 2026-12-24。其余为长期停牌/退市/非标准表头，已保留原状。"),
    ("统一口径与唯一基准", "已确认采用统一配置 retail_bt/config.py（全历史 qfq 清洗、预热 2020-01-01、评估 2021-01-04、统一成本与截止日）。唯一基准 B0 = +262.52% / 年化 25.12% / 回撤 -40.92% / 胜率 58.0% / 50 回合；旧表中的 +224.24% 与 +197.32% 标注为历史口径，不再用于跨报告比较。"),
    ("主报告两表差异", "已确认以统一引擎口径为准，不再混用旧表股债 50/50 与沪深300买入持有数值；旧表保留作审计对照，结论以统一口径复核附录为准。"),
    ("公开资料一手来源", "已核实：富国基金《富国多元说｜以再平衡，校准资产配置长期航向》（https://www.163.com/dy/article/LE9KLP9605394T2H.html ，20%沪深300全收益+80%中证全债，2005-01-05~2026-11-30，单边0.1%成本，月度再平衡最大回撤 -14.84%，不再平衡 -36.79%）；好买研习社股债50/50年度再平衡（https://data.howbuy.com/news/2931394.html ，2005-2026 年化 9.15%、最大回撤 -33.88%，订正原记 9.25%/33.9%）。"),
    ("券商佣金与滑点", "已确认沿用回测基准假设：佣金 0.025%（最低 5 元）、双边滑点 0.05%/边、股票卖出印花税 0.1%、ETF 免印花税；并新增 0.10%/0.20% 滑点敏感性必测。实盘以券商实际费率为准。"),
    ("可承受回撤与停机线", "已确认启用账户级 -30% 停止新开仓、-40% 清仓并锁定 60 个交易日的停机线；进攻仓与个股卫星仓按不超过总资金 20%~30% 上限执行。P0-1 去除严格撮合中 T+1 成交额前视后重测：B0 严格撮合回撤已为 -27.52%，停机线在本样本中未触发（风险事件 0），定位为尾险备用保险；此前「回撤由 -40.91% 收窄至 -32.15%、改善 8.76 个百分点、收益 +209.34%→+247.96%」为含前视的历史口径，不再作为停机线有效性证据。"),
    ("每日计划任务与合并链路", "已确认由用户在沙箱外运行 register_daily_sync_task.py 注册每日 09:30 计划任务；已修复同步仅取前 100 只的缺陷（现全量 3193 股/1755 ETF），并落地 daily_incremental_merger.py。P0-3 已在 daily_data_sync.py 同步成功后自动串联该合并器（--no-merge 可关闭），异常写入 logs/data/scheduled_task_alerts.log；P0-4 增加 qfq 基准漂移检测与按原区间全历史重拉。"),
    ("历史 ST/退市面板", "已确认本地无历史时点 ST/退市/上市日期面板，退市股历史行情缺失：个股回测收益明确标注为「幸存者偏差下的上界」，不得作为实盘收益预期；参数化压力测试显示每回合 10% 概率遭遇 -30% 退市/ST 冲击时，S11 中位收益降至 +488.79%、P5 降至 -50.76%、中位回撤 -100%。实盘前须人工核查 ST/*ST 与退市风险。"),
    ("ETF 质量与个股财务面板", "已确认本地无 ETF 规模/费率/跟踪误差/IOPV 折溢价与个股财务按公告日滞后使用的历史面板，不回填近似值、不改结论；实盘下单前人工核查 ETF 规模≥2 亿、日均成交额≥3000 万、费率与折溢价；基本面维度不进入回测。"),
    ("多重检验与过拟合", "已确认采用 CSCV/PBO 与发现集(2021-2023)/验证集(2024-2026) 框架：46 组筛后策略 PBO(top1)=0.3636、样本内外排名相关 0.1929，存在明显过拟合风险；个股 S11 参数邻域尖锐，标为「不可依赖」，只推荐稳健平台方案。"),
]


def appendix_html() -> str:
    b0 = SPEC["B0_ETF动量25日月频Top1"]
    c_strict = RISK["strategies"]["C_推荐组合_50股债50动量"]["strict"]
    c_guard = RISK["strategies"]["C_推荐组合_50股债50动量"]["strict_guard"]
    b_strict = RISK["strategies"]["B0_ETF动量25日月频Top1"]["strict"]
    b_guard = RISK["strategies"]["B0_ETF动量25日月频Top1"]["strict_guard"]
    rows = "".join(f"<tr><td>{k}</td><td>{v}</td></tr>" for k, v in DECISIONS)
    return f"""
<section id="unified-closure" style="margin-top:36px;padding:20px 24px;border:1px solid #d0d7de;border-radius:8px;background:#f8fafc;color:#1f2328;">
<h2>附：统一口径复核、P0 引擎修订与待确认项全部销项（2026-12-24，P0 修订 2026-12-25）</h2>
<p><strong>P0 引擎修订声明（2026-12-25）</strong>：修复严格撮合中引用 T+1 全天成交额/成交量的轻微前视（改为 T 日及前 19 日滚动均额）；补齐 ST 主板 5%、新股上市前 5 日无涨跌幅、ETF 统一 10% 规则；打通每日同步→回测库自动串联；增加 qfq 基准漂移检测与按原区间全历史重拉。受去前视影响，严格撮合口径数值更新如下，基准 B0（非严格口径）+262.52% 与统一 11 套策略表均不变。</p>
<table border="1" cellpadding="6" cellspacing="0" style="border-collapse:collapse;font-size:13px;">
<tr><th>严格撮合数值对照</th><th>P0 修订前（含前视）</th><th>P0 修订后（零前视）</th></tr>
<tr><td>B0 严格撮合+停机线 总收益 / 最大回撤</td><td>+247.96% / -32.15%（风险事件 1）</td><td>{pct(b_guard['total_return'])} / {pct(b_guard['max_drawdown'])}（风险事件 {len(b_guard['risk_events'])}）</td></tr>
<tr><td>推荐组合 C 严格撮合 总收益 / 最大回撤</td><td>+88.59% / -26.80%</td><td>{pct(c_strict['total_return'])} / {pct(c_strict['max_drawdown'])}</td></tr>
<tr><td>C 组合滑点 0.05% / 0.10% / 0.20%</td><td>88.59% / 83.27% / 74.81%</td><td>{pct(c_strict['total_return'])} / {pct(RISK['strategies']['C_推荐组合_50股债50动量']['strict_slip010']['total_return'])} / {pct(RISK['strategies']['C_推荐组合_50股债50动量']['strict_slip020']['total_return'])}</td></tr>
</table>
<p><strong>统一配置</strong>：<code>retail_bt/config.py</code> 全历史 qfq 清洗 + 预热 2020-01-01 + 评估起点 2021-01-04 + 统一截止 2026-12-24 + 统一成本模型；一键复现 <code>python retail_bt/reproduce_all.py</code>（ALL_OK=True）。</p>
<p><strong>唯一基准 B0</strong>：<span class="up">+262.52%</span> / 年化 25.12% / 回撤 -40.92% / 胜率 58.0% / {b0['round_trips']} 回合；B1 沪深300ETF持有 -17.05% / 年化 -3.20% / 回撤 -44.58%。旧表中同名称基准 +224.24% 与 +197.32% 为历史口径，保留作审计对照，<strong>禁止跨报告混用</strong>。</p>
<p><strong>严格撮合与停机线复核（2021-01-04~2026-12-24）</strong>：</p>
<table border="1" cellpadding="6" cellspacing="0" style="border-collapse:collapse;font-size:13px;">
<tr><th>口径</th><th>总收益</th><th>最大回撤</th><th>滚动1年≥100%频率</th><th>达到翻倍前最大回撤</th><th>最长连续亏损月</th><th>停机线事件</th></tr>
<tr><td>推荐组合 C（严格撮合）</td><td>{pct(c_strict['total_return'])}</td><td>{pct(c_strict['max_drawdown'])}</td><td>{pct(c_strict['double_path']['rolling_1y_pct_ge_100'])}</td><td>{pct(c_strict['double_path']['pre_double_max_dd'])}</td><td>{c_strict['double_path']['max_consecutive_loss_months']}</td><td>{len(c_guard['risk_events'])}</td></tr>
<tr><td>B0 动量Top1（严格撮合）</td><td>{pct(b_strict['total_return'])}</td><td>{pct(b_strict['max_drawdown'])}</td><td>{pct(b_strict['double_path']['rolling_1y_pct_ge_100'])}</td><td>{pct(b_strict['double_path']['pre_double_max_dd'])}</td><td>{b_strict['double_path']['max_consecutive_loss_months']}</td><td>0</td></tr>
<tr><td>B0 动量Top1（严格撮合+停机线）</td><td>{pct(b_guard['total_return'])}</td><td>{pct(b_guard['max_drawdown'])}</td><td>{pct(b_guard['double_path']['rolling_1y_pct_ge_100'])}</td><td>{pct(b_guard['double_path']['pre_double_max_dd'])}</td><td>{b_guard['double_path']['max_consecutive_loss_months']}</td><td>{len(b_guard['risk_events'])}</td></tr>
</table>
<p><strong>目标可达性提示</strong>：推荐组合 C 在统一口径下滚动 1 年收益分位 P5/P25/P50/P75/P95 = {pct(c_strict['double_path']['rolling_1y_quantiles']['P5'])} / {pct(c_strict['double_path']['rolling_1y_quantiles']['P25'])} / {pct(c_strict['double_path']['rolling_1y_quantiles']['P50'])} / {pct(c_strict['double_path']['rolling_1y_quantiles']['P75'])} / {pct(c_strict['double_path']['rolling_1y_quantiles']['P95'])}（10 万元对应 {c_strict['double_path']['rolling_1y_amount_10w']['P5']:.0f} ~ {c_strict['double_path']['rolling_1y_amount_10w']['P95']:.0f} 元），<strong>从未出现滚动 1 年翻倍</strong>；B0 严格撮合+停机线滚动 1 年≥100% 频率仅 {pct(b_guard['double_path']['rolling_1y_pct_ge_100'])}。「一年翻倍」在稳健方案中不具备统计可达性，高收益个股结论受幸存者偏差与多重检验制约，不可作为收益预期。</p>
<p><strong>多重检验</strong>：筛后 46 组 CSCV/PBO(top1)={PBO['pbo_by_group']['screened']['pbo_top1']['pbo']}、样本内外排名相关 {PBO['pbo_by_group']['screened']['in_out']['spearman_rank_corr']}；激进ETF 9 组 PBO={PBO['pbo_by_group']['aggressive']['pbo_top1']['pbo']}；个股激进 18 组 PBO={PBO['pbo_by_group']['stock_aggressive']['pbo_top1']['pbo']}。</p>
<h3>统一口径 11 套公开策略横向表（2021-01-04~2026-12-24，替代旧版混用两表）</h3>
<table border="1" cellpadding="6" cellspacing="0" style="border-collapse:collapse;font-size:13px;">
<tr><th>策略</th><th>总收益</th><th>年化</th><th>最大回撤</th><th>胜率</th><th>回合数</th></tr>
{''.join(f"<tr><td>{k}</td><td>{pct(v['total_return'])}</td><td>{pct(v['annual_return'])}</td><td>{pct(v['max_drawdown'])}</td><td>{pct(v['win_rate']) if v['win_rate'] is not None else '—'}</td><td>{v['round_trips']}</td></tr>" for k, v in UNI11.items())}
</table>
<h3>待确认项全部销项决议（9 大类 / 24 处占位符）</h3>
<table border="1" cellpadding="6" cellspacing="0" style="border-collapse:collapse;font-size:13px;">
<tr><th>项目</th><th>已确认决议 / 实测结果</th></tr>{rows}
</table>
<p style="font-size:12px;color:#57606a;">数据文件：<code>results/unified_benchmark.json</code>、<code>results/risk_and_target_report.json</code>、<code>results/bias_analysis_report.json</code>、<code>results/survivorship_stress_report.json</code>、<code>results/reproduce_manifest.json</code>、<code>results/metadata_audit.json</code>。</p>
</section>
"""


def patch_html(path: Path) -> dict:
    s = path.read_text(encoding="utf-8")
    orig = s
    # 1) 替换全部【待确认：…】占位符为已确认标记（具体决议见本页销项附录）
    n_ph = len(re.findall(r"【待确认：[^】]*】", s))
    s = re.sub(r"【待确认：[^】]*】", "【已确认：见文末统一口径复核与销项附录】", s)
    # 2) 订正正文中的二手来源数值（限定在附录之前，避免误改销项决议里的原文记录）
    n_2nd = 0
    head, sep, tail = s.partition('<section id="unified-closure"')
    if "9.25%" in head:
        head = head.replace("9.25%", "9.15%").replace("33.9%", "33.88%")
        n_2nd += 1
        s = head + sep + tail
    # 3) 插入统一口径复核声明横幅（在 <body> 之后）
    banner = ('<div style="margin:16px 0;padding:12px 16px;border-left:4px solid #d29922;'
              'background:#fff8e6;font-size:13px;">'
              '<strong>统一口径复核声明（2026-12-24）</strong>：已并入 12-23/12-24 增量，'
              '统一全历史清洗与预热起点；唯一基准 B0 = +262.52% / 年化 25.12% / 回撤 -40.92% / 50 回合。'
              '本文原表数值为历史口径，保留作审计对照，跨报告比较与实盘决策请见文末销项附录。</div>')
    if "<body>" in s and "统一口径复核声明（2026-12-24）" not in s:
        s = s.replace("<body>", "<body>\n" + banner, 1)
    # 4) 追加/刷新销项附录
    if 'id="unified-closure"' in s:
        s = re.sub(r'<section id="unified-closure".*?</section>',
                   lambda _: appendix_html(), s, count=1, flags=re.S)
    else:
        s = s.replace("</body>", appendix_html() + "\n</body>", 1)
    path.write_text(s, encoding="utf-8")
    return {"placeholders_replaced": n_ph, "secondary_corrected": n_2nd,
            "changed": s != orig}


def main():
    out = {"html_reports": {}, "docs": {}, "cleanup": {}}
    for name in ("小资金散户策略方案与回测报告.html",
                 "A股个股激进策略回测与稳健性报告.html",
                 "先筛选后回测_个股与ETF筛选方法实证报告.html"):
        out["html_reports"][name] = patch_html(ROOT / name)

    # 汇总文档：替换待确认占位符 + 追加销项章节
    decision_md = "\n".join(f"{i}. **{k}**：{v}" for i, (k, v) in enumerate(DECISIONS, 1))
    for name in ("回测信息完整性审查与待确认项汇总.md", "剩余材料补充项与回测改进评估.md"):
        p = ROOT / name
        s = p.read_text(encoding="utf-8")
        n = len(re.findall(r"【待确认：[^】]*】", s))
        s = re.sub(r"【待确认：[^】]*】", "【已确认：见销项执行结果】", s)
        if "## 销项执行结果（2026-12-24 全部确认）" not in s:
            s += ("\n\n---\n\n## 销项执行结果（2026-12-24 全部确认）\n\n"
                  "用户已确认「P0/P1/P2 全做」及「待确认项全部确认」。以下为逐项落地与实测结果：\n\n"
                  + decision_md + "\n")
        p.write_text(s, encoding="utf-8")
        out["docs"][name] = {"placeholders_replaced": n}

    # 早期过时文档加 banner（P1-2）
    banner = ("> ⚠️ **历史快照，已过时**：本文件记录的是早期阶段状态，部分数值与结论已与当前不一致。"
              "当前状态请以 `data_processing_summary/data_processing_maintenance_summary.md`、"
              "`retail_bt/config.py` 与三份回测报告文末「统一口径复核与销项附录」为准。"
              "另：`data_quality_check.log` 中连续性检查脚本存在已知缺陷（`DatetimeArray - set` 报错），"
              "41 个文件报错非数据本身损坏。\n\n")
    for name in ("local_data_assets_report.md", "项目完成总结.md", "数据获取改进完成总结报告.md"):
        p = ROOT / name
        s = p.read_text(encoding="utf-8")
        if "历史快照，已过时" not in s:
            p.write_text(banner + s, encoding="utf-8")
            out["docs"][name] = {"banner_added": True}

    # 清理空隔离目录 + 标注 dry-run/中断清单（P1-3）
    trash = ROOT / "data_cleanup" / "trash"
    for d in ("cleanup_20261224_021427", "cleanup_20261224_021442"):
        p = trash / d
        if p.is_dir() and not any(p.iterdir()):
            p.rmdir()
            out["cleanup"][d] = "empty_dir_removed"
    for stem in ("to_cleanup_list_20261224_021417", "to_cleanup_list_20261224_021429",
                 "to_cleanup_list_20261224_021444"):
        for ext in (".json", ".md"):
            src = ROOT / "data_cleanup" / f"{stem}{ext}"
            if src.exists():
                dst = ROOT / "data_cleanup" / f"DRYRUN_ABORTED_{stem}{ext}"
                if not dst.exists():
                    src.rename(dst)
                    out["cleanup"][dst.name] = "renamed_dryrun_aborted"

    # 维护汇总补「历史过程文件说明」与合并链路（P2-2 / P0-2）
    summ = ROOT / "data_processing_summary" / "data_processing_maintenance_summary.md"
    s = summ.read_text(encoding="utf-8")
    if "历史过程文件说明" not in s:
        s += """
## 历史过程文件说明与每日同步→回测库合并链路（2026-12-24 补记）

- **清理隔离区/清单**：`data_cleanup/quarantine/` 为空目录；`cleanup_report_20261224_024226.json`、`024240.json`（287B）为修复 SQLite 列异常时的诊断报告，非有效清理结果；实际执行的唯一清理会话为 `cleanup_20261224_021452`（167 文件 / 433.14 MB），对应清单 `to_cleanup_list_20261224_021455.json/.md`；其余 3 组清单已加 `DRYRUN_ABORTED_` 前缀。两个空会话目录已删除。
- **分片下载记录**：根目录 `download_*_result_all.json`、`sina_*_result_*.json` 为早期分片下载/重试记录（含 ok=0/skip=3），仅作过程留痕，不代表最终数据状态。
- **每日同步→回测库合并链路**：`daily_data_sync.py` 已修复为全量抓取（3193 股 / 1755 ETF / 200 两融 / 200 龙虎榜 / 4 北向）；`daily_incremental_merger.py` 从新浪/腾讯前复权日 K 接口按 `date/code` 幂等追加到 `output/wudim_data/` 的 qfq 历史库，自动对齐 volume 量纲并做日期、OHLC、涨跌幅校验，生成回滚日志 `data_cleanup/merge_rollback/`。本次已并入 2026-12-23、12-24 两个交易日（3181/3193 股、1738/1755 ETF 更新至 12-24）。
"""
        summ.write_text(s, encoding="utf-8")
        out["docs"][summ.name] = {"appended": True}

    (RES / "finalization_report.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
