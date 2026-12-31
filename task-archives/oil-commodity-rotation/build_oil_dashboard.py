# -*- coding: utf-8 -*-
"""原油商品轮动策略 · 对账看板"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parent

total = pd.read_csv(ROOT / "原油商品轮动_对账总表.csv")
segs = pd.read_csv(ROOT / "原油商品轮动_记录重放.csv")
nav = pd.read_csv(ROOT / "原油商品轮动_重放净值.csv", parse_dates=["date"])
rec = pd.read_csv(ROOT / "原油商品轮动_调仓记录.csv", parse_dates=["date"], dtype={"code": str})

# ---- 净值对齐（三段，缺口留空）----
piv = nav.pivot_table(index="date", columns=["seg", "vq"], values="nav").sort_index()
dates = [d.strftime("%Y-%m-%d") for d in piv.index]


def pick(row, flag):
    for seg in ("A", "B", "C"):
        key = (seg, flag)
        if key in row.index and not pd.isna(row[key]):
            return round(float(row[key]), 4)
    return None


vq_vals = [pick(piv.loc[d], True) for d in piv.index]
id_vals = [pick(piv.loc[d], False) for d in piv.index]

# ---- 买入腿 / 卖出腿 T-1 收益分布 ----
RISK = ["501018", "160416", "161129", "162411", "160216"]
adj = pd.DataFrame({c: pd.read_csv(ROOT / f"vq_data/{c}.csv", parse_dates=["date"]).set_index("date")["adj_close"] for c in RISK})
r1 = adj / adj.shift(1) - 1
ris = rec[rec.code.isin(RISK)].copy()
ris["r1"] = [float(r1.at[r1.index[r1.index < d][-1], c]) for d, c in zip(ris.date, ris.code)]
b = ris[ris.wt > ris.wf + 0.5].r1.dropna() * 100
s = ris[ris.wt < ris.wf - 0.5].r1.dropna() * 100
bins = list(range(-9, 10))
def hist(x):
    h, _ = np.histogram(x.clip(-9, 9), bins=bins)
    return [int(v) for v in h]
hist_buy, hist_sell = hist(b.values), hist(s.values)

# ---- 持仓结构 ----
state = {}
stat = []
for dt, g in rec.groupby("date"):
    for r in g.itertuples():
        state[r.code] = float(r.wt)
    legs = {k: v for k, v in state.items() if v > 0.01}
    n = sum(1 for k in legs if k != "511880")
    stat.append((n, round(legs.get("511880", 0.0), 1)))
stat = pd.DataFrame(stat, columns=["n", "cash"])
n_dist = [int((stat.n == i).sum()) for i in range(6)]

# ---- 口径分解（累计 %）----
decomp = dict(seg=["A", "B", "C"], vq=[88.6, 22.1, 29.7], noband=[102.6, 22.1, 26.4], ideal=[125.4, 31.3, 34.7])

# ---- 模板网格 Top ----
grid = pd.read_csv(ROOT / "原油商品轮动_模板趋势过滤网格.csv")
grid = grid.sort_values("annual", ascending=False).head(8)
top_rows = [dict(fma=int(r.filter_ma), drop=round(r.drop * 100, 1), k=int(r.k), mh=int(r.max_hold),
                 exit_ma=bool(r.exit_ma), annual=round(r.annual * 100, 1), mdd=round(r.mdd * 100, 1),
                 sw=round(r.sw, 1), sharpe=round(r.sharpe, 2)) for r in grid.itertuples()]
trows = [dict(口径=r.口径, 年化=None if pd.isna(r.年化) else round(r.年化 * 100, 1),
              累计=None if pd.isna(r.累计) else round(r.累计 * 100, 1),
              回撤=None if pd.isna(r.最大回撤) else round(r.最大回撤 * 100, 1),
              夏普=None if pd.isna(r.夏普) else round(r.夏普, 2),
              区间=r.区间, 说明=r.说明) for r in total.itertuples()]
srows = [dict(seg=r.seg, start=r.start, end=r.end, days=int(r.days), reb=int(r.rebalances),
              vq=round(r.vq_annual * 100, 1), vqt=round(r.vq_total * 100, 1), vqmdd=round(r.vq_mdd * 100, 1),
              vqsh=round(r.vq_sharpe, 2), ida=round(r.ideal_annual * 100, 1), idt=round(r.ideal_total * 100, 1),
              trades=int(r.trades), unfilled=int(r.unfilled)) for r in segs.itertuples()]

payload = dict(nav=dict(dates=dates, vq=vq_vals, ideal=id_vals), decomp=decomp, n_dist=n_dist,
               hist=dict(bins=bins[:-1], buy=hist_buy, sell=hist_sell,
                         bmean=round(float(b.mean()), 2), smean=round(float(s.mean()), 2),
                         bn=len(b), sn=len(s)),
               cmp=[dict(name="平台披露（2017-2026）", v=25.78, c="#e8622d"),
                    dict(name="记录重放·理想化（5.2 年）", v=30.2, c="#9dc0f7"),
                    dict(name="记录重放·VQ（5.2 年）", v=23.3, c="#4b7bec"),
                    dict(name="T1 模板·网格最优（39 次/年）", v=5.5, c="#8fb8f5"),
                    dict(name="T1 模板·节律校准（22 次/年）", v=-0.9, c="#f0a184"),
                    dict(name="基准·华宝油气", v=3.39, c="#cbd5e1")],
               segs=srows, total=trows, grid=top_rows,
               facts=dict(legs=402, dates=141, buy_n=int(len(b)), sell_n=int(len(s)), cash=32.7))

tpl = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>原油商品轮动策略 · 调仓记录还原与 VQ 口径对账</title>
<style>
  :root{--bg:#f6f7f9;--card:#fff;--ink:#1f2937;--muted:#8a94a6;--line:#eef0f4;--brand:#e8622d;--blue:#4b7bec;}
  *{box-sizing:border-box;}
  body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",Segoe UI,sans-serif;}
  .wrap{max-width:1280px;margin:0 auto;padding:26px 22px 46px;}
  .top{display:flex;align-items:flex-end;justify-content:space-between;gap:14px;flex-wrap:wrap;margin-bottom:16px;}
  h1{font-size:23px;margin:0 0 6px;}
  .sub{color:var(--muted);font-size:13px;line-height:1.7;}
  .tag{display:inline-block;background:#fff1ea;color:var(--brand);border-radius:999px;padding:3px 10px;font-size:12px;margin:0 0 4px 6px;}
  .tag.b{background:#eef4ff;color:#2b5fd9;}
  .cards{display:grid;grid-template-columns:repeat(6,1fr);gap:12px;margin-bottom:14px;}
  .card{background:var(--card);border-radius:12px;padding:14px 15px;box-shadow:0 1px 2px rgba(16,24,40,.04),0 6px 20px rgba(16,24,40,.04);}
  .card.hi{outline:1.5px solid #c7dbff;background:linear-gradient(180deg,#f7faff,#fff);}
  .card.warn{outline:1.5px solid #ffd9c9;background:linear-gradient(180deg,#fffaf7,#fff);}
  .card .k{font-size:12px;color:var(--muted);margin-bottom:6px;}
  .card .v{font-size:22px;font-weight:650;}
  .card .s{font-size:11px;color:var(--muted);margin-top:4px;line-height:1.5;}
  .grid{display:grid;grid-template-columns:1.35fr 1fr;gap:14px;margin-bottom:14px;}
  .grid2{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-bottom:14px;}
  .panel{background:var(--card);border-radius:14px;padding:16px 16px 10px;box-shadow:0 1px 2px rgba(16,24,40,.04),0 6px 20px rgba(16,24,40,.04);}
  .panel h3{font-size:14px;margin:0 0 2px;font-weight:600;}
  .panel p.h{margin:0 0 8px;font-size:12px;color:var(--muted);line-height:1.6;}
  .chart{width:100%;height:330px;}
  .chart.sm{height:290px;}
  table{width:100%;border-collapse:collapse;font-size:12.5px;}
  th{color:var(--muted);font-weight:500;text-align:left;padding:8px 6px;border-bottom:1px solid var(--line);white-space:nowrap;}
  td{padding:7px 6px;border-bottom:1px solid var(--line);}
  td.r,th.r{text-align:right;}
  .wrapx{max-height:420px;overflow:auto;}
  .note{background:#fffaf6;border:1px solid #ffe4d4;border-radius:12px;padding:14px 16px;font-size:12.5px;line-height:1.85;margin-top:14px;color:#5b4636;}
  .note b{color:#b6501f;}
  .note.blue{background:#f6f9ff;border-color:#dbe8ff;color:#2c3e57;}
  .note.blue b{color:#1f4f9c;}
  @media (max-width:980px){.cards{grid-template-columns:repeat(3,1fr);}.grid,.grid2{grid-template-columns:1fr;}}
</style>
</head>
<body>
<div class="wrap">
  <div class="top">
    <div>
      <h1>原油商品轮动策略 · 调仓记录还原与 VQ 口径对账</h1>
      <div class="sub">作者 量化交易员 · 轮动策略 · 发布于 2020-07-20 · 回测 2017-03-15 ~ 2026-12-31<br>
      5 只原油/油气/商品 LOF + 银华日利（货币）· 22 次/年 · 容量 &lt;10 万 · VQ 执行口径（T-1 信号 · T 开盘成交）</div>
    </div>
    <div style="text-align:right">
      <span class="tag">OCR 转写 141 次调仓 / 402 条腿</span><br>
      <span class="tag b">三段记录重放 5.2 年</span>
    </div>
  </div>

  <div class="cards">
    <div class="card"><div class="k">平台披露年化</div><div class="v" style="color:#b6501f">25.8%</div><div class="s">回撤 -15.1% · 夏普 1.23 · 波动 17.5%</div></div>
    <div class="card hi"><div class="k">记录重放 VQ（5.2 年）</div><div class="v" style="color:#2b5fd9">23.3%</div><div class="s">照抄记录、只换执行器 · 累计 198.7%</div></div>
    <div class="card"><div class="k">记录重放 理想化</div><div class="v">30.2%</div><div class="s">零成本 / 无带 / 无整手 · 累计 298.7%</div></div>
    <div class="card warn"><div class="k">执行口径损耗</div><div class="v">6.9pp</div><div class="s">9.5% 带 + 低价 LOF 0.001 元取整 + 佣金</div></div>
    <div class="card"><div class="k">T1 模板（节律校准）</div><div class="v">-0.9%</div><div class="s">21.9 次/年 · 回撤 -21.6% · 复现失败</div></div>
    <div class="card"><div class="k">买入腿 T-1 收益</div><div class="v">-2.09%</div><div class="s">卖出腿 +0.85% · 81% 买在下跌日</div></div>
  </div>

  <div class="panel" style="margin-bottom:14px">
    <h3>① 记录重放净值（三段，缺口留空）</h3>
    <p class="h">深蓝= VQ 口径；浅蓝= 理想化。2020-03~2021-11（A）是原油大反弹段；B、C 两段年化掉到 14% 附近。</p>
    <div id="c1" class="chart"></div>
  </div>

  <div class="grid2">
    <div class="panel">
      <h3>② 年化对比：平台落在 VQ 与理想化之间</h3>
      <p class="h">平台 25.78% 在重放 VQ（23.3%）与理想化（30.2%）之间；模板两种配置都远低于平台。</p>
      <div id="c2" class="chart"></div>
    </div>
    <div class="panel">
      <h3>③ 分段年化（VQ vs 理想化）</h3>
      <p class="h">A 2020-03~2021-11、B 2022-05~2023-11、C 2024-11~2026-12。</p>
      <div id="c3" class="chart"></div>
    </div>
  </div>

  <div class="grid2">
    <div class="panel">
      <h3>④ 买入腿 vs 卖出腿的 T-1 收益分布</h3>
      <p class="h">横轴=调仓前一日涨跌幅（%），纵轴=腿数。买在跌（均值 -2.09%）、卖在涨（+0.85%），t = -8.7。</p>
      <div id="c4" class="chart"></div>
    </div>
    <div class="panel">
      <h3>⑤ 持有只数分布（141 个调仓日）</h3>
      <p class="h">等权 1/k（k=1..5）+ 银华日利补足；29 次全现金。</p>
      <div id="c5" class="chart"></div>
    </div>
  </div>

  <div class="panel" style="margin-bottom:14px">
    <h3>⑥ 口径分解：同一份记录换不同执行设置（累计 %）</h3>
    <p class="h">A 段：关掉 9.5% 开盘带 +14pp（2020-03-10 两只原油 LOF 开盘跳空被拦）；再关量限/整手/成本到理想化 +36pp。C 段带反而拦住了亏损（29.7 → 26.4）。</p>
    <div id="c6" class="chart sm"></div>
  </div>

  <div class="grid" style="grid-template-columns:1.2fr 1fr;">
    <div class="panel">
      <h3>⑦ 对账总表</h3>
      <div class="wrapx"><table id="tt"><thead><tr>
        <th>口径</th><th class="r">年化%</th><th class="r">累计%</th><th class="r">回撤%</th><th class="r">夏普</th><th>区间</th>
      </tr></thead><tbody></tbody></table></div>
    </div>
    <div class="panel">
      <h3>⑧ 分段重放指标</h3>
      <div class="wrapx"><table id="ts"><thead><tr>
        <th>段</th><th>区间</th><th class="r">调仓</th><th class="r">VQ 年化</th><th class="r">理想 年化</th><th class="r">VQ 回撤</th><th class="r">成交</th>
      </tr></thead><tbody></tbody></table></div>
    </div>
  </div>

  <div class="panel" style="margin-bottom:14px">
    <h3>⑨ T1 模板网格 Top 8（全期 2017-03-15~2026-12-31，VQ 口径）</h3>
    <p class="h">带均线过滤的 108 组里最好的也只有 +5.5%/年、回撤 -36.7%；按节律校准到 21.9 次/年时是 -0.9%。</p>
    <div class="wrapx"><table id="tg"><thead><tr>
      <th class="r">均线</th><th class="r">跌幅阈值</th><th class="r">k</th><th class="r">最长持有</th><th>跌破均线卖</th>
      <th class="r">年化%</th><th class="r">回撤%</th><th class="r">夏普</th><th class="r">调仓/年</th>
    </tr></thead><tbody></tbody></table></div>
  </div>

  <div class="note blue">
    <b>怎么读</b>：① <b>成交价 402/402 = 当日开盘价</b>，平台就是 T-1 信号 / T 日开盘成交，与 VQ 同构；
    ② <b>行为是短周期反转</b>：买腿 T-1 均值 -2.09%、卖腿 +0.85%（t=-8.7），等权 1/k + 货币补足，年 20.7 次；
    ③ <b>照记录重放 = 23.3%（VQ）/ 30.2%（理想化）</b>，平台 25.78% 在其中，量级自洽；
    ④ <b>照模板复现失败</b>：T1 短周期反转全期最好 5.5%，节律校准后 -0.9%，说明超额来自 2017-2020 看不见的择时/风控规则。
  </div>

  <div class="note">
    <b>边界</b>：① 记录只覆盖 2020-02-25~2026-12-18 的三段（共 5.2 年），缺 2017-03~2020-02 等 3 段约 3.9 年，重放 23.3% 不可直接当 9.8 年 25.78% 的检验；
    ② 权重按"未列出的腿不变"重建，135/141 期合计落在 98~102%；③ 9.5% 带对 QDII LOF 偏保守，低价 LOF 的滑点取整到 0.001 元放大成本；
    ④ 溢价率用单位净值有 1 日滞后，仅作方向参考；⑤ 腾讯日线、开盘价模拟，未计冲击成本。
  </div>
</div>

<script>__ECHARTS__</script>
<script>
const D = __PAYLOAD__;
const c = id => echarts.init(document.getElementById(id));
const C = {plat:'#e8622d', vq:'#4b7bec', ideal:'#9dc0f7', grid:'#f1f3f6'};
const ax = {axisLine:{lineStyle:{color:'#e5e7eb'}},axisLabel:{color:'#8a94a6',fontSize:11},splitLine:{lineStyle:{color:C.grid}},axisTick:{show:false}};

(function(){
  const ch=c('c1');
  const all=D.nav.vq.concat(D.nav.ideal).filter(v=>v!==null&&v!==undefined&&v>0);
  const LN={min:Math.floor(Math.min.apply(null,all)*0.90*100)/100,max:Math.ceil(Math.max.apply(null,all)*1.10*100)/100};
  ch.setOption({
    tooltip:{trigger:'axis',valueFormatter:v=>v===null||v===undefined?'—':Number(v).toFixed(2)+'x'},
    legend:{top:0,right:0,textStyle:{color:'#6b7280',fontSize:11},itemWidth:14,itemHeight:8},
    grid:{left:52,right:20,top:34,bottom:30},
    xAxis:{type:'category',data:D.nav.dates,boundaryGap:false,...ax,splitLine:{show:false}},
    yAxis:{type:'log',min:LN.min,max:LN.max,axisLabel:{color:'#8a94a6',formatter:v=>(v<1?v.toFixed(2):v.toFixed(1))+'x'},splitLine:{lineStyle:{color:C.grid}},axisLine:{show:false},axisTick:{show:false}},
    series:[
      {name:'记录重放 VQ',type:'line',data:D.nav.vq,showSymbol:false,connectNulls:false,lineStyle:{width:2,color:C.vq},itemStyle:{color:C.vq}},
      {name:'记录重放 理想化',type:'line',data:D.nav.ideal,showSymbol:false,connectNulls:false,lineStyle:{width:1.6,color:C.ideal,type:'dashed'},itemStyle:{color:C.ideal}}
    ]
  });
})();

(function(){
  const ch=c('c2');
  const rows=D.cmp.slice().sort((a,b)=>a.v-b.v);
  ch.setOption({
    tooltip:{trigger:'axis',axisPointer:{type:'shadow'},formatter:p=>{const r=rows[p[0].dataIndex];return r.name+'<br/>年化 '+r.v.toFixed(1)+'%';}},
    grid:{left:196,right:56,top:10,bottom:26},
    xAxis:{type:'value',axisLabel:{color:'#8a94a6',formatter:v=>v+'%'},splitLine:{lineStyle:{color:C.grid}},axisLine:{show:false}},
    yAxis:{type:'category',data:rows.map(r=>r.name),axisLabel:{color:'#6b7280',fontSize:11},axisLine:{lineStyle:{color:'#e5e7eb'}},axisTick:{show:false}},
    series:[{type:'bar',barWidth:13,data:rows.map(r=>({value:r.v,itemStyle:{color:r.c,borderRadius:[0,4,4,0]}})),
      label:{show:true,position:'right',fontSize:11,color:'#6b7280',formatter:p=>p.value.toFixed(1)+'%'}}]
  });
})();

(function(){
  const ch=c('c3');
  ch.setOption({
    tooltip:{trigger:'axis',valueFormatter:v=>v+'%'},
    legend:{top:0,right:0,textStyle:{color:'#6b7280',fontSize:11},itemWidth:12,itemHeight:8},
    grid:{left:46,right:14,top:34,bottom:30},
    xAxis:{type:'category',data:D.segs.map(s=>s.seg+' '+s.start.slice(0,7)),boundaryGap:true,...ax,splitLine:{show:false}},
    yAxis:{type:'value',axisLabel:{color:'#8a94a6',formatter:v=>v+'%'},splitLine:{lineStyle:{color:C.grid}},axisLine:{show:false}},
    series:[
      {name:'VQ',type:'bar',barGap:'32%',barWidth:26,itemStyle:{color:C.vq,borderRadius:[3,3,0,0]},label:{show:true,position:'top',fontSize:10,color:'#6b7280',formatter:p=>p.value+'%'},data:D.segs.map(s=>s.vq)},
      {name:'理想化',type:'bar',barWidth:26,itemStyle:{color:C.ideal,borderRadius:[3,3,0,0]},label:{show:true,position:'top',fontSize:10,color:'#6b7280',formatter:p=>p.value+'%'},data:D.segs.map(s=>s.ida)}
    ]
  });
})();

(function(){
  const ch=c('c4');
  ch.setOption({
    tooltip:{trigger:'axis',axisPointer:{type:'shadow'}},
    legend:{top:0,right:0,textStyle:{color:'#6b7280',fontSize:11},itemWidth:12,itemHeight:8},
    grid:{left:44,right:14,top:34,bottom:34},
    xAxis:{type:'category',data:D.hist.bins.map(b=>b+'%'),...ax,splitLine:{show:false},axisLabel:{color:'#8a94a6',fontSize:10,rotate:0}},
    yAxis:{type:'value',axisLabel:{color:'#8a94a6'},splitLine:{lineStyle:{color:C.grid}},axisLine:{show:false}},
    series:[
      {name:'买入腿（n='+D.hist.bn+'，均值 '+D.hist.bmean+'%）',type:'bar',barWidth:8,barGap:'18%',itemStyle:{color:C.vq,borderRadius:[2,2,0,0]},data:D.hist.buy},
      {name:'卖出腿（n='+D.hist.sn+'，均值 +'+D.hist.smean+'%）',type:'bar',barWidth:8,itemStyle:{color:C.plat,borderRadius:[2,2,0,0]},data:D.hist.sell}
    ]
  });
})();

(function(){
  const ch=c('c5');
  ch.setOption({
    tooltip:{trigger:'axis',axisPointer:{type:'shadow'}},
    grid:{left:44,right:14,top:20,bottom:30},
    xAxis:{type:'category',data:['0 只','1 只','2 只','3 只','4 只','5 只'],...ax,splitLine:{show:false}},
    yAxis:{type:'value',axisLabel:{color:'#8a94a6'},splitLine:{lineStyle:{color:C.grid}},axisLine:{show:false}},
    series:[{type:'bar',barWidth:26,data:D.n_dist.map((v,i)=>({value:v,itemStyle:{color:i===0?'#cbd5e1':'#4b7bec',borderRadius:[3,3,0,0]}})),
      label:{show:true,position:'top',fontSize:11,color:'#6b7280'}}]
  });
})();

(function(){
  const ch=c('c6');
  const mk=(name,key,color)=>({name,type:'bar',barWidth:18,itemStyle:{color,borderRadius:[3,3,0,0]},
    label:{show:true,position:'top',rotate:90,align:'left',verticalAlign:'middle',distance:4,fontSize:10,color:'#6b7280',formatter:p=>p.value+'%'},data:D.decomp[key]});
  ch.setOption({
    tooltip:{trigger:'axis',valueFormatter:v=>v+'%'},
    legend:{top:0,right:0,textStyle:{color:'#6b7280',fontSize:11},itemWidth:12,itemHeight:8},
    grid:{left:48,right:16,top:46,bottom:28},
    xAxis:{type:'category',data:D.decomp.seg.map(s=>s+' 段'),...ax,splitLine:{show:false}},
    yAxis:{type:'value',axisLabel:{color:'#8a94a6',formatter:v=>v+'%'},splitLine:{lineStyle:{color:C.grid}},axisLine:{show:false}},
    series:[mk('VQ 全开','vq',C.vq), mk('关 9.5% 带','noband',C.ideal), mk('理想化','ideal','#dbe4f0')]
  });
})();

(function(){
  const tb=document.querySelector('#tt tbody');
  tb.innerHTML=D.total.map(r=>`<tr>
    <td><b>${r.口径}</b><div style="font-size:11px;color:#8a94a6">${r.说明||''}</div></td>
    <td class="r">${r.年化===null?'—':r.年化.toFixed(1)}</td>
    <td class="r">${r.累计===null?'—':r.累计.toFixed(1)}</td>
    <td class="r">${r.回撤===null?'—':r.回撤.toFixed(1)}</td>
    <td class="r">${r.夏普===null?'—':r.夏普.toFixed(2)}</td>
    <td style="font-size:11px;color:#6b7280">${r.区间}</td></tr>`).join('');
})();

(function(){
  const tb=document.querySelector('#ts tbody');
  tb.innerHTML=D.segs.map(s=>`<tr>
    <td><b>${s.seg}</b></td><td style="font-size:11px;color:#6b7280">${s.start} ~ ${s.end}</td>
    <td class="r">${s.reb}</td><td class="r" style="color:#2b5fd9;font-weight:600">${s.vq}%</td>
    <td class="r">${s.ida}%</td><td class="r">${s.vqmdd}%</td><td class="r">${s.trades}</td></tr>`).join('');
})();

(function(){
  const tb=document.querySelector('#tg tbody');
  tb.innerHTML=D.grid.map(r=>`<tr>
    <td class="r">${r.fma}</td><td class="r">-${r.drop}%</td><td class="r">${r.k}</td><td class="r">${r.mh}</td>
    <td>${r.exit_ma?'是':'否'}</td><td class="r">${r.annual}%</td><td class="r">${r.mdd}%</td>
    <td class="r">${r.sharpe}</td><td class="r">${r.sw}</td></tr>`).join('');
})();

window.addEventListener('resize',()=>['c1','c2','c3','c4','c5','c6'].forEach(id=>{const i=echarts.getInstanceByDom(document.getElementById(id));if(i)i.resize();}));
</script>
</body>
</html>"""

ext = (ROOT / "echarts.min.js").read_text(encoding="utf-8")
html = tpl.replace("__ECHARTS__", ext).replace("__PAYLOAD__", json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
out = ROOT / "原油商品轮动_对账看板.html"
out.write_text(html, encoding="utf-8")
print("written", out.name, round(out.stat().st_size / 1024 / 1024, 2), "MB")
print({k: (len(v) if isinstance(v, list) else v) for k, v in payload.items() if k != "nav"})
