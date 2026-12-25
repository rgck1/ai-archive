#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把新 P1/P2 改进结果与 PIT 评估同步到三份 HTML 与总验收报告（幂等）。"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path("D:/新建文件夹/2026-12-18-21-58-36")
RES = ROOT / "retail_bt" / "results"
HTMLS = ["小资金散户策略方案与回测报告.html", "A股个股激进策略回测与稳健性报告.html",
         "先筛选后回测_个股与ETF筛选方法实证报告.html"]


def pct(x):
    return f"{x * 100:.2f}%" if isinstance(x, (int, float)) else "—"


def build_section() -> str:
    wf = json.loads((RES / "walk_forward_bootstrap_report.json").read_text(encoding="utf-8"))
    vt = json.loads((RES / "vol_target_report.json").read_text(encoding="utf-8"))
    pw = json.loads((RES / "portfolio_weighting_report.json").read_text(encoding="utf-8"))
    ex = json.loads((RES / "execution_sensitivity_report.json").read_text(encoding="utf-8"))
    ladder = json.loads((RES / "target_ladder.json").read_text(encoding="utf-8"))
    w = wf["walk_forward"]["sharpe"]
    bench = wf["benchmarks_same_period"]
    cb = wf["block_bootstrap"]["C_推荐组合_strict"]["block20_1y"]
    bb = wf["block_bootstrap"]["B0_动量Top1_strict"]["block20_1y"]
    c15 = vt["strategies"]["C_推荐组合"]["vol15_ddbudget"]
    b20 = vt["strategies"]["B0_动量Top1"]["vol20_ddbudget"]

    rows_ladder = "".join(
        f"<tr><td>{r['level']}</td><td>{r['name']}</td><td>{r['threshold']}</td>"
        f"<td>{r['status']}</td></tr>" for r in ladder["ladder"])
    return f"""
<section id="p1p2-extension" style="margin:28px 0;padding:18px 22px;border:1px solid #d0d7de;border-radius:8px;background:#fafbfc;color:#24292f">
<h2>附：新 P1/P2 改进与 PIT 评估（2026-12-25）</h2>
<p>本附录为 P0 四项修订之后的新增评估，全部沿用 <code>retail_bt/config.py</code> 统一口径与严格撮合（零前视）。</p>

<h3>1. Walk-forward 滚动前进验证 + 区块自助法</h3>
<p>2 年训练 / 1 年测试，从 12 套候选中每年初仅用历史已实现夏普或 Calmar 选策略，覆盖 2023-01-03 ~ 2026-12-24。两准则选择结果一致，样本外 <b>{pct(w['metrics']['total_return'])} / 回撤 {pct(w['metrics']['max_drawdown'])}</b>；同期固定 B0 动量 <b>{pct(bench['固定B0动量Top1']['total_return'])} / {pct(bench['固定B0动量Top1']['max_drawdown'])}</b>、固定 C 组合 {pct(bench['固定C推荐组合']['total_return'])} / {pct(bench['固定C推荐组合']['max_drawdown'])}、等权集成 {pct(bench['等权集成12套']['total_return'])}。结论：滚动选策略未跑赢后期最强单一策略，仅避免了等权集成式稀释，不能当作收益增强器。</p>
<p>区块自助法（block=20 交易日、2000 次重采样）回答「10 万元 1 年后的财富分布」：C 组合 P5/P50/P95 = {cb['wealth_multiplier_quantiles']['P5']:.3f}/{cb['wealth_multiplier_quantiles']['P50']:.3f}/{cb['wealth_multiplier_quantiles']['P95']:.3f}（约 {cb['amount_10w_quantiles']['P5']:.0f} / {cb['amount_10w_quantiles']['P50']:.0f} / {cb['amount_10w_quantiles']['P95']:.0f} 元），1 年翻倍概率 <b>{pct(cb['p_double_1y'])}</b>；B0 动量 P5/P50/P95 = {bb['wealth_multiplier_quantiles']['P5']:.3f}/{bb['wealth_multiplier_quantiles']['P50']:.3f}/{bb['wealth_multiplier_quantiles']['P95']:.3f}，1 年翻倍概率 <b>{pct(bb['p_double_1y'])}</b>。</p>

<h3>2. 波动率目标 / 动态仓位（不加杠杆）</h3>
<p>用 T 日及前 59 日已实现波动率将仓位缩放到年化 15%/20% 目标，并叠加「回撤≤-15% 减半、≤-25% 清仓」预算：C 组合 base {pct(vt['strategies']['C_推荐组合']['base']['total_return'])} / {pct(vt['strategies']['C_推荐组合']['base']['max_drawdown'])} → <b>vol15+回撤预算 {pct(c15['total_return'])} / {pct(c15['max_drawdown'])}</b>（Calmar {c15['calmar']:.2f}，平均仓位 {c15['avg_exposure']:.3f}）；B0 base {pct(vt['strategies']['B0_动量Top1']['base']['total_return'])} / {pct(vt['strategies']['B0_动量Top1']['base']['max_drawdown'])} → <b>vol20+回撤预算 {pct(b20['total_return'])} / {pct(b20['max_drawdown'])}</b>。主要作用是压回撤，而非提高收益上限。</p>

<h3>3. 组合层稳健加权（6 套子策略，季度调仓）</h3>
<p>固定 50/50 <b>{pct(pw['methods']['fixed_5050']['total_return'])} / {pct(pw['methods']['fixed_5050']['max_drawdown'])}</b>；等权 {pct(pw['methods']['equal']['total_return'])} / {pct(pw['methods']['equal']['max_drawdown'])}；风险平价 {pct(pw['methods']['risk_parity']['total_return'])} / {pct(pw['methods']['risk_parity']['max_drawdown'])}；CSCV 稳定性加权 {pct(pw['methods']['cscv_stability']['total_return'])} / {pct(pw['methods']['cscv_stability']['max_drawdown'])}。候选池中有 4 套子策略本身亏损或微利，动态加权把资金分给弱策略，反而稀释 alpha。</p>

<h3>4. 执行细则敏感性与目标阶梯化</h3>
<p>参与率上限 1% → 0.3% → 0.1%：C 组合 {pct(ex['strategies']['C_推荐组合']['baseline']['total_return'])} → {pct(ex['strategies']['C_推荐组合']['liq_0p3pct']['total_return'])} → {pct(ex['strategies']['C_推荐组合']['liq_0p1pct']['total_return'])}；信号滞后 1 日 C 降至 {pct(ex['strategies']['C_推荐组合']['signal_lag1d']['total_return'])}、B0 由 {pct(ex['strategies']['B0_动量Top1']['baseline']['total_return'])} 降至 {pct(ex['strategies']['B0_动量Top1']['signal_lag1d']['total_return'])}，执行时效比参与率更敏感。OHLC4 均价成交仅作乐观上界，非可执行口径。</p>
<table style="border-collapse:collapse;width:100%;font-size:13px"><thead><tr><th style="border:1px solid #d0d7de;padding:6px">级别</th><th style="border:1px solid #d0d7de;padding:6px">门槛</th><th style="border:1px solid #d0d7de;padding:6px">可检验标准</th><th style="border:1px solid #d0d7de;padding:6px">当前判定</th></tr></thead><tbody>{rows_ladder}</tbody></table>

<h3>5. PIT 历史股票池单独评估（未接入）</h3>
<p>Baostock 本地实测可拿到沪深逐日 <code>isST</code>、<code>tradestatus</code>、<code>ipoDate</code>、<code>outDate</code> 与退市股历史日线；2021 年以来退市 217 只（其中主板 177 只）与本地 3193 只主板股池重叠 <b>0 只</b>，证实个股池存在完整幸存者偏差。零预算路线可行但需独立工程（回拉退市股历史 qfq + 逐日状态面板 + 固定 ST 实施日/摘牌日口径），本轮未接入；ETF 策略不受影响。详见 <code>PIT历史股票池可行性评估.md</code>。</p>
</section>
"""


