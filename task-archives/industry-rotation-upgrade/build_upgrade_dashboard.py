# -*- coding: utf-8 -*-
"""行业轮动（高收益）改造回测 · 交互看板"""
import json
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).parent
D = json.loads((ROOT / "改造回测_结果.json").read_text(encoding="utf-8"))
nav = pd.read_csv(ROOT / "改造回测_净值.csv", parse_dates=["date"]).set_index("date")
grid = pd.read_csv(ROOT / "改造回测_参数网格.csv")

dates = [d.strftime("%Y-%m-%d") for d in nav.index]
step = 3
idx = list(range(0, len(dates), step))
if idx[-1] != len(dates) - 1:
    idx.append(len(dates) - 1)
navsub = {c: [round(float(v), 4) for v in nav[c].values[idx]] for c in nav.columns}
dsub = [dates[i] for i in idx]

rep = {r["name"]: r for r in D["replay"]}
sens = {r["情形"]: r for r in D["sens"]}

# 年化对比
cmp_rows = [
    dict(name="平台发布口径", v=31.5, c="#e8622d"),
    dict(name="事实层重放（复权+计息+成本）", v=rep["口径③：加单边成本 0.08%"]["cagr"], c="#f0a184"),
    dict(name="规则峰值组（K=1/止盈2%）", v=23.5, c="#f0a184"),
    dict(name="改造版 K=1", v=sens["改造版 K=1（单押一只）"]["年化"], c="#8fb8f5"),
    dict(name="★ 改造版（K=2/止盈3%/30日）", v=D["best"]["ALL_cagr"], c="#4b7bec"),
    dict(name="改造版 + 次日收盘执行", v=sens["改造版：执行滞后1日(次日收盘)"]["年化"], c="#8fb8f5"),
    dict(name="沪深300 基准", v=-3.0, c="#cbd5e1"),
]

# 执行时点
exe = dict(
    labels=["T日开盘（平台口径）", "T日收盘", "次日开盘", "次日收盘"],
    replay=[rep["口径③：加单边成本 0.08%"]["cagr"], rep["执行改为：当日收盘"]["cagr"],
            rep["执行改为：次日开盘"]["cagr"], rep["执行改为：次日收盘"]["cagr"]],
    upgrade=[D["best"]["ALL_cagr"], sens["改造版：执行改当日收盘"]["年化"],
             sens["改造版：执行滞后1日(次日开盘)"]["年化"], sens["改造版：执行滞后1日(次日收盘)"]["年化"]],
)

yearly = D["yearly"]
years = list(yearly.keys())
yr_rows = dict(
    late=[yearly[y].get("记录重放_T开盘", 0) for y in years],
    upg=[yearly[y].get("改造版", 0) for y in years],
    peak=[yearly[y].get("规则峰值组", 0) for y in years],
    hs=[yearly[y].get("沪深300", 0) for y in years],
)

pts = [[round(r.IS_cagr * 100, 1), round(r.OOS_cagr * 100, 1), round(r.ALL_sharpe, 2), f"{r.entry}|{r.market}|{r.exit}|k{r.k}|mh{r.mh}"]
       for r in grid.itertuples()]
top12 = grid.sort_values("IS_sharpe", ascending=False).head(12)
top_rows = [dict(entry=int(r.entry), market=r.market, exit=r.exit, k=int(r.k), mh=int(r.mh),
                 is_=round(r.IS_cagr * 100, 1), oos=round(r.OOS_cagr * 100, 1),
                 isdd=round(r.IS_mdd * 100, 1), allsh=round(r.ALL_sharpe, 2),
                 trips=int(r.trips), win=round(r.win * 100, 1)) for r in top12.itertuples()]

payload = dict(
    nav=dict(dates=dsub, **navsub),
    cmp_rows=cmp_rows, exe=exe,
    years=years, yr=yr_rows,
    scatter=pts, top_rows=top_rows,
    sens=D["sens"], by_etf=D["by_etf"][:12],
    best=D["best"], peak=D["peak"], sel=D["selection"], replay=D["replay"],
    monthly_win=D["monthly_win"], exposure_u=D["exposure_u"],
)

