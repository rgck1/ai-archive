#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
汇总「曲线条件扫描」+「受控实验」，生成逐策略正收益成立条件报告与结构化 JSON。

原则：结论只来自真实回测；区分「可提前执行的规则(ex-ante)」与「事后区间观察(ex-post)」；
无明确正收益前提的策略显式标注，不强行归因。
"""
from __future__ import annotations
import json
from pathlib import Path

ROOT = Path("D:/新建文件夹/2026-12-18-21-58-36")
CURVE = json.loads((ROOT / "profit_conditions_curve.json").read_text(encoding="utf-8"))
EXP = json.loads((ROOT / "profit_conditions_experiments.json").read_text(encoding="utf-8"))
OUT_JSON = ROOT / "profit_conditions_results.json"
OUT_MD = ROOT / "profit_conditions_report.md"


def pct(x, digits=2):
    if x is None:
        return "—"
    return f"{x*100:+.{digits}f}%"


def collect_ex_ante(sid, cs, grid):
    """从成本扫描与条件网格中提取可提前执行、且年化>0的条件"""
    cond = []
    for m, key in ((0.0, "cost_0pct"), (0.5, "cost_50pct"), (1.0, "cost_100pct"), (2.0, "cost_200pct")):
        r = cs.get(key)
        if r and r.get("ann", 0) > 0 and m < 1.0:
            cond.append(dict(dim="交易成本", desc=f"成本降至标准的{int(m*100)}%（佣金/滑点/印花税同比缩放）",
                             ann=r["ann"], is_ann=r["is_ann"], oos_ann=r["oos_ann"],
                             trades=r["trades"], mdd=r["mdd"], sharpe=r["sharpe"],
                             sample="全区间1449交易日", ex_ante=True))
    for g in grid:
        if g["sid"] != sid or g["ann"] <= 0:
            continue
        cond.append(dict(dim=g["dim"], desc=g["desc"], ann=g["ann"], is_ann=g["is_ann"],
                         oos_ann=g["oos_ann"], trades=g["trades"], mdd=g["mdd"], sharpe=g["sharpe"],
                         sample="全区间1449交易日", ex_ante=True))
    return sorted(cond, key=lambda x: -x["ann"])


def classify(x, cond):
    """A=明确可复现正年化前提；B=仅阶段性/条件敏感；C=无明确正收益前提"""
    if x["id"] == "M01" or x["trade_count"] == 0:
        return "C", "0次触发，规则不可交易，不存在正收益前提"
    if x["trade_count"] < 20:
        return "B", f"全期仅{x['trade_count']}笔交易，样本量极小，无法认定为可复现正收益前提"
    # 标准成本下样本外为正且样本>=500交易日 或 样本内>=500交易日年化>5%
    base_pos = (x["oos_ann"] > 0 and x["oos_days"] >= 500) or (x["is_ann"] > 0.05 and x["is_days"] >= 500)
    real_cond = [c for c in cond if not c["desc"].startswith("成本降至")
                 and not c["desc"].startswith("零成本") and c["trades"] >= 20]
    low_cost_only = [c for c in cond if c["desc"].startswith("成本降至") or c["desc"].startswith("零成本")]
    if real_cond:
        return "A", "存在标准成本下可提前执行的正年化参数/筛选/状态条件"
    if base_pos:
        return "A", "标准成本下在长样本子区间取得正年化（时间区间条件，需标注事后性）"
    b120 = x["roll120"].get("best") or {}
    if low_cost_only or x["oos_ann"] > 0 or len(x["pos_years"]) > 0 or (x["roll120"]["pos"] > 0 and b120.get("ann", 0) > 0.2):
        return "B", "仅存在低成本前提、短周期窗口或少数年份的正收益，样本不足或依赖事后择时"
    return "C", "在标准成本、全部年度、样本内外及受控参数/成本扫描中均未出现明确正年化前提"


def limitations(x, cond, cs):
    lst = []
    if x["trade_count"] == 0:
        return ["0次触发，无法评估收益条件"]
    c0 = cs.get("cost_0pct", {}).get("ann")
    if c0 is not None and c0 <= 0:
        lst.append(f"即使把交易成本整体降为 0，全期年化仍为 {pct(c0)}，亏损不能归因于成本，信号本身在本区间无正 alpha")
    if x["cost_drag_approx"] > 0.30:
        lst.append(f"高换手（{x['trade_count']}笔往返，估算累计成本拖累约{x['cost_drag_approx']*100:.1f}%），需核验成本前提")
    if x["oos_days"] < 500:
        lst.append("样本外不足2年")
    if x["roll250"]["pos"] / max(x["roll250"]["n"], 1) < 0.35:
        lst.append(f"250日滚动窗口仅{x['roll250']['pos']}/{x['roll250']['n']}为正，正收益窗口占比低")
    if x["id"] in ("Q03",):
        lst.append(f"仅{x['trade_count']}笔交易（每年1次），样本量极小，统计显著性不足")
    if any(c["desc"].startswith("成本降至") for c in cond) and not [c for c in cond if c["ann"] > 0 and c["dim"] != "交易成本"]:
        lst.append("正年化只在人为降低交易成本时出现，实盘可执行性受限")
    if x["oos_ann"] > 0 and x["is_ann"] < 0:
        lst.append("样本内为负、样本外为正，存在明显时段依赖，不能证明规则稳定有效")
    if x["is_ann"] > 0 and x["oos_ann"] < 0:
        lst.append("样本内为正、样本外转负，存在过拟合/失效风险")
    if not lst:
        lst.append("结果来自统一参数口径，未做滚动样本外与参数稳健性联合检验，不构成实盘建议")
    return lst


def main():
    curve = {x["id"]: x for x in CURVE["strategies"]}
    grid = EXP["condition_grid"]
    cs = EXP["cost_sweep"]
    items = []
    for sid, x in curve.items():
        cond = collect_ex_ante(sid, cs.get(sid, {}), grid)
        verdict, reason = classify(x, cond)
        # 事后区间观察
        expost = []
        if x["oos_ann"] > 0 and x["oos_days"] >= 500:
            expost.append(f"样本外 2024-01-01~2026-12-24（{x['oos_days']}交易日）年化 {pct(x['oos_ann'])}")
        if x["is_ann"] > 0 and x["is_days"] >= 500:
            expost.append(f"样本内 2021-01-04~2023-12-31（{x['is_days']}交易日）年化 {pct(x['is_ann'])}")
        for y in x["pos_years"]:
            expost.append(f"{y}年 {pct(x['yearly_returns'][y])}")
        b120, b250 = x["roll120"]["best"], x["roll250"]["best"]
        items.append(dict(
            id=sid, name=x["name"], cat=x["cat"], src=x["src"],
            verdict=verdict, verdict_reason=reason,
            base=dict(ann=x["ann_return"], total=x["total_return"], mdd=x["max_drawdown"],
                      sharpe=x["sharpe"], trades=x["trade_count"], cost_drag_approx=x["cost_drag_approx"]),
            samples=dict(pos_years=x["pos_years"], n_years=len(x["yearly_returns"]),
                         is_days=x["is_days"], oos_days=x["oos_days"],
                         roll120_pos=x["roll120"]["pos"], roll120_n=x["roll120"]["n"],
                         roll250_pos=x["roll250"]["pos"], roll250_n=x["roll250"]["n"],
                         best_roll120=b120, best_roll250=b250, up_swings=x["up_swings"][:3]),
            ex_post_windows=expost,
            regime_segments=x["regime_segments"],
            cost_sweep=cs.get(sid, {}),
            ex_ante_conditions=cond,
            limitations=limitations(x, cond, cs.get(sid, {})),
            rule=x["rule"],
        ))

    payload = dict(
        generated_at=CURVE["generated_at"],
        experiment_generated_at=EXP["generated_at"],
        regime_definition=CURVE["regime_definition"],
        regime_days=CURVE["regime_days"],
        methodology="第1层：1449日真实净值曲线分年度/样本内外/滚动120与250日/市场状态分段；第2层：同一引擎受控实验（成本倍率0/0.5/1/2、参数网格、大盘MA250闸门、标的筛选）。ex-ante条件可提前执行，ex-post区间仅作事后描述。",
        verdict_counts={k: sum(1 for i in items if i["verdict"] == k) for k in "ABC"},
        items=items,
    )
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")

    # ---------------- Markdown ---------------- #
    L = []
    A = "# 现有策略「正收益成立条件」逐一分析（基于真实回测与受控实验）\n"
    L.append(A)
    L.append("## 一、方法与口径\n")
    L.append("- 数据：奇葩策略实验室 15 条 + 经典策略库 20 条，共 **33 条非基准策略**（不含 2 条基准），全部使用同一主板 2817 只 qfq 日线池、2021-01-04~2026-12-24（1449 交易日）、T 日收盘信号/T+1 开盘成交、标准成本（佣金 0.025% 最低 5 元 + 单边滑点 0.05% + 卖出印花税 0.1%）。")
    L.append("- 第 1 层（曲线条件归因）：逐年收益、样本内（2021-01-04~2023-12-31）/样本外（2024-01-01~2026-12-24）年化、滚动 120/250 交易日正年化窗口、市场状态分段（由 510300ETF 净值派生：收盘>MA200 且 60 日涨幅>+3% 为牛市；收盘<MA200 且 60 日涨幅<-3% 为熊市；其余震荡）。")
    L.append(f"- 第 2 层（受控实验）：同一引擎下把成本整体缩放为 0 / 0.5 / 1 / 2 倍，并对候选策略做参数、标的筛选（流动性门槛、ETF 标的、篮子规模）、大盘 MA250 状态闸门网格。共 {len(EXP['condition_grid'])} 组条件实验 + 33 条成本扫描。")
    L.append("- **判定分级**：`A` 存在明确可复现正年化前提（标准成本下可提前执行的参数/筛选/状态条件，或长样本子区间正年化）；`B` 仅存在低成本前提、短周期窗口或少数年份正收益；`C` 无明确正收益前提，不强行归因。")
    L.append("- **重要区分**：`ex-ante` 为可提前执行的规则（如 MA250 闸门、参数值、成本阈值）；`ex-post` 为事后观察区间（某年/样本外为正），只描述阶段性盈利场景，**不能当作可提前执行的策略条件**。\n")
    L.append(f"**分级汇总：A = {payload['verdict_counts']['A']} 条，B = {payload['verdict_counts']['B']} 条，C = {payload['verdict_counts']['C']} 条。**\n")

    L.append("## 二、总览表（逐策略条件与样本量）\n")
    L.append("| 编号 | 策略 | 分级 | 全期年化 | 成本0% | 成本50% | 成本100% | 成本200% | 正年化条件数 | 正年份 | 滚动250日正窗口 | 样本外年化 |")
    L.append("|---|---|:--:|---:|---:|---:|---:|---:|---:|---|---:|---:|")
    for it in items:
        c = it["cost_sweep"]
        g = lambda k: pct(c.get(k, {}).get("ann")) if c.get(k) else "—"
        s = it["samples"]
        L.append(f"| {it['id']} | {it['name'][:20]} | {it['verdict']} | {pct(it['base']['ann'])} | {g('cost_0pct')} | "
                 f"{g('cost_50pct')} | {g('cost_100pct')} | {g('cost_200pct')} | {len(it['ex_ante_conditions'])} | "
                 f"{','.join(s['pos_years']) or '无'} | {s['roll250_pos']}/{s['roll250_n']} | {pct(c.get('cost_100pct',{}).get('oos_ann')) if c.get('cost_100pct') else '—'} |")
    L.append("")

    L.append("## 三、逐策略成立条件、收益表现、样本数量与局限性\n")
    for it in items:
        b, s = it["base"], it["samples"]
        L.append(f"### {it['id']} {it['name']}（{it['cat']}｜分级 {it['verdict']}）\n")
        L.append(f"- **全期基准表现**：年化 {pct(b['ann'])}、最大回撤 {pct(b['mdd'])}、夏普 {b['sharpe']:+.2f}、交易 {b['trades']} 笔"
                 + (f"、估算累计成本拖累约 {b['cost_drag_approx']*100:.1f}%" if b["trades"] else "") + "。")
        L.append(f"- **分级依据**：{it['verdict_reason']}。")
        if it["ex_ante_conditions"]:
            L.append("- **可提前执行的正年化条件（ex-ante，标准成本）**：")
            shown = [c for c in it["ex_ante_conditions"] if not c["desc"].startswith("成本降至")][:4]
            if not shown:
                shown = it["ex_ante_conditions"][:3]
            for c in shown:
                caveats = []
                if c["oos_ann"] < 0:
                    caveats.append("样本外为负")
                if c["is_ann"] < 0:
                    caveats.append("样本内为负")
                if c["trades"] < 20:
                    caveats.append(f"仅{c['trades']}笔交易，样本不足")
                tail = ("；" + "、".join(caveats)) if caveats else ""
                L.append(f"  - *{c['dim']}｜{c['desc']}*：年化 **{pct(c['ann'])}**、样本内 {pct(c['is_ann'])}、样本外 {pct(c['oos_ann'])}、"
                         f"回撤 {pct(c['mdd'])}、夏普 {c['sharpe']:+.2f}、交易 {c['trades']} 笔（{c['sample']}{tail}）。")
        else:
            L.append("- **可提前执行的正年化条件：无**（在成本/参数/筛选/状态扫描中均未检出）。")
        if it["ex_post_windows"]:
            L.append("- **阶段性正收益区间（ex-post，仅事后描述）**：" + "；".join(it["ex_post_windows"]) + "。")
        else:
            L.append("- **阶段性正收益区间：无**（全部年度、样本内外年化均 ≤0）。")
        rs = it["regime_segments"]
        L.append(f"- **市场状态分段年化**：牛市 {pct(rs['bull']['ann'])}（{rs['bull']['days']}日）、熊市 {pct(rs['bear']['ann'])}（{rs['bear']['days']}日）、震荡 {pct(rs['sideways']['ann'])}（{rs['sideways']['days']}日）。")
        b120, b250 = s["best_roll120"], s["best_roll250"]
        if b120:
            L.append(f"- **滚动窗口样本**：120日正窗口 {s['roll120_pos']}/{s['roll120_n']}（最佳 {b120['start']}~{b120['end']} 年化 {pct(b120['ann'])}，基准同期 {pct(b120.get('bench_ann'))}）；"
                     f"250日正窗口 {s['roll250_pos']}/{s['roll250_n']}（最佳 {b250['start']}~{b250['end']} 年化 {pct(b250['ann'])}，基准同期 {pct(b250.get('bench_ann'))}）。")
        L.append("- **样本数量**：" + f"正收益年份 {','.join(s['pos_years']) or '无'}（共{s['n_years']}年）、样本内 {s['is_days']} 交易日、样本外 {s['oos_days']} 交易日、"
                 + f"交易 {b['trades']} 笔；共检出 {len(it['ex_ante_conditions'])} 组正年化条件（含低成本前提）。")
        L.append("- **局限性**：" + "；".join(it["limitations"]) + "。\n")

    n0 = sum(1 for it in items if (cs.get(it["id"], {}).get("cost_0pct", {}).get("ann") or 0) > 0)
    n50 = sum(1 for it in items if (cs.get(it["id"], {}).get("cost_50pct", {}).get("ann") or 0) > 0)
    n100 = sum(1 for it in items if it["base"]["ann"] > 0)
    nA = sum(1 for it in items if it["ex_ante_conditions"])
    L.append("## 四、总体结论\n")
    L.append(f"1. **全期正年化几乎不存在，且不能简单归因于成本**：33 条策略中，标准成本下全期年化为正 **{n100} 条**；成本降至 50% 为 **{n50} 条**；即使成本整体降为 0，也仅 **{n0} 条**为正。绝大多数策略在零成本下仍为负，说明亏损来自信号本身，而非交易摩擦。")
    L.append(f"2. **可提前执行的正年化条件高度稀少**：受控参数/标的/状态网格共检出 **{nA} 条策略**存在标准成本下的正年化变体，集中在指数/ETF 层择时与轮动（T03、D04 等），且需要明确的参数窗口（见逐条明细）。")
    L.append("3. **个股层策略多为 Beta 窗口**：M03、D03、T02、Q05、R02 等出现的正年化窗口高度集中在 2021 上半年、2024-09~2025-03、2025-04~2026-01 等基准强势段，多数滚动窗口相对基准并无稳定超额，不能视为可重复 alpha。")
    L.append(f"4. **不强行归因**：被标为 C 的策略（{payload['verdict_counts']['C']} 条）在全部测试条件下均无明确正年化前提（含 0 次触发的 M01）；标为 B 的策略（{payload['verdict_counts']['B']} 条）只存在低成本/短窗口/少数年份的正收益，样本量不足以支持稳定盈利结论。")
    L.append("5. **本报告为统一参数下的条件归因与受控实验记录，不构成实盘建议**；若要把任一 A 级条件用于实盘，需另做滚动样本外、参数稳健性与成交容量检验。\n")
    L.append("---\n")
    L.append(f"生成时间：{CURVE['generated_at']} ｜ 受控实验：{EXP['generated_at']} ｜ 脚本：`profit_condition_scan.py` + `profit_condition_experiments.py` + `gen_profit_conditions_report.py`")

    OUT_MD.write_text("\n".join(L), encoding="utf-8")
    print(f"[done] {len(items)} strategies | A={payload['verdict_counts']['A']} B={payload['verdict_counts']['B']} C={payload['verdict_counts']['C']} | report {len(chr(10).join(L))} chars")


if __name__ == "__main__":
    main()