def main():
    sec = build_section()
    for name in HTMLS:
        p = ROOT / name
        s = p.read_text(encoding="utf-8")
        if 'id="p1p2-extension"' in s:
            s = s[:s.index('<section id="p1p2-extension"')] + s[s.index('</section>', s.index('<section id="p1p2-extension"')) + len('</section>'):]
        if "<body>" in s:
            s = s.replace("</body>", sec + "\n</body>", 1)
        else:
            s += sec
        p.write_text(s, encoding="utf-8")
        print("updated", name)

    # 总验收报告追加第八节
    rep = ROOT / "P0_P1_P2_全量销项验收报告.md"
    s = rep.read_text(encoding="utf-8")
    marker = "## 八、新 P1/P2 改进与 PIT 评估（2026-12-25）"
    if marker in s:
        s = s[:s.index(marker)].rstrip() + "\n"
    s += f"""
{marker}

用户指令「可以，先做那四项，PIT 历史股票池单独评估下」。以下为 2026-12-25 新增执行结果，全部沿用统一口径与零前视严格撮合。

| 项 | 落地脚本 / 文档 | 关键实测 |
|---|---|---|
| 新 P1-1 Walk-forward + 区块自助法 | `retail_bt/walk_forward_bootstrap.py` | 2年训练/1年测试、12候选，覆盖 2023~2026：WF +110.78% / 回撤 -40.91%，低于同期固定B0 +145.17%，高于固定C +68.73% 与等权 +4.77%；block20 自助法 C 1年 P5/P50/P95 = 0.870/1.114/1.469（翻倍率 0.10%），B0 1年翻倍率 3.30% |
| 新 P1-2 波动率目标 / 动态仓位 | `retail_bt/vol_target.py` | 60日已实现波动率缩放至15%/20%目标+回撤预算，不加杠杆；C+vol15+预算 +99.88% / -16.59%（Calmar 0.77），B0+vol20+预算 +215.48% / -24.85%（Calmar 0.89） |
| 新 P2-1 组合层稳健加权 | `retail_bt/portfolio_weighting.py` | 季度调仓：固定50/50 +82.64% / -26.86%，等权 +9.61%，风险平价 +0.28%，CSCV稳定性 +21.80%；候选池质量参差时动态加权稀释 alpha |
| 新 P2-2 执行细则敏感性 + 目标阶梯化 | `retail_bt/execution_sensitivity.py`、`results/target_ladder.json` | 参与率1%→0.3%→0.1% 对 C 影响轻微（82.64%→80.26%→79.84%），信号滞后1日 B0 由 261.35% 降至 168.65%；L0合规/L2收益稳健/L3超额达标，L1需叠加动态仓位，L4待实盘验证，L5「一年翻倍」未达标且不建议作为计划目标 |
| PIT 历史股票池单独评估 | `PIT历史股票池可行性评估.md` | Baostock 本机实测可用（沪深逐日 isST/tradestatus/上市退市日/退市股历史日线）；2021以来退市217只（主板177只）与本地池重叠0只；零预算可行但属独立工程，本轮不接入，ETF策略不受影响 |

**结论不变与新增**：四项改进均未改变「一年翻倍在稳健方案中不具备统计可达性」；新增证据表明执行时效比参与率更敏感、动态仓位比动态加权更有效、滚动选策略不能替代风险控制。
"""
    rep.write_text(s, encoding="utf-8")
    print("updated", rep.name)


if __name__ == "__main__":
    main()