tpl = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>行业轮动（高收益）· 改造回测</title>
<style>
  :root{--bg:#f6f7f9;--card:#fff;--ink:#1f2937;--muted:#8a94a6;--line:#eef0f4;--up:#e0403f;--down:#12a05c;--brand:#e8622d;--blue:#4b7bec;}
  *{box-sizing:border-box;}
  body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",Segoe UI,sans-serif;}
  .wrap{max-width:1240px;margin:0 auto;padding:28px 24px 48px;}
  .top{display:flex;align-items:flex-end;justify-content:space-between;gap:16px;flex-wrap:wrap;margin-bottom:18px;}
  h1{font-size:24px;margin:0 0 6px;letter-spacing:.2px;}
  .sub{color:var(--muted);font-size:13px;line-height:1.7;}
  .tag{display:inline-block;background:#fff1ea;color:var(--brand);border-radius:999px;padding:3px 10px;font-size:12px;margin-right:6px;}
  .cards{display:grid;grid-template-columns:repeat(6,1fr);gap:12px;margin-bottom:14px;}
  .card{background:var(--card);border-radius:12px;padding:14px 16px;box-shadow:0 1px 2px rgba(16,24,40,.04),0 6px 20px rgba(16,24,40,.04);}
  .card.hi{outline:1.5px solid #c7dbff;background:linear-gradient(180deg,#f7faff,#fff);}
  .card .k{font-size:12px;color:var(--muted);margin-bottom:6px;}
  .card .v{font-size:22px;font-weight:650;letter-spacing:.2px;}
  .card .s{font-size:11px;color:var(--muted);margin-top:4px;}
  .pos{color:var(--up);} .neg{color:var(--down);}
  .grid{display:grid;grid-template-columns:1.5fr 1fr;gap:14px;margin-bottom:14px;}
  .grid3{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-bottom:14px;}
  .panel{background:var(--card);border-radius:14px;padding:16px 16px 10px;box-shadow:0 1px 2px rgba(16,24,40,.04),0 6px 20px rgba(16,24,40,.04);}
  .panel h3{font-size:14px;margin:0 0 2px;font-weight:600;}
  .panel p.h{margin:0 0 8px;font-size:12px;color:var(--muted);}
  .chart{width:100%;height:330px;}
  .chart.sm{height:300px;}
  table{width:100%;border-collapse:collapse;font-size:12.5px;}
  th{color:var(--muted);font-weight:500;text-align:left;padding:8px 6px;border-bottom:1px solid var(--line);}
  td{padding:7px 6px;border-bottom:1px solid var(--line);}
  td.r,th.r{text-align:right;}
  tr.star td{background:#f5f9ff;font-weight:600;}
  .wrapx{max-height:470px;overflow:auto;}
  .note{background:#fffaf6;border:1px solid #ffe4d4;border-radius:12px;padding:14px 16px;font-size:12.5px;line-height:1.8;margin-top:14px;color:#5b4636;}
  .note b{color:#b6501f;}
  .note.blue{background:#f6f9ff;border-color:#dbe8ff;color:#2c3e57;}
  .note.blue b{color:#1f4f9c;}
  @media (max-width:900px){.cards{grid-template-columns:repeat(3,1fr);}.grid,.grid3{grid-template-columns:1fr;}}
</style>
</head>
<body>
<div class="wrap">
  <div class="top">
    <div>
      <h1>行业轮动（高收益）· 改造回测</h1>
      <div class="sub">荣港 ETF组合宝 · 作者 重庆松哥门面 · 2021-12-14 ~ 2026-12-30（5.05 年）· 21 只行业 ETF + 货币<br>
      口径：信号用 T-1 收盘、T 日开盘成交；单边成本 0.08%；现金按 1.5%/年计息</div>
    </div>
    <div>
      <span class="tag">池内 RSI24 最低 = 平台选股 41/43</span><span class="tag">252 组参数网格</span><span class="tag">样本内 2022-01~2024-12</span>
    </div>
  </div>

  <div class="cards">
    <div class="card"><div class="k">平台发布口径</div><div class="v">31.5%</div><div class="s">回撤 -9.1% · 夏普 1.65</div></div>
    <div class="card"><div class="k">事实层记录重放</div><div class="v">31.3%</div><div class="s">复权+计息+成本 · 段末回撤 -4.4%</div></div>
    <div class="card"><div class="k">规则峰值组（K=1）</div><div class="v pos">23.5%</div><div class="s">回撤 -20.5% · 单笔均值 +3.3%</div></div>
    <div class="card hi"><div class="k">★ 改造版（K=2）</div><div class="v" style="color:#2b5fd9">12.6%</div><div class="s">回撤 -11.1% · 夏普 1.10</div></div>
    <div class="card"><div class="k">样本内 / 样本外</div><div class="v">11.3% / 14.7%</div><div class="s">样本外 2025-01 ~ 2026-12</div></div>
    <div class="card"><div class="k">交易结构</div><div class="v">46 笔</div><div class="s">胜率 91.3% · 月胜率 85% · 均持 8.6 日</div></div>
  </div>

  <div class="grid">
    <div class="panel">
      <h3>净值（对数轴）</h3>
      <p class="h">记录重放 = 平台 78 次调仓按复权开盘价重算；改造版 = 规则化后的稳健版本；样本末 记录重放 3.94x / 改造版 1.82x / 沪深300 0.86x</p>
      <div id="c1" class="chart"></div>
    </div>
    <div class="panel">
      <h3>年化收益：从 31.5% 到 12.6% 的每一段</h3>
      <p class="h">口径 → 规则近似 → 风控改造 → 执行时点，每一步都在掉收益、换确定性</p>
      <div id="c2" class="chart"></div>
    </div>
  </div>

  <div class="grid3">
    <div class="panel">
      <h3>执行时点：同一套信号，换个成交价就掉一半</h3>
      <p class="h">事实层重放（橙）与改造版（蓝）在四种成交时点下的年化；记录重放的"次日收盘"从 31.3% 掉到 10.3%</p>
      <div id="c3" class="chart sm"></div>
    </div>
    <div class="panel">
      <h3>年度收益</h3>
      <p class="h">2021 为 12/14 起算的名义年份；改造版每年为正，但 2024 的高收益（+23.1%）明显低于记录重放（+75.9%）</p>
      <div id="c4" class="chart sm"></div>
    </div>
  </div>

  <div class="grid3">
    <div class="panel">
      <h3>252 组参数：样本内 vs 样本外年化</h3>
      <p class="h">点越贴近对角线越不过拟合；秩相关 0.699，整体方向一致但同一族参数里优劣切换仍明显</p>
      <div id="c5" class="chart sm"></div>
    </div>
    <div class="panel">
      <h3>改造版：分标的收益贡献（45 笔行业交易）</h3>
      <p class="h">钢铁 5 笔 +24.3%、通信 4 笔 +20.2%、光伏 5 笔 +18.4%，来源分散于 13 只 ETF</p>
      <div id="c6" class="chart sm"></div>
    </div>
  </div>

  <div class="grid" style="grid-template-columns:1.15fr 1fr;">
    <div class="panel">
      <h3>敏感性：固定改造版，每次只改一项</h3>
      <p class="h">蓝底行为改造版本体；红线上下 2pp 以内的项说明结论不依赖单点</p>
      <div class="wrapx"><table id="tsens"><thead><tr><th>情形</th><th class="r">年化</th><th class="r">回撤</th><th class="r">夏普</th><th class="r">样本内</th><th class="r">样本外</th><th class="r">笔数</th><th class="r">胜率</th></tr></thead><tbody></tbody></table></div>
    </div>
    <div class="panel">
      <h3>参数网格 Top 12（按样本内夏普）</h3>
      <p class="h">列：入场阈值 / 市场过滤 / 卖出 / 持仓数 / 最长持有</p>
      <div class="wrapx"><table id="tgrid"><thead><tr><th>入场</th><th>过滤</th><th>卖出</th><th class="r">K</th><th class="r">持日</th><th class="r">样本内</th><th class="r">样本外</th><th class="r">全期夏普</th></tr></thead><tbody></tbody></table></div>
    </div>
  </div>

  <div class="note blue">
    <b>怎么读这张表</b>：① <b>选股能还原</b> —— 平台 43 笔买入里 41 笔就是"池内 RSI24 最低"的那只，中位排名 1；
    ② <b>卖点还原不了</b> —— 平台单笔均值 +3.57%、平均持有 2 个交易日，但没有一个简单阈值能同时复现它的卖点（精确率最高 47%）；
    ③ <b>收益靠两件事撑着</b>：T 日开盘成交（改次日收盘：31.3% → 10.3%）和 2024 年那笔 +41.4% 的养殖；
    ④ <b>改造版的定位不是"更高收益"</b>：K=2 等权 + 止盈 3% + 最长持有 30 日 + 现金计息，把回撤从 -20.5% 压到 -11.1%、夏普 1.10，代价是年化从 23.5% 降到 12.6%。
  </div>

  <div class="note">
    <b>风险与边界</b>：① 全样本只有 5.05 年、其中 2025-2026 是单一强势环境（样本外 14.7% 有环境红利）；
    ② 止盈类卖出的"高胜率"是<b>构造出来的</b>（不赚不走），必须靠最长持有日封顶，否则单笔最长 106 日、资金被占死；
    ③ 标的池是"作者事后选出的 21 只"，存在生存偏差与品种选择偏差，容量 &lt;70 万的结论不变；
    ④ 数据为腾讯前复权日线，成交价用开盘价模拟，未计冲击成本与溢价；结论以相对比较为准，不宜当绝对预期。
  </div>
</div>

<script>__ECHARTS__</script>
<script>
const D = __PAYLOAD__;
const c = (id)=>echarts.init(document.getElementById(id));
const ax = {axisLine:{lineStyle:{color:'#e5e7eb'}},axisLabel:{color:'#8a94a6',fontSize:11},splitLine:{lineStyle:{color:'#f1f3f6'}},axisTick:{show:false}};

// 1 净值
(function(){
  const ch=c('c1');
  const mk=(name,data,color,type)=>({name,type:'line',data,showSymbol:false,lineStyle:{width:2,color,type:type||'solid'},itemStyle:{color}});
  ch.setOption({
    tooltip:{trigger:'axis',valueFormatter:v=>Number(v).toFixed(2)+'x'},
    legend:{top:0,right:0,textStyle:{color:'#6b7280',fontSize:11},itemWidth:14,itemHeight:8},
    grid:{left:52,right:20,top:34,bottom:52},
    xAxis:{type:'category',data:D.nav.dates,boundaryGap:false,...ax,splitLine:{show:false}},
    yAxis:{type:'log',min:0.5,max:5,axisLabel:{color:'#8a94a6',formatter:v=>v+'x'},splitLine:{lineStyle:{color:'#f1f3f6'}},axisLine:{show:false},axisTick:{show:false}},
    series:[
      mk('记录重放（平台口径）',D.nav['记录重放_T开盘'],'#e8622d'),
      mk('规则峰值组',D.nav['规则峰值组'],'#f0a184','dashed'),
      mk('★ 改造版',D.nav['改造版'],'#4b7bec'),
      mk('沪深300',D.nav['沪深300'],'#cbd5e1')
    ]
  });
})();

// 2 年化对比
(function(){
  const ch=c('c2');
  const rows=D.cmp_rows.slice().reverse();
  ch.setOption({
    tooltip:{trigger:'axis',axisPointer:{type:'shadow'},formatter:p=>{const r=rows[p[0].dataIndex];return r.name+'<br/>年化 '+r.v.toFixed(1)+'%';}},
    grid:{left:186,right:46,top:10,bottom:26},
    xAxis:{type:'value',axisLabel:{color:'#9aa4b2',fontSize:11,formatter:v=>v+'%'},splitLine:{lineStyle:{color:'#f1f3f6'}},axisLine:{show:false}},
    yAxis:{type:'category',data:rows.map(r=>r.name),axisLabel:{color:'#6b7280',fontSize:11},axisLine:{lineStyle:{color:'#e5e7eb'}},axisTick:{show:false}},
    series:[{type:'bar',barWidth:14,data:rows.map(r=>({value:r.v,itemStyle:{color:r.c,borderRadius:[0,4,4,0]}})),
      label:{show:true,position:'right',color:'#6b7280',fontSize:11,formatter:p=>p.value.toFixed(1)+'%'}}]
  });
})();

// 3 执行时点
(function(){
  const ch=c('c3');
  ch.setOption({
    tooltip:{trigger:'axis',valueFormatter:v=>v+'%'},
    legend:{top:0,right:0,textStyle:{color:'#6b7280',fontSize:11},itemWidth:12,itemHeight:8},
    grid:{left:46,right:14,top:32,bottom:30},
    xAxis:{type:'category',data:D.exe.labels,...ax,splitLine:{show:false}},
    yAxis:{type:'value',axisLabel:{color:'#8a94a6',formatter:v=>v+'%'},splitLine:{lineStyle:{color:'#f1f3f6'}},axisLine:{show:false}},
    series:[
      {name:'记录重放',type:'bar',data:D.exe.replay,barWidth:18,itemStyle:{color:'#e8622d',borderRadius:[3,3,0,0]},label:{show:true,position:'top',fontSize:10,color:'#6b7280'}},
      {name:'改造版',type:'bar',data:D.exe.upgrade,barWidth:18,itemStyle:{color:'#4b7bec',borderRadius:[3,3,0,0]},label:{show:true,position:'top',fontSize:10,color:'#6b7280'}}
    ]
  });
})();

// 4 年度
(function(){
  const ch=c('c4');
  ch.setOption({
    tooltip:{trigger:'axis',valueFormatter:v=>v+'%'},
    legend:{top:0,right:0,textStyle:{color:'#6b7280',fontSize:11},itemWidth:12,itemHeight:8},
    grid:{left:44,right:14,top:32,bottom:30},
    xAxis:{type:'category',data:D.years,...ax,splitLine:{show:false}},
    yAxis:{type:'value',axisLabel:{color:'#8a94a6',formatter:v=>v+'%'},splitLine:{lineStyle:{color:'#f1f3f6'}},axisLine:{show:false}},
    series:[
      {name:'记录重放',type:'bar',data:D.yr.late,barWidth:11,itemStyle:{color:'#e8622d',borderRadius:[2,2,0,0]}},
      {name:'改造版',type:'bar',data:D.yr.upg,barWidth:11,itemStyle:{color:'#4b7bec',borderRadius:[2,2,0,0]}},
      {name:'沪深300',type:'bar',data:D.yr.hs,barWidth:11,itemStyle:{color:'#cbd5e1',borderRadius:[2,2,0,0]}}
    ]
  });
})();

// 5 散点
(function(){
  const ch=c('c5');
  ch.setOption({
    tooltip:{formatter:p=>{const d=p.value;return d[3].replace(/\|/g,' / ')+'<br/>样本内 '+d[0]+'%　样本外 '+d[1]+'%　夏普 '+d[2];}},
    grid:{left:46,right:16,top:18,bottom:36},
    xAxis:{type:'value',name:'样本内 %',nameTextStyle:{color:'#9aa4b2',fontSize:11},axisLabel:{color:'#8a94a6'},splitLine:{lineStyle:{color:'#f1f3f6'}},axisLine:{show:false}},
    yAxis:{type:'value',name:'样本外 %',nameTextStyle:{color:'#9aa4b2',fontSize:11},axisLabel:{color:'#8a94a6'},splitLine:{lineStyle:{color:'#f1f3f6'}},axisLine:{show:false}},
    series:[{type:'scatter',symbolSize:6,data:D.scatter,
      itemStyle:{color:p=>p.value[0]>15?'rgba(232,98,45,.75)':'rgba(75,123,236,.5)'}},
      {type:'line',silent:true,symbol:'none',data:[[-12,-12],[26,26]],lineStyle:{color:'#e5e7eb',type:'dashed'}}
    ]
  });
})();

// 6 标的贡献
(function(){
  const ch=c('c6');
  const rows=D.by_etf.slice().reverse();
  ch.setOption({
    tooltip:{trigger:'axis',axisPointer:{type:'shadow'},formatter:p=>{const r=rows[p[0].dataIndex];return r.code+'<br/>'+r.n+' 笔　累计 '+r.sum+'%　均值 '+r.mean+'%';}},
    grid:{left:64,right:40,top:10,bottom:26},
    xAxis:{type:'value',axisLabel:{color:'#9aa4b2',formatter:v=>v+'%'},splitLine:{lineStyle:{color:'#f1f3f6'}},axisLine:{show:false}},
    yAxis:{type:'category',data:rows.map(r=>r.code),axisLabel:{color:'#6b7280',fontSize:11},axisLine:{lineStyle:{color:'#e5e7eb'}},axisTick:{show:false}},
    series:[{type:'bar',barWidth:11,data:rows.map(r=>({value:r.sum,itemStyle:{color:r.sum>=0?'#8fb8f5':'#8fd3b2',borderRadius:[0,4,4,0]}})),
      label:{show:true,position:'right',fontSize:10,color:'#6b7280',formatter:p=>p.value+'%'}}]
  });
})();

// 表：敏感性
(function(){
  const tb=document.querySelector('#tsens tbody');
  const fmt=(v,suf)=>v===null||v===undefined?'—':(v+(suf||''));
  tb.innerHTML=D.sens.map(r=>{
    const star=r.情形.indexOf('★')===0;
    const col=v=>v===null?'':(v>=0?'color:#e0403f':'color:#12a05c');
    return `<tr class="${star?'star':''}"><td>${r.情形}</td>
      <td class="r" style="${col(r.年化)}">${fmt(r.年化,'%')}</td>
      <td class="r" style="${col(r.回撤)}">${fmt(r.回撤,'%')}</td>
      <td class="r">${fmt(r.夏普)}</td>
      <td class="r">${fmt(r.样本内年化,'%')}</td>
      <td class="r">${fmt(r.样本外年化,'%')}</td>
      <td class="r">${fmt(r.笔数)}</td>
      <td class="r">${fmt(r.胜率,'%')}</td></tr>`;
  }).join('');
})();

// 表：网格 top
(function(){
  const tb=document.querySelector('#tgrid tbody');
  tb.innerHTML=D.top_rows.map(r=>`<tr>
    <td>RSI24&lt;${r.entry}</td><td>${r.market}</td><td>${r.exit}</td><td class="r">${r.k}</td>
    <td class="r">${r.mh}</td><td class="r">${r.is_}%</td><td class="r">${r.oos}%</td>
    <td class="r">${r.allsh}</td></tr>`).join('');
})();

window.addEventListener('resize',()=>['c1','c2','c3','c4','c5','c6'].forEach(id=>{const i=echarts.getInstanceByDom(document.getElementById(id));if(i)i.resize();}));
</script>
</body>
</html>"""

ext = (ROOT / "echarts.min.js").read_text(encoding="utf-8")
html = tpl.replace("__ECHARTS__", ext).replace("__PAYLOAD__", json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
out = ROOT / "行业轮动高收益_改造回测看板.html"
out.write_text(html, encoding="utf-8")
print("written", out, round(out.stat().st_size / 1024 / 1024, 2), "MB")
