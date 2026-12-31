#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成四策略回测看板（自包含 ECharts 交互页面）"""
import json
import pandas as pd
import numpy as np
from pathlib import Path

ROOT = Path(__file__).parent
nav = pd.read_csv(ROOT / "四策略回测_净值曲线.csv", index_col=0, parse_dates=True)
metrics = pd.read_csv(ROOT / "四策略回测_指标汇总.csv", index_col=0)
annual = pd.read_csv(ROOT / "四策略回测_年度收益.csv", index_col=0)
annual.columns = [str(c) for c in annual.columns]

MAIN4 = ["XQuant全球轮动", "红利低波+纳指哑铃(8:2)", "四维轮动(月度再平衡)", "浙商多资产轮动"]
BENCH = ["基准:沪深300持有", "基准:纳指100持有", "基准:60/40股债"]
ALL = MAIN4 + BENCH

# 周频降采样
idx = list(range(0, len(nav), 5))
if idx[-1] != len(nav) - 1:
    idx.append(len(nav) - 1)
sub = nav.iloc[idx]
dates = [d.strftime("%Y-%m-%d") for d in sub.index]

series = {k: [round(float(v), 4) for v in sub[k].values] for k in ALL}

# 回撤序列
dd = {}
for k in ALL:
    s = nav[k] / nav[k].cummax() - 1
    dd[k] = [round(float(v) * 100, 2) for v in s.iloc[idx].values]

met = {}
for k in ALL:
    r = metrics.loc[k]
    met[k] = dict(cum=round(r["累计收益"] * 100, 1), cagr=round(r["年化收益"] * 100, 1),
                  vol=round(r["年化波动"] * 100, 1), mdd=round(r["最大回撤"] * 100, 1),
                  sharpe=round(r["夏普"], 2), calmar=round(r["Calmar"], 2),
                  rebal=int(r["调仓次数"]), turnover=round(r["年化换手率"], 2))

ann = {k: [round(float(v) * 100, 1) for v in annual.loc[k].values] for k in ALL}
years = list(annual.columns)

# 敏感性表
xq = pd.read_csv(ROOT / "四策略回测_XQuant参数网格.csv")
xq_top = xq.sort_values("夏普", ascending=False).head(5)
xq_bot = xq.sort_values("夏普").head(3)
dm = pd.read_csv(ROOT / "四策略回测_哑铃参数网格.csv")
fd = pd.read_csv(ROOT / "四策略回测_四维敏感性.csv")
zs = pd.read_csv(ROOT / "四策略回测_浙商敏感性.csv")

payload = dict(dates=dates, series=series, dd=dd, met=met, ann=ann, years=years,
               main4=MAIN4, bench=BENCH,
               xq_top=xq_top.round(3).to_dict("records"), xq_bot=xq_bot.round(3).to_dict("records"),
               dm=dm.round(3).to_dict("records"), fd=fd.round(3).to_dict("records"), zs=zs.round(3).to_dict("records"))

