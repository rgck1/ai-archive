# -*- coding: utf-8 -*-
"""VQ 口径 12 策略 5 模板 · 对账看板"""
import json
import math
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parent

TOT = pd.read_csv(ROOT / "VQ对账_总表.csv")
ORD = ["S%02d" % i for i in range(1, 13)]
TOT["策略ID"] = pd.Categorical(TOT["策略ID"], ORD, ordered=True)
TOT = TOT.sort_values("策略ID").reset_index(drop=True)


def num(v, nd=4):
    if v is None:
        return None
    try:
        f = float(v)
    except Exception:
        return None
    if math.isnan(f) or math.isinf(f):
        return None
    return round(f, nd)


def txt(v):
    if v is None:
        return ""
    if isinstance(v, float) and math.isnan(v):
        return ""
    return str(v)


rows = []
for r in TOT.itertuples(index=False):
    r = r._asdict() if hasattr(r, "_asdict") else r.__dict__
    rows.append(dict(
        id=str(r["策略ID"]), name=r["策略"], tpl=r["模板"], tpl_desc=r["模板说明"],
        tplAnn=num(r["模板年化"]), tplCum=num(r["模板累计"]), tplMdd=num(r["模板最大回撤"]),
        tplSh=num(r["模板夏普"]), tplVol=num(r["模板波动"]),
        ideal=num(r["模板年化_理想化"]), idealMdd=num(r["模板最大回撤_理想化"]),
        loss=num(r["口径损耗pp"], 2),
        turns=num(r["年化换手"], 2), cash=num(r["平均现金占比"]), hold=num(r["平均持仓只数"], 2),
        rebY=num(r["调仓次数每年"], 1), trades=num(r["成交笔数"], 0), unfilled=num(r["未成交笔数"], 0),
        fee=num(r["费用"], 1), holdDays=num(r["平均持有交易日"], 1),
        platAnn=num(r["平台年化"]), platMdd=num(r["平台最大回撤"]), platSh=num(r["平台夏普"]),
        platCum=num(r["平台累计"], 2), platRange=txt(r["平台区间"]), platSrc=txt(r["平台来源"]),
        replayCum=num(r["重放累计"]), replayAnn=num(r["重放年化"]),
        replayCumI=num(r["重放累计_理想化"]), replayAnnI=num(r["重放年化_理想化"]),
        replayLoss=num(r["重放口径损耗pp"], 2), replayMdd=num(r["重放最大回撤"]),
        replaySh=num(r["重放夏普"]), replayRange=txt(r["重放区间"]),
        replayTrades=num(r["重放成交笔数"], 0), replayUnfilled=num(r["重放未成交"], 0),
    ))

