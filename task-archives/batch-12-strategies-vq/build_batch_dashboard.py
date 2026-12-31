# -*- coding: utf-8 -*-
"""12 策略批次 · 记录还原与 VQ 口径对账看板"""
import json
from pathlib import Path
import pandas as pd

ROOT = Path(".")
tot = pd.read_csv("十二策略_对账总表.csv")
nav = pd.read_csv("十二策略_重放净值.csv", parse_dates=["date"])
rip = pd.read_csv("_oil2/records_assembled.csv", parse_dates=["date"], dtype={"code": str})
det = json.load(open("_oil2/replay_detail.json", encoding="utf-8"))
PLAT = {r.sid: r for r in tot.itertuples()}

# --- 净值抽样（每策略每模式最多 320 点）---
navs = {}
for sid, g in nav.groupby("sid"):
    for mode, gg in g.groupby("mode"):
        gg = gg.sort_values("date")
        step = max(1, len(gg) // 320)
        sub = gg.iloc[::step]
        if sub.index[-1] != gg.index[-1]:
            sub = pd.concat([sub, gg.iloc[-1:]])
        navs.setdefault(sid, {})[mode] = dict(
            d=[x.strftime("%Y-%m-%d") for x in sub.date], v=[round(float(x), 4) for x in sub.nav])

rows = []
for r in tot.itertuples():
    rows.append(dict(sid=r.sid, name=r.策略, author=r.作者, model=r.模型, pub=r.发布日,
                     plat=r.平台年化, plat_mdd=r.平台回撤, plat_sh=r.平台夏普, bench=r.基准年化,
                     vq=None if pd.isna(r.VQ年化) else r.VQ年化, ideal=None if pd.isna(r.理想年化) else r.理想年化,
                     vq_mdd=None if pd.isna(r.VQ回撤) else r.VQ回撤, vq_sh=None if pd.isna(r.VQ夏普) else r.VQ夏普,
                     id_mdd=None if pd.isna(r.理想回撤) else r.理想回撤, loss=None if pd.isna(r.损耗pp) else r.损耗pp,
                     p0=r.平台区间.split("~")[0], p1=r.平台区间.split("~")[1],
                     r0=None if pd.isna(r.记录起点) else r.记录起点, r1=None if pd.isna(r.记录终点) else r.记录终点,
                     reb=None if pd.isna(r.调仓日数) else int(r.调仓日数), legs=None if pd.isna(r.腿数) else int(r.腿数),
                     ncode=None if pd.isna(r.标的数) else int(r.标的数),
                     trades=None if pd.isna(r.成交) else int(r.成交), unf=None if pd.isna(r.未成交) else int(r.未成交),
                     freq=r.调仓频率, nprod=r.产品数, cap=r.资金容量, turn=None if pd.isna(r.换手) else r.换手,
                     pos=r.平台位置 if not pd.isna(r.平台位置) else "无记录"))
# 未成交原因
REASON = {"etf_open_low": "9.5% 开盘带", "etf_open_high": "9.5% 开盘带", "etf_limit_up": "涨停/跌停", "etf_limit_down": "涨停/跌停",
          "volume_limit": "量限不足", "missing_bar": "缺行情", "insufficient_cash": "现金不足",
          "lot_step": "整手不足", "no_price": "无价格"}
reasons = {}
for sid, d in det.items():
    for u in d["unfilled"]:
        k = REASON.get(u["reason"], u["reason"])
        reasons.setdefault(sid, {}).setdefault(k, 0)
        reasons[sid][k] += 1
dec = json.load(open("_oil2/decomp.json", encoding="utf-8"))
lossmap = {r.sid: (None if pd.isna(r.损耗pp) else float(r.损耗pp)) for r in tot.itertuples()}
decomp = {}
for sid, d in dec.items():
    b = d["base"]["annual"]
    cost = round(d["no_cost"]["annual"] - b, 2); band = round(d["no_band"]["annual"] - b, 2)
    vol = round(d["no_vol"]["annual"] - b, 2); lot = round(d["lot1"]["annual"] - b, 2)
    tot = round(d["ideal"]["annual"] - b, 2)
    if lossmap.get(sid) is not None:
        tot = float(lossmap[sid])
    parts = {}
    neg = 0.0
    for k, v in (("cost", cost), ("band", band), ("vol", vol), ("lot", lot)):
        if v < 0:
            neg += v; v = 0.0
        parts[k] = v
    parts["other"] = round(tot - sum(parts.values()) + neg, 2)
    parts["total"] = tot
    decomp[sid] = parts
_o, _eq = {}, 0
for x in rip.itertuples():
    om = _o.get(x.code)
    if om is None:
        d = pd.read_csv(ROOT / "vq_data" / f"{x.code}.csv", parse_dates=["date"])
        om = d.set_index("date")["open"].to_dict(); _o[x.code] = om
    idx = [d for d in om if d >= x.date][:1]
    if idx and abs(x.price - om[idx[0]]) <= 0.0006 * max(1, om[idx[0]] / 100):
        _eq += 1
payload = dict(rows=rows, navs=navs, reasons=reasons, decomp=decomp,
               hist_ok=round(_eq / len(rip) * 100, 1), legs=len(rip), dates=int(rip.groupby(["sid", "date"]).ngroups))
json.dump(payload, open("_oil2/batch_payload.json", "w", encoding="utf-8"), ensure_ascii=False)
print("rows", len(rows), "navs", len(navs), "hist_ok", payload["hist_ok"])

tpl = r"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>十五只策略批次 · 调仓记录还原与 VQ 口径对账</title>
<style>
 :root{--bg:#f6f7f9;--card:#fff;--ink:#1f2937;--muted:#8a94a6;--line:#eef0f4;--brand:#e8622d;--blue:#4b7bec;--ideal:#9dc0f7;}
 *{box-sizing:border-box}
 body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",Segoe UI,sans-serif}
 .wrap{max-width:1280px;margin:0 auto;padding:26px 22px 46px}
 h1{font-size:23px;margin:0 0 6px}
 .sub{color:var(--muted);font-size:13px;line-height:1.7}
 .tag{display:inline-block;background:#fff1ea;color:var(--brand);border-radius:999px;padding:3px 10px;font-size:12px;margin:0 0 4px 6px}
 .tag.b{background:#eef4ff;color:#2b5fd9}
 .top{display:flex;align-items:flex-end;justify-content:space-between;gap:14px;flex-wrap:wrap;margin-bottom:16px}
 .cards{display:grid;grid-template-columns:repeat(1,1fr)}
 .kpis{display:grid;grid-template-columns:repeat(5,1fr);gap:12px;margin-bottom:14px}
 .card{background:var(--card);border-radius:12px;padding:14px 15px;box-shadow:0 1px 2px rgba(16,24,40,.04),0 6px 20px rgba(16,24,40,.04)}
 .card.hi{outline:1.5px solid #c7dbff;background:linear-gradient(180deg,#f7faff,#fff)}
 .card.warn{outline:1.5px solid #ffd9c9;background:linear-gradient(180deg,#fffaf7,#fff)}
 .card .k{font-size:12px;color:var(--muted);margin-bottom:6px}
 .card .v{font-size:22px;font-weight:650}
 .card .s{font-size:11px;color:var(--muted);margin-top:4px;line-height:1.5}
 .panel{background:var(--card);border-radius:14px;padding:16px 16px 10px;box-shadow:0 1px 2px rgba(16,24,40,.04),0 6px 20px rgba(16,24,40,.04);margin-bottom:14px}
 .panel h3{font-size:14px;margin:0 0 2px;font-weight:600}
 .panel p.h{margin:0 0 8px;font-size:12px;color:var(--muted);line-height:1.6}
 .chart{width:100%;height:380px}
 .multi{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}
 .mini{height:200px}
 .mini t{font-size:11px;color:#4b5563;display:block;padding:2px 0 0 6px}
 table{width:100%;border-collapse:collapse;font-size:12.5px}
 th{color:var(--muted);font-weight:500;text-align:left;padding:8px 6px;border-bottom:1px solid var(--line);white-space:nowrap}
 td{padding:7px 6px;border-bottom:1px solid var(--line)}
 td.r,th.r{text-align:right}
 .note{background:#fffaf6;border:1px solid #ffe4d4;border-radius:12px;padding:14px 16px;font-size:12.5px;line-height:1.85;margin-top:14px;color:#5b4636}
 .note b{color:#b6501f}
 .note.blue{background:#f6f9ff;border-color:#dbe8ff;color:#2c3e57}
 .note.blue b{color:#1f4f9c}
 .pill{display:inline-block;font-size:11px;padding:1px 8px;border-radius:999px;background:#eef2f7;color:#475569}
 .pill.g{background:#eafaf0;color:#127a4a}.pill.o{background:#fff1ea;color:#b6501f}.pill.r{background:#fdecec;color:#b3261e}
 @media (max-width:980px){.kpis{grid-template-columns:repeat(2,1fr)}.multi{grid-template-columns:1fr}}
</style></head><body><div class="wrap">
<div class="top"><div>
<h1>十五只策略批次 · 调仓记录还原与 VQ 口径对账</h1>
<div class="sub">荣港 ETF组合宝 · B01~B14 共 14 只新策略 + 原油商品轮动（作者各异）· 平台披露 vs 照记录重放（VQ 口径 / 理想化）<br>
共 <b id="nlegs"></b> 条调仓腿、<b id="ndates"></b> 个调仓日；每条腿都核对过「成交价 = 当日开盘价」</div>
</div><div><span class="tag">记录重放 · VQ 口径</span><span class="tag b">2026-12-31</span></div></div>

<div class="kpis">
  <div class="card hi"><div class="k">可还原的 15 只（B01~B14 + OIL，全部）· 平台年化中位</div><div class="v" id="k1"></div><div class="s" id="k1s"></div></div>
  <div class="card hi"><div class="k">重放 VQ 年化中位</div><div class="v" id="k2"></div><div class="s" id="k2s"></div></div>
  <div class="card"><div class="k">重放理想化年化中位</div><div class="v" id="k3"></div><div class="s" id="k3s"></div></div>
  <div class="card warn"><div class="k">口径损耗（理想 − VQ）中位</div><div class="v" id="k4"></div><div class="s">滑点 5bp + 佣金 0.03%（最低 5 元）+ 100 份整手 + 9.5% 开盘带 + 量限</div></div>
  <div class="card"><div class="k">平台年化落在 [VQ, 理想] 之内</div><div class="v" id="k5"></div><div class="s">15 只里含边界 11 只；另 3 只略低于 VQ（B01 仅低 0.4pp，属窗口持平）、1 只略高于理想（B14 +0.5pp）</div></div>
</div>

<div class="panel"><h3>① 年化三连：平台披露 / 重放 VQ / 重放理想化</h3>
<p class="h">细线从 VQ（深蓝）连到理想化（浅蓝），橙点为平台披露。点落在两蓝点之间，说明平台的收益口径介于「扣成本、有涨跌停与量限」与「零成本、无限价」之间。</p>
<div id="c1" class="chart"></div></div>

<div class="panel"><h3>② 最大回撤：平台披露 vs 重放 VQ</h3>
<p class="h">大多数策略两者几乎重合；<b>#NY02-2.0纳指原油（B03）</b>差得最远——2018-10-11 嘉实原油LOF 开盘 −10%，被 9.5% 开盘带拦下无法卖出，硬吃后续 −50% 溢价崩塌，把回撤从 −20% 放大到 −58%。</p>
<div id="c2" class="chart"></div></div>

<div class="panel"><h3>③ 各策略重放净值（深蓝 = VQ 口径，浅蓝虚 = 理想化，对数轴）</h3>
<p class="h">起点为各自记录的第一笔调仓（重放窗口）；理想化曲线在上方说明成本与执行约束是主要磨损来源。</p>
<div class="multi" id="multi"></div></div>

<div class="panel"><h3>④ 记录覆盖时间轴</h3>
<p class="h">灰条 = 平台披露的回测区间；蓝条 = 调仓历史截图实际覆盖的区间。<b>B08 跨境轮动</b>平台从 2019-09 起、记录只从 2023-12-21 起（截图只到近三年）；<b>B07</b> 前段缺 7 个月；<b>B12</b>（2022-11-02 起）、<b>B13 金纳油创 61-17</b>（2017-08-01~2026-12-22）、<b>B14 常持4只</b>（2022-07-06~2026-10-08，止于最后调仓日而非缺失）与平台区间基本重合；本轮补上 <b>B09 神奇九转</b>（2012-07-27~2026-10-15，56 日 107 腿，只比平台 2012-06-13 晚 6 周）—— 至此 <b>15 只全部有记录</b>。</p>
<div id="c4" class="chart"></div></div>

<div class="panel"><h3>⑤ 口径损耗来源：逐项关掉后年化回升多少（pp/年）</h3>
<p class="h">从 VQ 全开出发，每次只关掉一项看年化回升：<b>交易成本</b>是主因（中位 6.2pp，含佣金/最低 5 元/滑点 5bp/低价 LOF 0.001 元取整；<b>B02</b> 15.1pp、<b>B12</b> 14.1pp、<b>B08</b> 12.5pp、<b>B04</b> 10.2pp 最高）；<b>9.5% 开盘带</b>次之（中位 0.9pp，但 <b>B10</b> 11.4pp、<b>B03</b> 9.5pp 两只重灾）；<b>成交量上限</b>只对 <b>B07</b>（+14.4pp）与 <b>B13</b>（+6.0pp，两只 LOF 当年日均成交只有十万级）致命；100 份整手影响≈0。灰色是交互项（各项同时生效时的非线性部分）。</p>
<div id="c5" class="chart"></div></div>

<div class="panel"><h3>⑥ 未成交构成（按策略）</h3>
<p class="h">整批共 <span id="ntot"></span> 单未成交/部分成交（占全部 <span id="nord"></span> 笔委托的 <span id="npct"></span>%）。占比最高的是 <b>B07 财富福鑫</b>（501046 定开基金多数交易日无量，量限 92 单只成交了一部分；卖不满又连带 511360 现金不足 45 单）、<b>B13 金纳油创 61-17</b>（70 单：黄金主题 161116 30 单 + 嘉实原油 160723 17 单，两只 LOF 在 2017~2023 日均成交额只有 10 万级）与 <b>B03</b>（161716 招商双债LOF 有 26 天缺完整行情、160723 嘉实原油LOF 量小 11 单）。<b>现金不足</b>多半不是真没钱：要么卖单被量限/开盘带打折后买不满，要么像 <b>B12</b> 那样满仓卖出再满仓买入时差 100~200 股尾数（B12 未成交 6 单全是这种）。</p>
<div id="c6" class="chart"></div></div>

<div class="panel"><h3>⑦ 对账总表</h3>
<div style="max-height:460px;overflow:auto"><table id="tt"><thead><tr>
<th>策略</th><th class="r">平台年化</th><th class="r">VQ 年化</th><th class="r">理想 年化</th><th class="r">平台回撤</th><th class="r">VQ 回撤</th><th class="r">调仓/年</th><th class="r">记录调仓日</th><th class="r">腿数</th><th>位置</th></tr></thead><tbody></tbody></table></div></div>

<div class="panel"><h3>⑧ 记录质量</h3>
<p class="h">成交价与当日开盘价一致率 <b id="hok"></b>%；其余为数值读偏（少一位/多一位，已按开盘价更正）、当日无行情的 4 条（2026-12-31 的红利低波50ETF南方，数据尚未更新），以及 B09 的 1 条 2013-04-01 买 511880（平台在上市前给的面值占位价，实际 2013-04-18 上市，VQ 记未成交）。每日「调前权重合计 / 调后权重合计」均 ≤ 100.3%，无一条权重矛盾。</p>
<table id="tq"><thead><tr><th>策略</th><th>记录起止</th><th class="r">调仓日</th><th class="r">腿数</th><th class="r">标的数</th><th class="r">成交/未成交</th><th>备注</th></tr></thead><tbody></tbody></table></div>

<div class="note blue"><b>怎么读：</b>
① <b>15 只全部可还原（B01~B14 + 原油复核）里，11 只的平台年化落在 [VQ, 理想] 区间内</b>；平台年化中位 49.2%、VQ 42.2%、理想化 61.8%、口径损耗中位 13.9pp（落进区间的那 11 只，平台在区间中位只走到约 41%，偏 VQ 一侧）：平台自己也扣了佣金与滑点，只是没扣 9.5% 带与量限拦单的连锁后果。
② <b>B14 常持4只 是全批唯一「零执行损耗」的策略</b>：40% 红利低波50ETF南方 + 30% 纳指ETF广发 + 20% 豆粕ETF华夏 + 10% 黄金ETF华安，季初首日恒比再平衡（4 次/年）、换手 0.19 倍、未成交 0 单、成本 0.1pp；平台 17.38% / VQ 16.8% / 理想 16.9%、回撤 -7.86% vs -7.2%，三者几乎重合 —— 这也是「记录还原 + 回放引擎」整条链路最干净的一次校验。
③ <b>B13 金纳油创 61-17 是全批「容量最虚」的策略</b>：纳指/嘉实原油/黄金主题/创业板 4 只，单持 100% ↔ 空仓（53/216 天空仓），23 次/年；平台 54.93%，VQ 48.2% / 理想 63.3%，损耗 15.1pp = 成本 5.8 + 开盘带 2.3 + <b>量限 6.0</b> + 交互 1.0；未成交 70 单（占 411 笔委托 17%，全批最高）。量限全在两只 LOF：<b>黄金主题 161116 30 单</b>（2018 年日均成交额中位 11.8 万、2023 年 11.5 万，2025 年才到 3,911 万）、<b>嘉实原油 160723 17 单</b>（2018 年中位仅 9.5 万/日）—— 页面写 <70 万，实际 10 万本金在 2017~2023 就有多天吃不下。
④ <b>三只低于 VQ</b>：B01 -0.4pp（平台起点早 6 周的空仓窗口差，视为持平）、B08 -3.3pp（记录只 3 年，不可比）、B12 -3.1pp（113.15% vs 116.2%，平台与 VQ 几乎同构）；<b>一只高于理想</b>：B14 +0.5pp（再平衡时点与分红再投的近似差，噪声级）。
⑤ 其它三只的「病」：<b>B03 的坑在回撤</b>（2018-10-11 被 9.5% 开盘带拦掉卖出，回撤 -20% → -58%）；<b>B07 的坑在容量</b>（501046 定开、日均 74 万，量限 92 单 + 45 单现金不足）；<b>B08 的坑在成本</b>（41 倍换手、成本 12.5pp）。
⑥ <b>B09 神奇九转本轮补齐，也是全批对账最吻合的一只</b>：510300 沪深300ETF 与 511880 银华日利 100% 二选一切换，14.5 年只调 56 次、换手 3.7 倍；平台 8.09% / -40.38% 距 [VQ 7.6, 理想 8.3] 中点仅 <b>+0.14pp</b>（15 只最小），回撤 -39.6% 几乎重合（峰 2015-04-27 → 谷 2016-01-28），损耗 0.7pp 全是成本、带宽/量限/整手全为 0 —— 但它把 2015 年的 -40% 原封不动吃了下来，年化只比基准 3.66% 高 4.4pp。</div>

<div class="note"><b>边界：</b>
① 记录是「调仓历史」的 OCR 转写（每张 1.7~4.2 万像素长图切片识别，__NLEGS__ 条腿），权重用「调前→调后」链式重建；本轮补 B09 的 1 张长图（h56，56 日 107 腿、权重链 0 矛盾、每日合计恒 100%/0%）—— 至此 B01~B14 + OIL 全部还原；上一轮补的 B13（h51/h52/h53，216 日 325 腿）与 B14（h55，18 日 72 腿，权重恒为 40/30/20/10）仍在；B09 的 511880 在腾讯源只有 2013-07 之后的数据，用新浪源补了 2013-04-18 起 55 个交易日（衔接处逐字段一致）；上一轮修掉的「0.00% -> 0.00%」买入腿 bug（B01 2025-07-01、OIL 2025-06-05、B08 2024-01-11、B12 2024-10-11 共 4 条）仍生效，修正后 B01 VQ 17.6%→20.4%、B08 34.0%→35.3%、OIL 累计 326.8%→326.6%；② 平台年化是它自己回测区间的数，我们的年化是「记录首个调仓日 ~ 2026-12-31」，B08 短 4.2 年、B07 短 0.6 年、B01 起点晚 6 周、B14 记录止于最后调仓日 2026-10-08（每季调一次，非缺失），不能直接当同一区间比；③ 重放本金 10 万、按净值滚复利，到 2026 年 B13 已滚到约 357 万、B12 约 221 万 —— 后期的量限/现金不足正是「资金变大」的后果，若始终只有 10~70 万，量限项会明显小一些；重放也未计冲击成本与 T+1 无法成交的顺延（VQ 引擎挂单当日有效）；④ 平台披露的夏普/波动口径与我们的 252 日、rf=0 不完全可比，故只列年化与回撤做对账；⑤ 原油商品轮动（OIL）上一轮的 1316px 长图比 1024px 版多出 2019-09~2020-02 大约 39 个调仓日、118 条腿，重放年化从 23.3% 修正为 23.0%（累计 198.7% → 326.6%，窗口 5.2 年 → 7.3 年）。</div>
</div>
<script>__ECHARTS__</script>
<script>
const D=__PAYLOAD__;
const C={plat:'#e8622d',vq:'#4b7bec',ideal:'#9dc0f7',grid:'#f1f3f6'};
const ax={axisLine:{lineStyle:{color:'#e5e7eb'}},axisLabel:{color:'#8a94a6',fontSize:11},splitLine:{lineStyle:{color:C.grid}},axisTick:{show:false}};
document.getElementById('nlegs').textContent=D.legs.toLocaleString();
document.getElementById('ndates').textContent=D.dates.toLocaleString();
document.getElementById('hok').textContent=D.hist_ok;
const have=D.rows.filter(r=>r.vq!==null);
const med=a=>{const b=a.slice().sort((x,y)=>x-y);const n=b.length;return n%2?b[(n-1)/2]:(b[n/2-1]+b[n/2])/2;};
const pm=med(have.map(r=>r.plat)), vm=med(have.map(r=>r.vq)), im=med(have.map(r=>r.ideal));
document.getElementById('k1').textContent=pm.toFixed(1)+'%';
document.getElementById('k1s').textContent='最低 '+Math.min(...have.map(r=>r.plat)).toFixed(1)+'% · 最高 '+Math.max(...have.map(r=>r.plat)).toFixed(1)+'%';
document.getElementById('k2').textContent=vm.toFixed(1)+'%';
document.getElementById('k2s').textContent='范围 '+Math.min(...have.map(r=>r.vq)).toFixed(1)+'% ~ '+Math.max(...have.map(r=>r.vq)).toFixed(1)+'%';
document.getElementById('k3').textContent=im.toFixed(1)+'%';
document.getElementById('k3s').textContent='范围 '+Math.min(...have.map(r=>r.ideal)).toFixed(1)+'% ~ '+Math.max(...have.map(r=>r.ideal)).toFixed(1)+'%';
document.getElementById('k4').textContent=med(have.map(r=>r.loss)).toFixed(1)+'pp';
const _unf=have.reduce((a,r)=>a+(r.unf||0),0), _trd=have.reduce((a,r)=>a+(r.trades||0),0);
document.getElementById('ntot').textContent=_unf.toLocaleString();
document.getElementById('nord').textContent=(_unf+_trd).toLocaleString();
document.getElementById('npct').textContent=(100*_unf/(_unf+_trd)).toFixed(1);
document.getElementById('k5').textContent=have.filter(r=>r.plat>=r.vq-0.05&&r.plat<=r.ideal+0.05).length+' / '+have.length;

// ① 三连 dumbbell
(function(){
 const rows=D.rows.slice().sort((a,b)=>b.plat-a.plat); // 含无记录
 const ch=echarts.init(document.getElementById('c1'));
 const Y=rows.map(r=>r.name);
 const seg=rows.map(r=>({value:r.vq===null?null:[r.vq,r.ideal]}));
 ch.setOption({
  tooltip:{trigger:'axis',formatter:p=>{const r=rows[p[0].dataIndex];return `<b>${r.name}</b><br/>平台 ${r.plat}%（回撤 ${r.plat_mdd}%）<br/>VQ ${r.vq===null?'—':r.vq+'%'}<br/>理想化 ${r.ideal===null?'—':r.ideal+'%'}`}},
  legend:{top:0,right:0,textStyle:{fontSize:11,color:'#6b7280'},data:['VQ → 理想化','重放 VQ','重放理想','平台披露']},
  grid:{left:210,right:58,top:30,bottom:26},
  xAxis:{type:'value',axisLabel:{color:'#8a94a6',formatter:v=>v+'%'},splitLine:{lineStyle:{color:C.grid}},axisLine:{show:false}},
  yAxis:{type:'category',data:Y,inverse:true,axisLabel:{color:'#4b5563',fontSize:11},axisLine:{lineStyle:{color:'#e5e7eb'}},axisTick:{show:false}},
  series:[
   {name:'VQ → 理想化',type:'custom',renderItem:(p,api)=>{const v=api.value(1);if(!v)return;const a=api.coord([v[0],api.value(0)]),b=api.coord([v[1],api.value(0)]);return {type:'line',shape:{x1:a[0],y1:a[1],x2:b[0],y2:b[1]},style:{stroke:C.ideal,lineWidth:6,opacity:.55,caps:'round'}}},encode:{x:[1,2],y:0},data:rows.map((r,i)=>[i,r.vq,r.ideal]),silent:true},
   {name:'重放 VQ',type:'scatter',symbolSize:9,itemStyle:{color:C.vq},data:rows.map((r,i)=>r.vq===null?null:[r.vq,i])},
   {name:'重放理想',type:'scatter',symbolSize:8,itemStyle:{color:'#5b8def'},symbol:'diamond',data:rows.map((r,i)=>r.ideal===null?null:[r.ideal,i])},
   {name:'平台披露',type:'scatter',symbolSize:11,itemStyle:{color:C.plat},data:rows.map((r,i)=>[r.plat,i]),label:{show:true,position:"right",fontSize:10,color:"#b6501f",formatter:p=>p.value[0]+"%",distance:6,backgroundColor:'rgba(255,255,255,0.85)',padding:[1,2],borderRadius:2}}
  ]
 });
})();

// ② 回撤
(function(){
 const rows2=D.rows.slice().sort((a,b)=>(a.plat_mdd||0)-(b.plat_mdd||0)); // 越大越靠下
 const ch=echarts.init(document.getElementById('c2'));
 ch.setOption({tooltip:{trigger:'axis',axisPointer:{type:'shadow'}},
  legend:{top:0,right:0,textStyle:{fontSize:11,color:'#6b7280'}},
  grid:{left:210,right:30,top:30,bottom:24},
  xAxis:{type:'value',max:0,axisLabel:{color:'#8a94a6',formatter:v=>v+'%'},splitLine:{lineStyle:{color:C.grid}},axisLine:{show:false}},
  yAxis:{type:'category',data:rows2.map(r=>r.name),axisLabel:{color:'#4b5563',fontSize:11},axisLine:{lineStyle:{color:'#e5e7eb'}},axisTick:{show:false}},
  series:[
   {name:'重放 VQ',type:'bar',barWidth:9,itemStyle:{color:C.vq},data:rows2.map(r=>r.vq_mdd)},
   {name:'平台披露',type:'bar',barWidth:9,itemStyle:{color:C.plat},data:rows2.map(r=>r.plat_mdd)}
  ]});
})();

// ③ 小倍数
(function(){
 const box=document.getElementById('multi');
 D.rows.filter(r=>r.vq!==null).forEach(r=>{
  const div=document.createElement('div'); div.className='mini'; box.appendChild(div);
  const nv=D.navs[r.sid]; const ch=echarts.init(div);
  ch.setOption({title:{text:r.name+' · VQ '+r.vq+'% / 理想 '+r.ideal+'%',left:6,top:2,textStyle:{fontSize:11,fontWeight:500,color:'#374151'}},
   tooltip:{trigger:'axis'},grid:{left:36,right:10,top:26,bottom:20},
   xAxis:{type:'category',data:nv.vq.d,axisLabel:{show:false},axisTick:{show:false},axisLine:{lineStyle:{color:'#e5e7eb'}}},
   yAxis:{type:'log',axisLabel:{color:'#9ca3af',fontSize:9,formatter:v=>(v<1?v.toFixed(2):v>=10?v.toFixed(0):v.toFixed(1))+'x'},splitLine:{lineStyle:{color:C.grid}},axisLine:{show:false},axisTick:{show:false}},
   series:[
    {name:'理想化',type:'line',data:nv.ideal.v,showSymbol:false,lineStyle:{width:1,color:C.ideal,type:'dashed'}},
    {name:'VQ',type:'line',data:nv.vq.v,showSymbol:false,lineStyle:{width:1.5,color:C.vq}}
   ]});
  window.addEventListener('resize',()=>ch.resize());
 });
})();

// ④ 覆盖甘特
(function(){
 const rows=D.rows.slice().reverse();
 const ch=echarts.init(document.getElementById('c4'));
 const toD=s=>Date.parse(s);
 ch.setOption({tooltip:{trigger:'axis',axisPointer:{type:'shadow'},formatter:p=>{const r=rows[p[0].dataIndex];return `<b>${r.name}</b><br/>平台区间 ${r.p0} ~ ${r.p1}<br/>记录区间 ${r.r0||'—'} ~ ${r.r1||'—'}`}},
  legend:{top:0,right:0,textStyle:{fontSize:11,color:'#6b7280'}},
  grid:{left:200,right:30,top:30,bottom:30},
  xAxis:{type:'time',axisLabel:{color:'#8a94a6',fontSize:10},splitLine:{lineStyle:{color:C.grid}}},
  yAxis:{type:'category',data:rows.map(r=>r.name),axisLabel:{color:'#4b5563',fontSize:11},axisLine:{lineStyle:{color:'#e5e7eb'}},axisTick:{show:false}},
  series:[
   {name:'平台回测区间',type:'custom',itemStyle:{color:'#cbd5e1'},renderItem:(p,api)=>{const i=api.value(0);const s=api.coord([api.value(1),i]),e=api.coord([api.value(2),i]);const h=6;return {type:'rect',shape:{x:s[0],y:s[1]-h,width:Math.max(2,e[0]-s[0]),height:h},style:{fill:'#cbd5e1'},itemStyle:{color:'#cbd5e1'}}},encode:{x:[1,2],y:0},data:rows.map((r,i)=>[i,toD(r.p0),toD(r.p1)])},
   {name:'记录覆盖',type:'custom',itemStyle:{color:C.vq},renderItem:(p,api)=>{const i=api.value(0);if(!api.value(1))return;const s=api.coord([api.value(1),i]),e=api.coord([api.value(2),i]);const h=10;return {type:'rect',shape:{x:s[0],y:s[1]-h/2,width:Math.max(2,e[0]-s[0]),height:h},style:{fill:C.vq,r:3},itemStyle:{color:C.vq}}},encode:{x:[1,2],y:0},data:rows.map((r,i)=>[i,r.r0?toD(r.r0):null,r.r1?toD(r.r1):null])}
  ]});
})();

// ⑤ 损耗来源（堆叠）
(function(){
 const rows=have.slice().sort((a,b)=>(a.loss||0)-(b.loss||0));
 const items=[['cost','交易成本','#f6c39d'],['band','9.5% 开盘带','#e8622d'],['vol','成交量上限','#8b5cf6'],['lot','整手 100 份','#a3e635'],['other','交互/其他','#cbd5e1']];
 const ch=echarts.init(document.getElementById('c5'));
 ch.setOption({tooltip:{trigger:'axis',axisPointer:{type:'shadow'},formatter:p=>{const r=rows[p[0].dataIndex],d=D.decomp[r.sid];
    return `<b>${r.name}</b><br/>成本 ${d.cost} · 开盘带 ${d.band} · 量限 ${d.vol} · 整手 ${d.lot} · 其他 ${d.other}<br/>合计 ${r.loss}pp（理想 ${r.ideal}% − VQ ${r.vq}%）`}},
  legend:{top:0,right:0,textStyle:{fontSize:11,color:'#6b7280'}},
  grid:{left:200,right:56,top:34,bottom:26},
  xAxis:{type:'value',min:0,axisLabel:{color:'#8a94a6',formatter:v=>v+'pp'},splitLine:{lineStyle:{color:C.grid}},axisLine:{show:false}},
  yAxis:{type:'category',data:rows.map(r=>r.name),axisLabel:{color:'#4b5563',fontSize:11},axisLine:{lineStyle:{color:'#e5e7eb'}},axisTick:{show:false}},
  series: items.map(([k,label,color],i)=>({name:label,type:'bar',stack:'loss',barWidth:12,
    itemStyle:{color:color,borderRadius:i===0?[6,0,0,6]:0},
    data:rows.map(r=>D.decomp[r.sid][k]),
    label: i===items.length-1?{show:true,position:'right',fontSize:10,color:'#6b7280',formatter:p=>rows[p.dataIndex].loss+'pp'}:undefined}))
 });
})();

// ⑥ 未成交
(function(){
 const sids=Object.keys(D.reasons);
 const cats=['9.5% 开盘带','量限不足','缺行情','现金不足','涨停/跌停','整手不足','无价格'];
 const colors={'9.5% 开盘带':'#e8622d','量限不足':'#f0a184','缺行情':'#9dc0f7','现金不足':'#cbd5e1','涨停/跌停':'#8b5cf6','整手不足':'#a3e635','无价格':'#94a3b8'};
 const idx=sids.map(s=>D.rows.findIndex(r=>r.sid===s));
 const ch=echarts.init(document.getElementById('c6'));
 ch.setOption({tooltip:{trigger:'axis',axisPointer:{type:'shadow'}},
  legend:{top:0,right:0,textStyle:{fontSize:11,color:'#6b7280'}},
  grid:{left:210,right:40,top:34,bottom:26},
  xAxis:{type:'value',axisLabel:{color:'#8a94a6'},splitLine:{lineStyle:{color:C.grid}},axisLine:{show:false}},
  yAxis:{type:'category',data:sids.map(s=>D.rows[idx[sids.indexOf(s)]].name),axisLabel:{color:'#4b5563',fontSize:11},axisLine:{lineStyle:{color:'#e5e7eb'}},axisTick:{show:false}},
  series:cats.map(c=>({name:c,type:'bar',stack:'x',barWidth:12,itemStyle:{color:colors[c]},data:sids.map(s=>D.reasons[s][c]||0)}))
 });
})();

// ⑦ 总表
(function(){
 const tb=document.querySelector('#tt tbody');
 tb.innerHTML=D.rows.map(r=>{
  const pos=r.pos==='介于VQ与理想'?'<span class="pill g">介于 VQ 与理想</span>':r.pos==='略高于理想'?'<span class="pill">略高于理想</span>':r.pos==='低于VQ'?'<span class="pill o">低于 VQ</span>':r.pos==='高于理想'?'<span class="pill o">高于理想</span>':'<span class="pill r">无记录</span>';
  return `<tr><td><b>${r.name}</b><div style="font-size:11px;color:#8a94a6">${r.author} · ${r.model} · ${r.pub}</div></td>
  <td class="r">${r.plat}%</td><td class="r" style="color:#2b5fd9;font-weight:600">${r.vq===null?'—':r.vq+'%'}</td><td class="r">${r.ideal===null?'—':r.ideal+'%'}</td>
  <td class="r">${r.plat_mdd}%</td><td class="r">${r.vq_mdd===null?'—':r.vq_mdd+'%'}</td><td class="r">${r.freq}</td><td class="r">${r.reb===null?'—':r.reb}</td><td class="r">${r.legs===null?'—':r.legs}</td><td>${pos}</td></tr>`;
 }).join('');
})();

// ⑧ 记录质量表
(function(){
 const tb=document.querySelector('#tq tbody');
 tb.innerHTML=D.rows.map(r=>{
  const note=r.r0===null?'<span class="pill r">缩略图不可读</span>':
    (r.sid==='B08'?'记录只覆盖近 3 年，平台区间早 4.2 年无记录':
     r.sid==='B07'?'501046 日均成交 74 万，92 单量限只成交部分':
     r.sid==='B12'?'203 条腿全是 0↔100 全仓切换，权重链闭合，8 只 101 次完整来回':
     r.sid==='B13'?'100%↔空仓单持 4 只，53/216 天空仓，权重链 0 矛盾':
     r.sid==='B14'?'40/30/20/10 恒比季调，VQ≈理想≈平台，未成交 0 单':
     r.sid==='B09'?'510300↔511880 二元开关，56 日 107 腿、权重链闭合；与平台对账最吻合（+0.14pp）':'');
  return `<tr><td><b>${r.name}</b></td><td>${r.r0===null?'—':r.r0+' ~ '+r.r1}</td>
   <td class="r">${r.reb===null?'—':r.reb}</td><td class="r">${r.legs===null?'—':r.legs}</td><td class="r">${r.ncode===null?'—':r.ncode}</td>
   <td class="r">${r.trades===null?'—':r.trades+' / '+r.unf}</td><td>${note||'—'}</td></tr>`;
 }).join('');
})();
window.addEventListener('resize',()=>['c1','c2','c4','c5','c6'].forEach(id=>{const i=echarts.getInstanceByDom(document.getElementById(id));if(i)i.resize();}));
</script></body></html>"""

tpl = tpl.replace("__NLEGS__", f"{len(rip):,}")
ext = (ROOT / "echarts.min.js").read_text(encoding="utf-8")
html = tpl.replace("__ECHARTS__", ext).replace("__PAYLOAD__", json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
out = ROOT / "十二策略_对账看板.html"
out.write_text(html, encoding="utf-8")
print("written", out.name, round(out.stat().st_size / 1024 / 1024, 2), "MB")