tpl = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>四策略回测看板 · 2019-2026</title>
<style>
  :root{--bg:#f5f6f8;--card:#fff;--ink:#1c2230;--sub:#6b7280;--line:#e6e8ee;
        --s1:#3b6fe0;--s2:#e0742b;--s3:#12977a;--s4:#8b58c9;--b1:#8b93a3;--b2:#c2c8d2;--b3:#9db8a8;
        --up:#d64545;--down:#17915f;}
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--ink);font-family:"Microsoft YaHei","PingFang SC",-apple-system,"Segoe UI",sans-serif;}
  .wrap{max-width:1240px;margin:0 auto;padding:28px 24px 60px;}
  header h1{font-size:26px;margin:0 0 6px;letter-spacing:.5px;}
  header p{margin:0;color:var(--sub);font-size:13px;line-height:1.7;}
  .badges{margin-top:12px;display:flex;flex-wrap:wrap;gap:8px;}
  .badge{background:#fff;border:1px solid var(--line);border-radius:20px;padding:4px 12px;font-size:12px;color:#444;}
  .grid{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-top:22px;}
  .card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px;box-shadow:0 1px 2px rgba(20,30,60,.04);}
  .card .t{font-size:13px;color:var(--sub);display:flex;align-items:center;gap:8px;}
  .dot{width:8px;height:8px;border-radius:50%;display:inline-block;}
  .card .v{font-size:28px;font-weight:700;margin:8px 0 2px;font-variant-numeric:tabular-nums;}
  .card .s{font-size:12px;color:var(--sub);line-height:1.9;}
  .card .s b{color:#333;font-weight:600;}
  .panel{background:#fff;border:1px solid var(--line);border-radius:12px;padding:6px 14px 10px;margin-top:16px;box-shadow:0 1px 2px rgba(20,30,60,.04);}
  .panel h3{font-size:15px;margin:12px 6px 0;font-weight:600;}
  .panel .note{font-size:12px;color:var(--sub);margin:4px 6px 0;line-height:1.7;}
  .chart{width:100%;height:380px;}
  .chart.tall{height:440px;}
  table{width:100%;border-collapse:collapse;font-size:13px;font-variant-numeric:tabular-nums;}
  th,td{padding:8px 10px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap;}
  th{color:var(--sub);font-weight:500;background:#fafbfc;}
  th:first-child,td:first-child{text-align:left;}
  tr:hover td{background:#fafbfd;}
  .red{color:var(--up)}.green{color:var(--down)}
  .twocol{display:grid;grid-template-columns:1fr 1fr;gap:16px;}
  .tag{font-size:11px;padding:2px 8px;border-radius:10px;background:#eef3ff;color:#3b6fe0;margin-left:6px;}
  h2.sec{font-size:17px;margin:30px 0 4px;padding-left:10px;border-left:4px solid var(--s1);}
  .foot{color:var(--sub);font-size:12px;line-height:1.9;margin-top:24px;}
  @media (max-width:900px){.grid{grid-template-columns:repeat(2,1fr)}.twocol{grid-template-columns:1fr}}
</style>
</head>
<body>
<div class="wrap">
<header>
  <h1>四策略回测看板</h1>
  <p>区间 2019-01-18 ~ 2026-12-30（7.95 年） · 腾讯前复权日线 · 收盘信号 / 次日收盘成交 · 单边成本 A股ETF万5、QDII千1 · 夏普按无风险 2%</p>
  <div class="badges">
    <span class="badge">数据：510300 / 510500 / 159915 / 513100 / 518880 / 512890 / 511010 / 511260</span>
    <span class="badge">无未来函数</span>
    <span class="badge">红涨绿跌</span>
  </div>
</header>

<div class="grid" id="cards"></div>

<h2 class="sec">净值与回撤</h2>
<div class="panel">
  <h3>累计净值（对数轴）</h3>
  <p class="note">灰线为基准：沪深300持有 / 纳指100持有 / 60-40股债。四策略按主口径：XQuant 20日周频切债、哑铃8:2月度、四维月度、浙商20日轮动。</p>
  <div id="navChart" class="chart tall"></div>
</div>
<div class="panel">
  <h3>回撤曲线（水下）</h3>
  <p class="note">四维轮动最大回撤仅 -6.3%，XQuant 与浙商都出现过 -22% 以上的回撤。</p>
  <div id="ddChart" class="chart"></div>
</div>

<h2 class="sec">收益结构</h2>
<div class="twocol">
  <div class="panel">
    <h3>年度收益（%）</h3>
    <p class="note">2019 年自 1 月 18 日起，非完整年度。2026 年四策略普遍钝化。</p>
    <div id="annChart" class="chart"></div>
  </div>
  <div class="panel">
    <h3>风险—收益散点</h3>
    <p class="note">横轴年化波动，纵轴年化收益，气泡大小=|最大回撤|。左上越优。</p>
    <div id="scatter" class="chart"></div>
  </div>
</div>

<h2 class="sec">指标总表</h2>
<div class="panel" style="padding:10px 14px 14px;">
  <table id="summary"><thead></thead><tbody></tbody></table>
</div>

<h2 class="sec">参数敏感性（反过拟合检验）</h2>
<div class="twocol">
  <div class="panel">
    <h3>XQuant：60 组参数网格 · 最好 5 组</h3>
    <p class="note">回看 5/10/20/40/60 日 × 日/周/月 × 收益÷波动 或 纯收益 × 是否切债。</p>
    <table id="xqtop"></table>
  </div>
  <div class="panel">
    <h3>XQuant：最差 3 组</h3>
    <p class="note">日频调仓的组全军覆没，说明"频率"是生死线，不是可调参数。</p>
    <table id="xqbot"></table>
  </div>
</div>
<div class="twocol">
  <div class="panel">
    <h3>哑铃：红利权重 × 再平衡方式</h3>
    <p class="note">8:2 月度是唯一能兼顾回撤与省成本的档位；季度明显变差。</p>
    <table id="dm"></table>
  </div>
  <div class="panel">
    <h3>四维 / 浙商：结构替换</h3>
    <p class="note">四维去掉债券年化升 6.7pp、回撤翻倍；浙商"轮动腿"换成固定红利低波反而更好。</p>
    <table id="fd"></table>
    <div style="height:10px"></div>
    <table id="zs"></table>
  </div>
</div>

<p class="foot">
说明：① 复利净值按日频换手扣成本，成本为估算，未含申赎费与冲击成本；② 三个策略的公开描述不含完整公式，此处为最合理还原，"四维轮动"与网传 10.84%/-6.01%/1.264 吻合，其余三个存在参数自由度；③ 2019-2026 含"纳指 +364%、黄金 +159%"的极端有利样本，历史收益不可线性外推；④ 513100 长期有 1%~3% 溢价与限购，实盘成交价可能高于回测。
</p>
</div>

<script>__ECHARTS__</script>
<script>
const D = __PAYLOAD__;
const COLOR = {"XQuant全球轮动":"#3b6fe0","红利低波+纳指哑铃(8:2)":"#e0742b","四维轮动(月度再平衡)":"#12977a","浙商多资产轮动":"#8b58c9",
  "基准:沪深300持有":"#8b93a3","基准:纳指100持有":"#c2c8d2","基准:60/40股债":"#9db8a8"};
const SHORT = {"XQuant全球轮动":"XQuant全球轮动","红利低波+纳指哑铃(8:2)":"红利低波+纳指哑铃 8:2","四维轮动(月度再平衡)":"四维轮动(月度)","浙商多资产轮动":"浙商多资产轮动",
  "基准:沪深300持有":"沪深300","基准:纳指100持有":"纳指100","基准:60/40股债":"60/40股债"};

// ---- 卡片 ----
const cards = D.main4.map(k => {
  const m = D.met[k];
  return `<div class="card" style="border-top:3px solid ${COLOR[k]}">
    <div class="t"><span class="dot" style="background:${COLOR[k]}"></span>${SHORT[k]}</div>
    <div class="v">${m.cagr}%<span style="font-size:13px;color:#6b7280;font-weight:400"> /年化</span></div>
    <div class="s">最大回撤 <b class="${m.mdd<0?'green':''}">${m.mdd}%</b> · 夏普 <b>${m.sharpe}</b><br>
    波动 ${m.vol}% · Calmar ${m.calmar} · 调仓 ${m.rebal} 次</div>
  </div>`;
}).join("");
document.getElementById("cards").innerHTML = cards;

// ---- 指标总表 ----
const cols = ["累计收益%","年化%","波动%","最大回撤%","夏普(2%)","Calmar","调仓次数","年化换手"];
const head = `<tr><th>策略</th>${cols.map(c=>`<th>${c}</th>`).join("")}</tr>`;
const body = Object.keys(D.met).map(k=>{
  const m = D.met[k];
  const cls = k.startsWith("基准") ? 'style="color:#6b7280"' : '';
  return `<tr ${cls}><td><span class="dot" style="background:${COLOR[k]};margin-right:6px"></span>${k}</td>
    <td class="${m.cum>=0?'red':'green'}">${m.cum}</td><td class="${m.cagr>=0?'red':'green'}">${m.cagr}</td>
    <td>${m.vol}</td><td class="green">${m.mdd}</td><td>${m.sharpe}</td><td>${m.calmar}</td><td>${m.rebal}</td><td>${m.turnover}</td></tr>`;
}).join("");
document.getElementById("summary").innerHTML = head + body;

// ---- 净值图 ----
const navSeries = Object.keys(D.series).map(k=>{
  const isBench = k.startsWith("基准");
  return {name:SHORT[k], type:"line", data:D.series[k], showSymbol:false, smooth:true,
    lineStyle:{width:isBench?1.2:2.2, color:COLOR[k], type:isBench?(k.includes("沪深")?"dashed":"dotted"):"solid"},
    itemStyle:{color:COLOR[k]}, emphasis:{focus:"series"}};
});
const c1 = echarts.init(document.getElementById("navChart"));
c1.setOption({
  tooltip:{trigger:"axis",axisPointer:{type:"cross"},valueFormatter:v=>Number(v).toFixed(3)},
  legend:{top:6,left:8,itemWidth:16,itemHeight:8,textStyle:{fontSize:12,color:"#4b5563"}},
  grid:{left:52,right:20,top:44,bottom:28},
  xAxis:{type:"category",data:D.dates,axisLabel:{color:"#9ca3af",formatter:v=>v.slice(0,7)},axisLine:{lineStyle:{color:"#e5e7eb"}},axisTick:{show:false}},
  yAxis:{type:"log",min:1,max:5,axisLabel:{color:"#9ca3af",formatter:v=>v+"x"},splitLine:{lineStyle:{color:"#f0f2f5"}}},
  series:navSeries
});

// ---- 回撤图 ----
const ddSeries = D.main4.map(k=>({name:SHORT[k],type:"line",data:D.dd[k],showSymbol:false,
  lineStyle:{width:1.6,color:COLOR[k]},itemStyle:{color:COLOR[k]},areaStyle:{opacity:0.07,color:COLOR[k]}}));
const c2 = echarts.init(document.getElementById("ddChart"));
c2.setOption({
  tooltip:{trigger:"axis",valueFormatter:v=>v+"%"},
  legend:{top:6,left:8,itemWidth:16,itemHeight:8,textStyle:{fontSize:12,color:"#4b5563"}},
  grid:{left:52,right:20,top:44,bottom:28},
  xAxis:{type:"category",data:D.dates,axisLabel:{color:"#9ca3af",formatter:v=>v.slice(0,7)},axisLine:{lineStyle:{color:"#e5e7eb"}},axisTick:{show:false}},
  yAxis:{type:"value",max:0,axisLabel:{color:"#9ca3af",formatter:v=>v+"%"},splitLine:{lineStyle:{color:"#f0f2f5"}}},
  series:ddSeries
});

// ---- 年度柱状 ----
const annSeries = D.main4.map(k=>({name:SHORT[k],type:"bar",data:D.ann[k],itemStyle:{color:COLOR[k],borderRadius:[3,3,0,0]},
  barMaxWidth:12, emphasis:{focus:"series"}}));
const c3 = echarts.init(document.getElementById("annChart"));
c3.setOption({
  tooltip:{trigger:"axis",axisPointer:{type:"shadow"},valueFormatter:v=>v+"%"},
  legend:{top:6,left:8,itemWidth:12,itemHeight:8,textStyle:{fontSize:12,color:"#4b5563"}},
  grid:{left:52,right:16,top:44,bottom:28},
  xAxis:{type:"category",data:D.years,axisLabel:{color:"#9ca3af"},axisLine:{lineStyle:{color:"#e5e7eb"}},axisTick:{show:false}},
  yAxis:{type:"value",axisLabel:{color:"#9ca3af",formatter:"{value}%"},splitLine:{lineStyle:{color:"#f0f2f5"}}},
  series:annSeries
});

// ---- 散点 ----
const scData = Object.keys(D.met).map(k=>{
  const m=D.met[k];
  return {name:SHORT[k], value:[m.vol, m.cagr, Math.abs(m.mdd)], itemStyle:{color:COLOR[k],opacity:.85}};
});
const c4 = echarts.init(document.getElementById("scatter"));
c4.setOption({
  tooltip:{formatter:p=>`${p.name}<br/>年化波动 ${p.value[0]}% ｜ 年化 ${p.value[1]}% ｜ |回撤| ${p.value[2]}%`},
  grid:{left:56,right:30,top:30,bottom:52},
  xAxis:{type:"value",name:"年化波动 %",nameLocation:"middle",nameGap:26,nameTextStyle:{color:"#9ca3af",fontWeight:"normal"},axisLabel:{color:"#9ca3af"},splitLine:{lineStyle:{color:"#f0f2f5"}}},
  yAxis:{type:"value",name:"年化收益 %",nameTextStyle:{color:"#9ca3af",fontWeight:"normal"},axisLabel:{color:"#9ca3af"},splitLine:{lineStyle:{color:"#f0f2f5"}}},
  series:[{type:"scatter",symbolSize:d=>Math.max(12,Math.abs(d[2])*0.9),data:scData,
    label:{show:true,position:"right",fontSize:11,color:"#374151",formatter:p=>p.name}}]
});

// ---- 小表 ----
function renderTable(id, rows, cols, pct){
  pct = pct || ["年化","回撤"];
  const head = `<tr>${cols.map(c=>`<th>${c}</th>`).join("")}</tr>`;
  const body = rows.map(r=>`<tr>${cols.map(c=>{
    let v=r[c];
    if(typeof v==="boolean"){ v = v?"是":"否"; }
    else if(typeof v==="number"){
      if(pct.includes(c)) v=(v*100).toFixed(1)+"%";
      else if(c==="红利权重") v=Math.round(v*10)+":"+Math.round((1-v)*10);
      else if(Number.isInteger(v)) v=v;
      else v=v.toFixed(2);
    }
    return `<td>${v}</td>`;}).join("")}</tr>`).join("");
  document.getElementById(id).innerHTML = head + body;
}
renderTable("xqtop", D.xq_top, ["lookback","调仓","指标","转负切债","年化","回撤","夏普"]);
renderTable("xqbot", D.xq_bot, ["lookback","调仓","指标","转负切债","年化","回撤","夏普"]);
renderTable("dm", D.dm.filter(r=>["M","Q","W","M阈值0.05"].includes(r["调仓"])), ["红利权重","调仓","年化","回撤","夏普"]);
renderTable("fd", D.fd, ["版本","年化","回撤","夏普"]);
renderTable("zs", D.zs, ["版本","年化","回撤","夏普"]);

window.addEventListener("resize", ()=>{[c1,c2,c3,c4].forEach(c=>c.resize());});
</script>
</body>
</html>
"""

echarts_js = (ROOT / "echarts.min.js").read_text(encoding="utf-8")
html = tpl.replace("__ECHARTS__", echarts_js).replace("__PAYLOAD__", json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
out = ROOT / "四策略回测看板.html"
out.write_text(html, encoding="utf-8")
print("written", out, len(html) // 1024, "KB")