# ===== 净值（抽样到 ~420 点）=====
def load_nav(fn, max_pts=420):
    df = pd.read_csv(ROOT / fn, parse_dates=["date"]).set_index("date")
    n = len(df)
    step = max(1, n // max_pts)
    idx = list(range(0, n, step))
    if idx[-1] != n - 1:
        idx.append(n - 1)
    dates = [d.strftime("%Y-%m-%d") for d in df.index]
    series = {}
    for c in df.columns:
        vals = df[c].values
        series[c] = [None if (isinstance(v, float) and math.isnan(v)) else round(float(v), 4) for v in vals]
    return dict(dates=dates, idx=idx, series=series)


nav_tpl = load_nav("VQ对账_模板净值.csv")
nav_rep = load_nav("VQ对账_重放净值.csv")

# 抽样：只保留 idx 处
sub_tpl = dict(dates=[nav_tpl["dates"][i] for i in nav_tpl["idx"]],
               series={k: [v[i] for i in nav_tpl["idx"]] for k, v in nav_tpl["series"].items()})
sub_rep = dict(dates=[nav_rep["dates"][i] for i in nav_rep["idx"]],
               series={k: [v[i] for i in nav_rep["idx"]] for k, v in nav_rep["series"].items()})

# ===== 未成交 =====
UN = pd.read_csv(ROOT / "VQ对账_未成交明细.csv")
UT = UN[~UN["策略"].str.contains("重放")].copy()
UT["partial"] = UT["filled"].fillna(0) > 0


def unf_cat(r):
    if r["reason"] == "volume_limit":
        return "成交量上限" if r["partial"] else "成交量上限"
    if r["reason"] == "insufficient_cash":
        return "现金不足"
    if r["reason"] == "missing_bar":
        return "执行日缺行情"
    if r["reason"] in ("etf_open_high", "etf_open_low"):
        return "9.5% 涨跌停带"
    return "其他"


UT["cat"] = UT.apply(unf_cat, axis=1)
UCATS = ["成交量上限", "现金不足", "执行日缺行情", "9.5% 涨跌停带", "其他"]
unf = {c: [int(((UT["策略ID"] == sid) & (UT["cat"] == c)).sum()) for sid in ORD] for c in UCATS}
unf_part = {c: [int(((UT["策略ID"] == sid) & (UT["cat"] == c) & (UT["partial"])).sum()) for sid in ORD] for c in UCATS}

# ===== 关键数字 =====
plat = [r["platAnn"] for r in rows if r["platAnn"] is not None and r["platSrc"] == "平台披露"]
tplv = [r["tplAnn"] for r in rows if r["platAnn"] is not None and r["platSrc"] == "平台披露"]
idealv = [r["ideal"] for r in rows if r["platAnn"] is not None and r["platSrc"] == "平台披露"]
lossv = [r["loss"] for r in rows if r["platAnn"] is not None and r["platSrc"] == "平台披露"]
mean = lambda a: sum(a) / len(a)
rep_diffs = [abs((r["replayAnn"] - r["platAnn"]) * 100) for r in rows
             if r["replayAnn"] is not None and r["platAnn"] is not None]
meta = dict(
    n_plat=len(plat),
    plat_mean=round(mean(plat) * 100, 1),
    tpl_mean=round(mean(tplv) * 100, 1),
    ideal_mean=round(mean(idealv) * 100, 1),
    loss_mean=round(mean(lossv), 1),
    loss_med=round((sorted([r["loss"] for r in rows if r["loss"] is not None])[5] + sorted([r["loss"] for r in rows if r["loss"] is not None])[6]) / 2, 1),
    gap=round((mean(plat) - mean(idealv)) * 100, 1),
    unf_total=int(len(UT)),
    replay_n=int(sum(1 for r in rows if r["replayAnn"] is not None)),
    rep_match=int(sum(1 for d in rep_diffs if d <= 8)),
)

# ===== 重放对账 =====
rep_rows = []
for r in rows:
    if r["replayAnn"] is None:
        continue
    rep_rows.append(dict(
        id=r["id"], name=r["name"], tpl=r["tpl"],
        plat=r["platAnn"], rep=r["replayAnn"], repI=r["replayAnnI"],
        repCum=r["replayCum"], repCumI=r["replayCumI"],
        range=r["replayRange"], platRange=r["platRange"],
        diff=round((r["replayAnn"] - r["platAnn"]) * 100, 1) if r["platAnn"] is not None else None,
    ))

payload = dict(meta=meta, rows=rows, repRows=rep_rows,
               navTpl=sub_tpl, navRep=sub_rep,
               unf=dict(ids=ORD, cats=UCATS, data=unf, part=unf_part))

tpl = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>VQ 口径 · 12 策略 5 模板 · 批量重跑与平台对账</title>
<style>
  :root{--bg:#f6f7f9;--card:#fff;--ink:#1f2937;--muted:#8a94a6;--line:#eef0f4;--up:#e0403f;--down:#12a05c;--brand:#e8622d;--blue:#4b7bec;}
  *{box-sizing:border-box;}
  body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",Segoe UI,sans-serif;}
  .wrap{max-width:1280px;margin:0 auto;padding:26px 22px 46px;}
  .top{display:flex;align-items:flex-end;justify-content:space-between;gap:14px;flex-wrap:wrap;margin-bottom:16px;}
  h1{font-size:23px;margin:0 0 6px;letter-spacing:.2px;}
  .sub{color:var(--muted);font-size:13px;line-height:1.7;}
  .tag{display:inline-block;background:#fff1ea;color:var(--brand);border-radius:999px;padding:3px 10px;font-size:12px;margin:0 0 4px 6px;}
  .tag.b{background:#eef4ff;color:#2b5fd9;}
  .cards{display:grid;grid-template-columns:repeat(6,1fr);gap:12px;margin-bottom:14px;}
  .card{background:var(--card);border-radius:12px;padding:14px 15px;box-shadow:0 1px 2px rgba(16,24,40,.04),0 6px 20px rgba(16,24,40,.04);}
  .card.hi{outline:1.5px solid #c7dbff;background:linear-gradient(180deg,#f7faff,#fff);}
  .card.warn{outline:1.5px solid #ffd9c9;background:linear-gradient(180deg,#fffaf7,#fff);}
  .card .k{font-size:12px;color:var(--muted);margin-bottom:6px;}
  .card .v{font-size:22px;font-weight:650;letter-spacing:.2px;}
  .card .s{font-size:11px;color:var(--muted);margin-top:4px;line-height:1.5;}
  .grid{display:grid;grid-template-columns:1.35fr 1fr;gap:14px;margin-bottom:14px;}
  .grid2{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-bottom:14px;}
  .panel{background:var(--card);border-radius:14px;padding:16px 16px 10px;box-shadow:0 1px 2px rgba(16,24,40,.04),0 6px 20px rgba(16,24,40,.04);}
  .panel h3{font-size:14px;margin:0 0 2px;font-weight:600;}
  .panel p.h{margin:0 0 8px;font-size:12px;color:var(--muted);line-height:1.6;}
  .chart{width:100%;height:330px;}
  .chart.sm{height:300px;}
  .chart.lg{height:380px;}
  .chart.xl{height:430px;}
  table{width:100%;border-collapse:collapse;font-size:12.5px;}
  th{color:var(--muted);font-weight:500;text-align:left;padding:8px 6px;border-bottom:1px solid var(--line);white-space:nowrap;}
  td{padding:7px 6px;border-bottom:1px solid var(--line);}
  td.r,th.r{text-align:right;}
  .wrapx{max-height:480px;overflow:auto;}
  .neg{color:var(--down);} .pos{color:var(--up);}
  .note{background:#fffaf6;border:1px solid #ffe4d4;border-radius:12px;padding:14px 16px;font-size:12.5px;line-height:1.85;margin-top:14px;color:#5b4636;}
  .note b{color:#b6501f;}
  .note.blue{background:#f6f9ff;border-color:#dbe8ff;color:#2c3e57;}
  .note.blue b{color:#1f4f9c;}
  .pill{display:inline-block;padding:1px 7px;border-radius:999px;font-size:11px;background:#f1f5f9;color:#64748b;}
  @media (max-width:980px){.cards{grid-template-columns:repeat(3,1fr);}.grid,.grid2{grid-template-columns:1fr;}}
</style>
</head>
<body>
<div class="wrap">
  <div class="top">
    <div>
      <h1>VQ 口径 · 12 策略 → 5 模板 · 批量重跑与平台对账</h1>
      <div class="sub">执行口径：Vibe-Quant（信号 T-1 收盘 · T 开盘成交 · 滑点 5bp + 佣金 0.03%/5 元 · 100 份整手 · 9.5% 开盘带 · 成交量上限）<br>
      数据：腾讯日线 48 只 ETF/LOF · 不复权 OHLCV + 后复权收盘 · 统一 10 万本金 · 2015-10 ~ 2026-12</div>
    </div>
    <div style="text-align:right">
      <span class="tag">12 策略 × 模板 VQ / 理想化</span><br>
      <span class="tag b">10 策略 × 记录重放</span>
    </div>
  </div>

  <div class="cards">
    <div class="card"><div class="k">平台披露均值（10 个）</div><div class="v pos" id="k1">—</div><div class="s">平台自报年化</div></div>
    <div class="card hi"><div class="k">模板 VQ 口径均值</div><div class="v" style="color:#2b5fd9" id="k2">—</div><div class="s">同节律、全摩擦</div></div>
    <div class="card"><div class="k">模板理想化均值</div><div class="v" id="k3">—</div><div class="s">零成本 / 无带 / 无整手</div></div>
    <div class="card warn"><div class="k">执行口径损耗</div><div class="v" id="k4">—</div><div class="s" id="k4s"></div></div>
    <div class="card"><div class="k">剩余缺口（参数/信号）</div><div class="v" id="k5">—</div><div class="s">平台均值 − 理想化均值</div></div>
    <div class="card"><div class="k">记录重放可比性</div><div class="v" id="k6">—</div><div class="s">年化差 ≤8pp 计入 · 窗口不同仅比量级</div></div>
  </div>

  <div class="panel" style="margin-bottom:14px">
    <h3>① 平台 vs 模板理想化 vs 模板 VQ：10 个有披露的策略</h3>
    <p class="h">按平台年化降序。平台（橙）→ 理想化模板（浅蓝）：信号/参数缺口；理想化（浅蓝）→ VQ 模板（深蓝）：执行口径损耗。</p>
    <div id="c1" class="chart xl"></div>
  </div>

  <div class="grid">
    <div class="panel">
      <h3>② 模板 VQ 净值曲线（对数轴，12 个策略）</h3>
      <p class="h">各策略从首个执行日前一交易日 = 1 起算；悬停可看单条。同期起点不同，只比形状与回撤，不比终点高低。</p>
      <div id="c2" class="chart"></div>
    </div>
    <div class="panel">
      <h3>③ 执行口径损耗（pp / 年，理想化 − VQ）</h3>
      <p class="h">中位 2.0pp，均值 3.7pp；S04 高达 10.8pp（日频 + K=1 高换手），S11/S12 约 0（月度低频）。</p>
      <div id="c3" class="chart"></div>
    </div>
  </div>

  <div class="panel" style="margin-bottom:14px">
    <h3>④ 记录重放对账：照抄平台调仓记录，只把执行器换成 VQ</h3>
    <p class="h">柱=年化（%）。重放窗口与平台全期窗口不一致（见下表区间），累计不可直接相减，只比年化量级。</p>
    <div id="c4" class="chart"></div>
  </div>

  <div class="grid2">
    <div class="panel">
      <h3>⑤ 未成交原因分布（仅模板重跑，共 <span id="un">—</span> 行）</h3>
      <p class="h">堆叠=各策略未成交笔数。S02 的 320 笔几乎全是 160613 日均成交额 ~4 万元的流动性约束。</p>
      <div id="c5" class="chart"></div>
    </div>
    <div class="panel">
      <h3>⑥ 5 个模板的"可实现性"分组</h3>
      <p class="h">横轴=模板 VQ 年化，纵轴=模板夏普，气泡=策略；越靠右上越经得起 VQ 口径。</p>
      <div id="c6" class="chart"></div>
    </div>
  </div>

  <div class="panel" style="margin-bottom:14px">
    <h3>⑦ 12 策略逐项对账表</h3>
    <p class="h">单位 %；回撤为负值。S11/S12 平台数来自网传/研报口径，无完整区间。</p>
    <div class="wrapx">
    <table id="tt">
      <thead><tr>
        <th>ID</th><th>策略</th><th>模板</th><th class="r">平台年化</th><th class="r">模板 VQ</th><th class="r">模板理想</th>
        <th class="r">口径损耗</th><th class="r">VQ 回撤</th><th class="r">VQ 夏普</th><th class="r">调仓/年</th>
        <th class="r">重放年化</th><th class="r">重放理想</th><th>重放区间</th>
      </tr></thead><tbody></tbody>
    </table></div>
  </div>

  <div class="panel" style="margin-bottom:14px">
    <h3>⑧ 记录重放：区间与可比性</h3>
    <div class="wrapx">
    <table id="tr">
      <thead><tr><th>ID</th><th>策略</th><th>平台区间</th><th>重放区间</th><th class="r">平台年化</th><th class="r">重放 VQ</th><th class="r">重放理想</th><th class="r">差（重放−平台）</th><th>读法</th></tr></thead>
      <tbody></tbody>
    </table></div>
  </div>

  <div class="note blue">
    <b>读法</b>：① <b>平台数不能直接当可实现收益</b>：10 个平台策略均值 35.6%/年，同节律模板在 VQ 口径下只有 9.4%，连零成本的理想化模板也只有 13.0%；
    ② <b>执行口径不是主因</b>：三项损耗均值 3.7pp、中位 2.0pp，只有 S04（10.8pp）、S06（7.5pp）、S05（5.8pp）这类日/周频高换手才显著；
    ③ <b>主因是"信号与参数"</b>：平台没有公开参数页，模板只能按调仓节律近似，剩余约 22pp 的缺口多数来自这一层（以及平台自身的零成本/理想成交/样本内调参）；
    ④ <b>记录重放证明执行层自洽</b>：照抄平台记录只换执行器，S01 重放 29.2% vs 平台 31.5%（理想化 34.4% 直接越过平台），说明平台≈零成本；S06 重放理想 121.4% vs 平台 1156.5%，10 倍级缺口坐实其数据不自洽。
  </div>

  <div class="note">
    <b>边界</b>：① 参数按节律校准（年调仓次数为主、持有期 1/4 权重），<b>没有用收益挑参数</b>；模板收益是"同节律可实现收益"，不是平台策略真实收益；
    ② S02 因 160613 流动性（日均成交额约 4 万元）在 VQ 量限下几乎无法成交，>5 万资金即不可执行；
    ③ 9.5% 开盘带对 20% 涨跌幅 ETF 偏保守（VQ 原样），模板里共拦截 6 次，影响可忽略；
    ④ 默认现金 0 息，平台空仓多以货币 ETF 替代，部分策略空仓期收益被略去；⑤ 数据为腾讯日线，开盘价模拟成交，未计冲击与溢价。
  </div>
</div>

<script>__ECHARTS__</script>
<script>
const D = __PAYLOAD__;
const c = id => echarts.init(document.getElementById(id));
const M = D.meta;
const pct = (v,d) => (v===null||v===undefined||isNaN(v)) ? '—' : (v*100).toFixed(d===undefined?1:d)+'%';
const pp = v => (v===null||v===undefined) ? '—' : (v>0?'+':'')+v.toFixed(1)+'pp';
const C = {plat:'#e8622d', ideal:'#9dc0f7', vq:'#4b7bec', rep:'#7c5cf0', repI:'#c3b2fa', grid:'#f1f3f6', axis:'#8a94a6'};
const baseAx = {axisLine:{lineStyle:{color:'#e5e7eb'}},axisLabel:{color:'#8a94a6',fontSize:11},splitLine:{lineStyle:{color:C.grid}},axisTick:{show:false}};

document.getElementById('k1').textContent = M.plat_mean.toFixed(1)+'%';
document.getElementById('k2').textContent = M.tpl_mean.toFixed(1)+'%';
document.getElementById('k3').textContent = M.ideal_mean.toFixed(1)+'%';
document.getElementById('k4').textContent = M.loss_mean.toFixed(1)+'pp';
document.getElementById('k4s').textContent = '中位 '+M.loss_med.toFixed(1)+'pp · 最大 10.8pp';
document.getElementById('k5').textContent = M.gap.toFixed(1)+'pp';
document.getElementById('k6').textContent = M.rep_match+' / '+M.replay_n+' 同量级';
document.getElementById('un').textContent = M.unf_total;

// 1 平台 vs 理想 vs VQ
(function(){
  const rows = D.rows.filter(r=>r.platSrc==='平台披露').sort((a,b)=>a.platAnn-b.platAnn);
  const ch = c('c1');
  const mk = (name, key, color, lab) => ({name, type:'bar', barGap:'14%', barWidth:7,
    itemStyle:{color, borderRadius:[0,3,3,0]},
    label:{show:!!lab, position:'right', fontSize:10, color:'#6b7280', formatter:p=>p.value===null?'':p.value.toFixed(1)+'%'},
    data: rows.map(r=> r[key]===null?null:+(r[key]*100).toFixed(1))});
  ch.setOption({
    tooltip:{trigger:'axis',axisPointer:{type:'shadow'},valueFormatter:v=>v===null?'—':v+'%'},
    legend:{top:0,right:0,textStyle:{color:'#6b7280',fontSize:11},itemWidth:12,itemHeight:8},
    grid:{left:112,right:56,top:30,bottom:26},
    xAxis:{type:'value',max:96,axisLabel:{color:'#8a94a6',fontSize:11,formatter:v=>v+'%'},splitLine:{lineStyle:{color:C.grid}},axisLine:{show:false}},
    yAxis:{type:'category',data:rows.map(r=>r.id+' '+r.name.slice(0,7)),axisLabel:{color:'#6b7280',fontSize:10.5},axisLine:{lineStyle:{color:'#e5e7eb'}},axisTick:{show:false}},
    series:[
      mk('平台披露', 'platAnn', C.plat, true),
      mk('模板理想化', 'ideal', C.ideal, false),
      mk('模板 VQ', 'tplAnn', C.vq, true)
    ]
  });
})();

// 2 模板净值
(function(){
  const ch = c('c2');
  const names = Object.keys(D.navTpl.series);
  const palette = ['#4b7bec','#e8622d','#12a05c','#7c5cf0','#eaa52b','#2aa7c9','#d94f8a','#6b8e23','#8c6d3f','#3b5bdb','#c0392b','#16a085'];
  ch.setOption({
    tooltip:{trigger:'axis',valueFormatter:v=>v===null?'—':Number(v).toFixed(2)+'x'},
    legend:{type:'scroll',top:0,left:0,right:0,textStyle:{color:'#6b7280',fontSize:10.5},itemWidth:14,itemHeight:8},
    grid:{left:46,right:16,top:52,bottom:22},
    xAxis:{type:'category',data:D.navTpl.dates,boundaryGap:false,...baseAx,splitLine:{show:false}},
    yAxis:{type:'log',axisLabel:{color:'#8a94a6',formatter:v=>v+'x'},splitLine:{lineStyle:{color:C.grid}},axisLine:{show:false},axisTick:{show:false}},
    series:names.map((n,i)=>({name:n.split('_')[0],type:'line',data:D.navTpl.series[n],showSymbol:false,connectNulls:false,
      lineStyle:{width:1.6,color:palette[i%palette.length]},itemStyle:{color:palette[i%palette.length]}}))
  });
})();

// 3 口径损耗
(function(){
  const rows = D.rows.filter(r=>r.loss!==null).sort((a,b)=>a.loss-b.loss);
  const ch = c('c3');
  ch.setOption({
    tooltip:{trigger:'axis',axisPointer:{type:'shadow'},formatter:p=>{const r=rows[p[0].dataIndex];return r.id+' '+r.name+'<br/>理想 '+pct(r.ideal)+' → VQ '+pct(r.tplAnn)+'<br/>损耗 '+pp(r.loss);}},
    grid:{left:118,right:52,top:8,bottom:24},
    xAxis:{type:'value',axisLabel:{color:'#9aa4b2',formatter:v=>v+'pp'},splitLine:{lineStyle:{color:C.grid}},axisLine:{show:false}},
    yAxis:{type:'category',data:rows.map(r=>r.id+' '+r.name.slice(0,6)),axisLabel:{color:'#6b7280',fontSize:10.5},axisLine:{lineStyle:{color:'#e5e7eb'}},axisTick:{show:false}},
    series:[{type:'bar',barWidth:12,data:rows.map(r=>({value:r.loss,itemStyle:{color:r.loss>=5?'#e8622d':(r.loss>=2?'#f0a184':'#9dc0f7'),borderRadius:[0,4,4,0]}})),
      label:{show:true,position:'right',fontSize:10,color:'#6b7280',formatter:p=>p.value.toFixed(1)+'pp'}}]
  });
})();

// 4 重放对账
(function(){
  const rows = D.repRows.slice().sort((a,b)=>b.plat-a.plat);
  const ch = c('c4');
  const mk = (name,key,color)=>({name,type:'bar',barWidth:14,barGap:'10%',
    itemStyle:{color,borderRadius:[3,3,0,0]},
    label:{show:true,position:'top',rotate:90,align:'left',verticalAlign:'middle',distance:4,fontSize:9.5,color:'#6b7280',formatter:p=>p.value.toFixed(1)+'%'},
    data:rows.map(r=>+(r[key]*100).toFixed(1))});
  ch.setOption({
    tooltip:{trigger:'axis',axisPointer:{type:'shadow'},valueFormatter:v=>v+'%'},
    legend:{top:0,right:0,textStyle:{color:'#6b7280',fontSize:11},itemWidth:12,itemHeight:8},
    grid:{left:50,right:20,top:44,bottom:28},
    xAxis:{type:'category',data:rows.map(r=>r.id),...baseAx,splitLine:{show:false}},
    yAxis:{type:'value',axisLabel:{color:'#8a94a6',formatter:v=>v+'%'},splitLine:{lineStyle:{color:C.grid}},axisLine:{show:false}},
    series:[mk('平台披露','plat',C.plat), mk('重放 VQ','rep',C.rep), mk('重放理想化','repI',C.repI)]
  });
})();

// 5 未成交
(function(){
  const ch = c('c5');
  const colors = ['#4b7bec','#9dc0f7','#f0a184','#e8622d','#cbd5e1'];
  ch.setOption({
    tooltip:{trigger:'axis',axisPointer:{type:'shadow'}},
    legend:{top:0,right:0,textStyle:{color:'#6b7280',fontSize:10.5},itemWidth:12,itemHeight:8},
    grid:{left:42,right:14,top:40,bottom:30},
    xAxis:{type:'category',data:D.unf.ids,...baseAx,splitLine:{show:false}},
    yAxis:{type:'value',axisLabel:{color:'#8a94a6'},splitLine:{lineStyle:{color:C.grid}},axisLine:{show:false}},
    series:D.unf.cats.map((cat,i)=>({name:cat,type:'bar',stack:'u',barWidth:16,
      itemStyle:{color:colors[i]},
      data:D.unf.data[cat], emphasis:{focus:'series'}}))
  });
})();

// 6 模板气泡
(function(){
  const ch = c('c6');
  const lows = D.rows.filter(r=>r.tplAnn*100<2).sort((a,b)=>a.tplAnn-b.tplAnn).map(r=>r.id);
  const off = {S08:[0,-13], S02:[0,13], S11:[0,0]};
  const pts = D.rows.map(r=>{
    const v=[+(r.tplAnn*100).toFixed(1), +(r.tplSh===null?0:r.tplSh).toFixed(2), r.id, r.name, r.tpl];
    const o = off[r.id] || (lows.indexOf(r.id)>=0 ? [0, (lows.indexOf(r.id)%2?14:-14)] : [0,0]);
    return v[0]<1 ? {value:v, label:{show:false}} : {value:v, label:{offset:o}};
  });
  ch.setOption({
    tooltip:{formatter:p=>{const d=p.value;return d[2]+' '+d[3]+' · '+d[4]+'<br/>模板 VQ 年化 '+d[0]+'%　夏普 '+d[1];}},
    grid:{left:52,right:22,top:26,bottom:40},
    xAxis:{type:'value',name:'模板 VQ 年化 %',nameTextStyle:{color:'#9aa4b2',fontSize:11},axisLabel:{color:'#8a94a6',formatter:v=>v+'%'},splitLine:{lineStyle:{color:C.grid}},axisLine:{show:false}},
    yAxis:{type:'value',name:'夏普',nameTextStyle:{color:'#9aa4b2',fontSize:11},axisLabel:{color:'#8a94a6'},splitLine:{lineStyle:{color:C.grid}},axisLine:{show:false}},
    series:[{type:'scatter',symbolSize:15,data:pts,
      itemStyle:{color:p=>p.value[1]>=1?'#4b7bec':(p.value[1]>=0.6?'#9dc0f7':'#f0a184')},
      label:{show:true,position:'right',distance:4,fontSize:9.5,color:'#6b7280',formatter:p=>p.value[2]},labelLayout:{moveOverlap:'shiftY'}}]
  });
})();

// 7 总表
(function(){
  const tb = document.querySelector('#tt tbody');
  tb.innerHTML = D.rows.map(r=>{
    const cur = r.platAnn===null?null:r.platAnn;
    return `<tr>
      <td><b>${r.id}</b></td><td>${r.name}</td><td>${r.tpl}</td>
      <td class="r" style="color:#b6501f">${pct(r.platAnn)}</td>
      <td class="r" style="color:#2b5fd9;font-weight:600">${pct(r.tplAnn)}</td>
      <td class="r">${pct(r.ideal)}</td>
      <td class="r">${r.loss===null?'—':r.loss.toFixed(1)}</td>
      <td class="r">${pct(r.tplMdd)}</td>
      <td class="r">${r.tplSh===null?'—':r.tplSh.toFixed(2)}</td>
      <td class="r">${r.rebY===null?'—':r.rebY.toFixed(1)}</td>
      <td class="r">${pct(r.replayAnn)}</td>
      <td class="r">${pct(r.replayAnnI)}</td>
      <td>${r.replayRange||'—'}</td>
    </tr>`;
  }).join('');
})();

// 8 重放表
(function(){
  const tb = document.querySelector('#tr tbody');
  const same = (r)=>{
    if(r.plat===null||r.rep===null) return '—';
    return Math.abs(r.diff)<=8 ? '同量级' : (r.diff>0?'重放高于平台':'重放低于平台');
  };
  tb.innerHTML = D.repRows.map(r=>{
    const d = r.diff;
    return `<tr>
      <td><b>${r.id}</b></td><td>${r.name}</td>
      <td style="font-size:11.5px;color:#8a94a6">${r.platRange.replace('~',' ~ ')}</td>
      <td style="font-size:11.5px;color:#8a94a6">${r.range.replace('~',' ~ ')}</td>
      <td class="r">${pct(r.plat)}</td>
      <td class="r" style="color:#5b3fd1;font-weight:600">${pct(r.rep)}</td>
      <td class="r">${pct(r.repI)}</td>
      <td class="r" style="color:${d>=0?'#e0403f':'#12a05c'}">${d>=0?'+':''}${d.toFixed(1)}pp</td>
      <td><span class="pill">${same(r)}</span></td>
    </tr>`;
  }).join('');
})();

window.addEventListener('resize',()=>['c1','c2','c3','c4','c5','c6'].forEach(id=>{const i=echarts.getInstanceByDom(document.getElementById(id));if(i)i.resize();}));
</script>
</body>
</html>"""

ext = (ROOT / "echarts.min.js").read_text(encoding="utf-8")
html = tpl.replace("__ECHARTS__", ext).replace("__PAYLOAD__", json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
out = ROOT / "VQ口径_12策略5模板_对账看板.html"
out.write_text(html, encoding="utf-8")
print("written", out.name, round(out.stat().st_size / 1024 / 1024, 2), "MB")
print("meta", meta)
