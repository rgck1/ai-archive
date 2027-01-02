# -*- coding: utf-8 -*-
"""生成 交易准则验证_看板.html（内联 echarts，离线可看）。"""
import json, os
import numpy as np, pandas as pd
from common import OUT, ROOT

HERE = os.path.dirname(os.path.abspath(__file__))
ECH = os.path.join(os.path.dirname(HERE), "echarts.min.js")
ech = open(ECH, encoding="utf-8").read()

res = pd.read_csv(f"{OUT}/rule_backtest_results.csv")
cat = pd.read_csv(f"{OUT}/规则清单.csv")
pr = pd.read_csv(f"{OUT}/port_results.csv")
re_ = pd.read_csv(f"{OUT}/regime_entry.csv")
rx = pd.read_csv(f"{OUT}/regime_exit.csv")
rt = pd.read_csv(f"{OUT}/regime_timing.csv")
nz = pd.read_csv(f"{OUT}/check_monthly_deciles.csv")
exm = pd.read_csv(f"{OUT}/exante_exit_monthly.csv")
rbs = pd.read_csv(f"{OUT}/robust_split.csv")

# ---------- 事前状态热力图（出场 vs X22，月度差折年化%） ----------
XD = [("x_vol", "中波动", "波动·中波动"), ("x_vol", "低波动(事前)", "波动·低波动"), ("x_vol", "高波动(事前)", "波动·高波动"),
      ("x_trend", "线上(>MA200)", "趋势·线上"), ("x_trend", "线下(<MA200)", "趋势·线下"),
      ("x_dd", "中回撤(5~20%)", "回撤·中回撤"), ("x_dd", "浅回撤(<5%)", "回撤·浅回撤"), ("x_dd", "深回撤(≥20%)", "回撤·深回撤"),
      ("x_breadth", "宽度中", "宽度·中"), ("x_breadth", "宽度弱(≤40%)", "宽度·弱"), ("x_breadth", "宽度强(≥60%)", "宽度·强"),
      ("x_mom", "中动量", "动量·中"), ("x_mom", "弱动量(≤−10%)", "动量·弱"), ("x_mom", "强动量(≥+10%)", "动量·强")]
ex_codes = ["X01", "X03", "X05", "X07", "X09", "X12", "X13", "X15", "X17", "X19", "X20", "X21", "X25", "X26", "X27"]
ex_heat = []
for yi, c in enumerate(ex_codes):
    for xi, (d, g, _) in enumerate(XD):
        sub = exm[(exm["规则"] == c) & (exm["维度"] == d) & (exm["分组"] == g)]
        if len(sub):
            ex_heat.append([xi, yi, round(sub["折年化差"].iloc[0] * 100, 1)])
ex_dims = [x[2] for x in XD]

# ---------- 分段散点：前段 vs 后段 均笔超额% ----------
rbe = rbs[rbs["族"] == "入场"].copy()
split_pts = [[round(r["前段2010-17"] * 100, 2), round(r["后段2018-26"] * 100, 2), r["编号"]] for _, r in rbe.iterrows()]

# ---------- 1 入场族 ----------
e = res[res["编号"].str.match(r"^E\d\d$") & ~res["编号"].isin(["E30", "E31", "E10", "E11"])].copy()
e = e.sort_values("年化")
entry_rule = [f"{r['编号']} {r['规则'][:12]}" for _, r in e.iterrows()]
entry_ann = [round(x * 100, 1) for x in e["年化"]]
entry_ex = [round(x * 100, 2) for x in e["超额"]]
entry_cat = ["基准" if c == "基准" else ("追涨" if "追涨" in c else "低吸") for c in e["类别"]]

# ---------- 2 出场族散点 ----------
x = res[res["编号"].str.match(r"^X\d\d$") & (res["编号"] != "X30")].copy()
exit_pts = [[round(-r["最大回撤"] * 100, 1), round(r["年化"] * 100, 1), r["编号"], r["规则"], round(r["夏普"], 2)] for _, r in x.iterrows()]
exit_lines = [[round(-r["最大回撤"] * 100, 1), round(r["年化"] * 100, 1), r["编号"], r["规则"], round(r["夏普"], 2)] for _, r in x.iterrows()]

# ---------- 3 热力图：出场 × 市况 ----------
dims = [("市况", "熊市"), ("市况", "牛市"), ("市况", "震荡"), ("波动", "高波动"), ("趋势", "趋势"), ("反转", "反转"),
        ("急跌", "急跌(20日≤-8%)"), ("急涨", "急涨(20日≥+8%)")]
dim_names = ["熊市", "牛市", "震荡", "高波动", "趋势市", "反转市", "急跌", "急涨"]
xcodes = ["X01", "X03", "X07", "X08", "X09", "X12", "X13", "X15", "X16", "X19", "X20", "X21", "X22", "X25", "X26", "X27"]


def heat(df, codes, val, dims):
    data = []
    for yi, c in enumerate(codes):
        for xi, (d, g) in enumerate(dims):
            sub = df[(df["规则"] == c) & (df["维度"] == d) & (df["分组"] == g)]
            if len(sub):
                data.append([xi, yi, round(sub[val].iloc[0] * 100, 2)])
    return data


heat_x = heat(rx, xcodes, "平均收益", dims)
heat_e = heat(re_, sorted(e["编号"].tolist()), "平均超额", dims)
ecodes = sorted(e["编号"].tolist())

# ---------- 4 分散 ----------
dv = pd.read_csv(f"{OUT}/port_diversify.csv")
div_n = [f"N={int(v)}" for v in dv["分散只数"]]
div_med = [round(v * 100, 1) for v in dv["中位年收益"]]
div_loss = [round(v * 100, 1) for v in dv["亏损概率"]]
div_dd = [round(v * 100, 1) for v in dv["平均年内最大回撤"]]
div_std = [round(v * 100, 1) for v in dv["收益标准差"]]
div_mean = [round(v * 100, 1) for v in dv["平均年收益"]]

# ---------- 5 再平衡 ----------
rb = pr[pr["编号"] == "P03"].copy()
rb_sel = rb[rb["方案"].str.contains("永久|60/40") & rb["方案"].str.contains("永久|60/40")].copy()
rb_labels, rb_ann, rb_dd = [], [], []
for _, r in rb_sel.iterrows():
    if "永久" in r["方案"] and r["方案"].split("-")[-1] not in ("N", "Y"):
        continue
    rb_labels.append(r["方案"])
    rb_ann.append(round(r["年化或均值"] * 100, 1))
    rb_dd.append(round(r["最大回撤"] * 100, 1))

# ---------- 6 加仓 ----------
ap = pr[pr["编号"].isin(["P05", "P06", "P07", "P08", "P09", "P10"])].copy()
ap_win = []
for _, r in ap.iterrows():
    import re as _re
    m = _re.search(r"跑赢一次性占比([\d.]+)%", str(r["补充"]))
    ap_win.append(float(m.group(1)) if m else None)
ap_labels = [{"P05":"P05 一次性","P06":"P06 跌10%补仓","P07":"P07 马丁加倍","P08":"P08 涨10%加仓","P09":"P09 3月分批","P10":"P10 3周分批"}[r["编号"]] for _, r in ap.iterrows()]
ap_ret = [round(r["年化或均值"] * 100, 1) for _, r in ap.iterrows()]
ap_dd = [round(r["最大回撤"] * 100, 1) for _, r in ap.iterrows()]

# ---------- 7 择时 ----------
t = pr[pr["编号"].isin(["P12", "P17", "P18", "P19", "P20", "P21"])].copy()
t_labels = [r["规则"] for _, r in t.iterrows()]
t_ann = [round(r["年化或均值"] * 100, 1) for _, r in t.iterrows()]
tt = res[res["编号"].str.match(r"^T\d\d$")].sort_values("编号")
# 分散图数据 ---
# 规则清单表
cat_rows = cat.sort_values(["动作类型", "编号"])


def esc(s):
    return ("" if pd.isna(s) else str(s)).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("|", "｜")


cat_html = []
for _, r in cat_rows.iterrows():
    q = r["可量化"]
    cls = {"是": "ok", "部分": "part", "否": "no"}.get(q, "")
    cat_html.append(
        f"<tr data-cat='{esc(r['动作类型'])}' data-q='{esc(q)}'><td>{esc(r['编号'])}</td><td>{esc(r['动作类型'])}</td>"
        f"<td class='rt'>{esc(r['规则'])}</td><td class='sm'>{esc(r['出处/来源'])}</td><td><span class='tag {cls}'>{esc(q)}</span></td>"
        f"<td class='sm'>{esc(r['量化定义/检验方式'])}</td><td class='sm'>{esc(r['不可量化原因'])}</td><td>{esc(r['结果编号'])}</td></tr>")
cat_html = "\n".join(cat_html)

opts = {
    "entry": {"labels": entry_rule, "ann": entry_ann, "ex": entry_ex, "cat": entry_cat},
    "exit": {"pts": exit_lines},
    "heatX": {"codes": xcodes, "dims": dim_names, "data": heat_x},
    "heatE": {"codes": ecodes, "dims": dim_names, "data": heat_e},
    "div": {"n": div_n, "med": div_med, "loss": div_loss, "dd": div_dd, "std": div_std, "mean": div_mean},
    "rb": {"labels": rb_labels, "ann": rb_ann, "dd": rb_dd},
    "ap": {"labels": ap_labels, "ret": ap_ret, "dd": ap_dd, "win": ap_win},
    "timing": {"labels": t_labels, "ann": t_ann},
    "exheat": {"codes": ex_codes, "dims": ex_dims, "data": ex_heat},
    "split": {"pts": split_pts},
}

SEC_NEW = """
<div class="sec"><h2>⑩ 事前状态 × 出场规则：相对"不止损"的月度差（%，折年化）</h2>
<div class="note">把 v1 的事后标签换成只用当日信息的 5 个事前状态：波动=20 日波动率的滚动 3 年分位；趋势=指数 vs MA200；回撤=距 250 日高；宽度=样本股站上 MA120 的比例；动量=120 日收益。红=比"不止损"好，绿=比"不止损"差。规律：<b>在"宽度弱/深回撤/线下/弱动量"等已跌透状态里止盈止损占优（+5~+14%/年，t 1.8~3.0）；在"宽度强/强动量/线上/浅回撤"等强势状态里吃亏（−3~−19%/年）</b>；v1 的"高波动中止损有效"在事前口径下不成立（X03 高波动 −5.4、t −1.7）。</div>
<div id="c9" class="chart tall"></div></div>

<div class="sec"><h2>⑪ 分段稳健性：前段（2010–17）vs 后段（2018–26）的均笔超额（%）</h2>
<div class="note">每个点是一条入场规则：x=前段均笔超额、y=后段均笔超额。全部点都落在左下（两个子区间均为负），E00 基准为（−0.39, −0.12）——"入场信号没有正超额"不依赖某一段行情。</div>
<div id="c10" class="chart"></div></div>
"""

JS_NEW = """
// 9 事前状态热力图（出场 vs X22）
(function(){
  const d=D.exheat;
  echarts.init(document.getElementById('c9')).setOption({
    ...base, grid:{left:80,right:96,top:20,bottom:74},
    tooltip:{formatter:p=>`${d.codes[p.data[1]]} · ${d.dims[p.data[0]]}<br>月度差（折年化）${p.data[2]}%`},
    xAxis:{type:'category',data:d.dims,splitArea:{show:true},axisLabel:{fontSize:10,rotate:26}},
    yAxis:{type:'category',data:d.codes,splitArea:{show:true},axisLabel:{fontSize:11}},
    visualMap:{min:-20,max:20,calculable:true,orient:'vertical',right:15,top:'center',itemHeight:220,
      inRange:{color:['#1e7a46','#7fc89a','#f7f7f7','#e8a09a','#b32222']},precision:1,text:['优于死扛','差于死扛']},
    series:[{type:'heatmap',data:d.data,label:{show:true,fontSize:9,formatter:p=>p.data[2]},
      itemStyle:{borderColor:'#fff',borderWidth:1}}]
  });
})();

// 10 分段散点
(function(){
  const pts=D.split.pts;
  echarts.init(document.getElementById('c10')).setOption({
    ...base, grid:{left:76,right:44,top:34,bottom:58},
    tooltip:{formatter:p=>`${p.data[2]}<br>前段 ${p.data[0]}%<br>后段 ${p.data[1]}%`},
    xAxis:{type:'value',name:'前段 2010–17 均笔超额（%）',nameLocation:'middle',nameGap:30,axisLabel:{formatter:'{value}%'}},
    yAxis:{type:'value',name:'后段 2018–26 均笔超额（%）',axisLabel:{formatter:'{value}%'}},
    series:[{type:'scatter',data:pts,symbolSize:10,itemStyle:{color:'#2563eb',opacity:.85},
      label:{show:true,formatter:p=>p.data[2],position:'top',fontSize:9,color:'#334155'},
      markLine:{symbol:'none',data:[{xAxis:0},{yAxis:0}],lineStyle:{type:'dashed',color:'#94a3b8'}}}]
  });
})();
"""

HTML = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>交易准则验证看板</title>
<script>{ech}</script>
<style>
*{{box-sizing:border-box}}
body{{margin:0;background:#f4f6f9;font-family:-apple-system,"Microsoft YaHei","Segoe UI",Arial,sans-serif;color:#1f2d3d}}
.wrap{{max-width:1440px;margin:0 auto;padding:26px 28px 60px}}
h1{{font-size:26px;margin:0 0 6px}}
.sub{{color:#5f6b7a;font-size:13px;line-height:1.7}}
.cards{{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin:18px 0 20px}}
.card{{background:#fff;border-radius:10px;padding:14px 16px;box-shadow:0 1px 3px rgba(20,40,80,.07)}}
.card .k{{font-size:12px;color:#7b8794}}
.card .v{{font-size:24px;font-weight:700;margin:4px 0 2px}}
.card .d{{font-size:11px;color:#8a94a6;line-height:1.5}}
.neg{{color:#15803d}} .pos{{color:#b91c1c}}
.sec{{background:#fff;border-radius:10px;padding:18px 20px 10px;margin:16px 0;box-shadow:0 1px 3px rgba(20,40,80,.07)}}
.sec h2{{font-size:17px;margin:0 0 4px}}
.sec .note{{font-size:12px;color:#7b8794;margin-bottom:8px;line-height:1.6}}
.chart{{width:100%;height:430px}}
.chart.tall{{height:560px}}
.two{{display:grid;grid-template-columns:1fr 1fr;gap:16px}}
.chips{{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0 12px}}
.chip{{border:1px solid #d7dee8;background:#f8fafc;border-radius:16px;padding:5px 12px;font-size:12px;cursor:pointer;color:#344054}}
.chip.on{{background:#1e3a8a;color:#fff;border-color:#1e3a8a}}
table{{border-collapse:collapse;width:100%;font-size:12px}}
th,td{{border-bottom:1px solid #eef1f5;padding:7px 8px;text-align:left;vertical-align:top}}
th{{position:sticky;top:0;background:#f1f5f9;z-index:2;font-weight:600;white-space:nowrap}}
td.sm{{font-size:11px;color:#475467;max-width:330px;line-height:1.5}}
td.rt{{font-weight:600}}
.tag{{display:inline-block;padding:1px 7px;border-radius:10px;font-size:11px}}
.tag.ok{{background:#dcfce7;color:#166534}} .tag.part{{background:#fef3c7;color:#92400e}} .tag.no{{background:#fee2e2;color:#991b1b}}
.tblwrap{{max-height:620px;overflow:auto;border:1px solid #eef1f5;border-radius:8px}}
.foot{{color:#8a94a6;font-size:12px;margin-top:18px;line-height:1.8}}
.cond td{{font-size:12px}}
.cond tr:nth-child(odd){{background:#fafbfd}}
</style></head><body><div class="wrap">
<h1>股票与 ETF 常见操作准则 · 历史检验看板（2010–2026） <span style="display:inline-block;vertical-align:middle;margin-left:10px;padding:2px 10px;border-radius:12px;background:#1d4ed8;color:#fff;font-size:13px;font-weight:600">v2 修订</span></h1>
<div class="sub">137 条规则去重归并 · 97 条完全可量化回测 · 356 只主板样本股 / 12 只 ETF / 6 条指数 · 信号日收盘→次日开盘成交 · 股票双边 0.31%、ETF 双边 0.26%（含滑点）<br>
红=正/高，绿=负/低；"均笔"为单笔平均收益，"超额"=单笔收益−等权全样本同期收益。<br>v2 修订：入场改月频时间序列 t 并统一做 BH-FDR 多重检验；新增涨跌停可成交性审计与分段稳健性；情境分析改用「事前可得」状态（⑩⑪、第 ⑨ 表），详见报告 §3.6–3.8、§4.4。</div>

<div class="cards">
  <div class="card"><div class="k">规则总数（去重后 10 类动作）</div><div class="v">137</div><div class="d">可量化 97 · 部分 17 · 不可量化 23</div></div>
  <div class="card"><div class="k">入场信号（21 个）中正超额的个数</div><div class="v pos">0 / 21</div><div class="d">最差：追涨停 −24.8%/年（超额 t −5.2）</div></div>
  <div class="card"><div class="k">分散：N=1 → N=20 中位年收益</div><div class="v">−1.0% → +5.9%</div><div class="d">亏损概率 51.2%→36.8%；回撤 −32.0%→−21.6%</div></div>
  <div class="card"><div class="k">指数均线择时（9 只 ETF 等资本）</div><div class="v neg">0.7%~3.1%</div><div class="d">买入持有 6.2%/年；MA60 回撤最优 −30.1%</div></div>
  <div class="card"><div class="k">最稳健出场：移动止损 15%</div><div class="v">5.7% / 夏普 0.51</div><div class="d">回撤 −29.5%（不止损 −38.2%）；不止损年化 6.0%</div></div>
  <div class="card"><div class="k">风险收益最优：止盈10%/止损10%</div><div class="v">夏普 0.65</div><div class="d">5.9%/年；回撤 −24.9%（最低）</div></div>
  <div class="card"><div class="k">日度追涨 / 追跌（含成本）</div><div class="v neg">−42.8% / −56.8%</div><div class="d">毛年化 +8.2% / −17.4%；等权基准 +8.2%</div></div>
  <div class="card"><div class="k">杠杆 1.5× / 2.0×（融资 6%）</div><div class="v neg">2.7% / −0.6%</div><div class="d">510300 买入 5.0%/年，回撤 −44.4% → −61.6%/−79.7%</div></div>
</div>

<div class="sec"><h2>① 入场信号：年化收益（扣除成本）</h2>
<div class="note">356 只主板股，K=5 槽每日等概率随机填空槽，持 20 日；E00 为"任意日随机入场"基准（4.6%）。按年化升序排列：21 个信号中仅 E21（均线粘合放量突破）站上基准。</div>
<div id="c1" class="chart" style="height:520px"></div></div>

<div class="sec"><h2>② 出场规则：年化 vs 最大回撤（气泡=夏普）</h2>
<div class="note">356 只股，每月末空仓则买、最长持 250 日；越靠左上越好。X20（止盈10/止损10）回撤最低，X15（+10%止盈）年化最高，X07（移动止损15%）为"风险收益折中"最佳。</div>
<div id="c2" class="chart tall"></div></div>

<div class="sec"><h2>③ 出场规则 × 市况：均笔收益（%）</h2>
<div class="note">同一出场规则在不同市况下的单笔平均收益。"不止损"X22 在熊市 +28.4%（样本期熊市多接近底部，含均值回复），但在高波动 −2.77%、急跌 −3.93%、急涨 −11.52%、反转 −6.75% 全面最差；止损/止盈/移动止损在这些情境中相对占优。</div>
<div id="c3" class="chart tall"></div></div>

<div class="sec"><h2>④ 入场信号 × 市况：单笔超额（%，相对等权池）</h2>
<div class="note">多数格子为绿（负超额）；急涨中突破/超跌信号转红，高波动中超跌低吸转红而追涨更绿——即"错误动作只在特定情境成立"。</div>
<div id="c4" class="chart tall"></div></div>

<div class="two">
<div class="sec"><h2>⑤ 分散只数：中位收益 / 亏损概率</h2>
<div class="note">每年随机等权 N 只持 1 年（150 抽 × 17 年 = 2550 组）。分散几乎不影响平均值，但把中位数、亏损概率、波动与回撤全部改善。</div>
<div id="c5" class="chart"></div></div>

<div class="sec"><h2>⑥ 再平衡：年化与最大回撤</h2>
<div class="note">N=不再平衡、Y=年度、Q=季度、M=月度、T=阈值5%。再平衡提高 0.2~0.6pp 年化并把回撤压低 3~8pp，对高波动组合（永久组合）效果最大。</div>
<div id="c6" class="chart"></div></div>
</div>

<div class="two">
<div class="sec"><h2>⑦ 补仓/加仓：总收益与平均最大回撤</h2>
<div class="note">510300，36 个月滚动窗口 140 个；柱=窗口总收益率均值，线=平均最大回撤（绝对值）。"跌10%补"与"马丁"以更低回撤换取接近的收益；"涨10%加仓"收益与回撤双差。</div>
<div id="c7" class="chart"></div></div>

<div class="sec"><h2>⑧ 单标的 510300：择时 vs 买入持有（2013–2026）</h2>
<div class="note">买入持有 5.0%；MA20 −0.9%、MA60 2.8%、MA120 3.5%、MA200 4.6%、MA200+2% 4.4%；波动率目标 5.0%（回撤 −37.7%）、回撤10%减半仓 4.8%（回撤 −29.1%）。</div>
<div id="c8" class="chart"></div></div>
</div>

<div class="sec"><h2>⑨ 条件清单：哪些"错误动作"在什么状态下成立（v2 已按事前状态改写）</h2>
<table class="cond">
<thead><tr><th>状态（均为事前可算）</th><th>相对占优的动作</th><th>数据（月度差，折年化 / t）</th><th>怎么理解</th></tr></thead>
<tbody>
<tr><td><b>已跌透</b>：宽度弱(≤40%)、深回撤(≥20%)、线下(&lt;MA200)、弱动量(≤−10%)</td><td>止盈 / 止损（相对"死扛"）</td><td>X20 止盈10/止损10：宽度弱 +9.7（t 3.0）、深回撤 +13.7（t 2.4）、线下 +7.2（t 2.3）、弱动量 +10.1（t 1.8）；X15 止盈10%：弱广度 +4.7（t 3.2）</td><td>这类状态之后 250 日等权仍 +13.8%~+23.3%，止损赚的是"躲开继续下跌"，代价是放弃反弹。方向可预期，幅度不保证</td></tr>
<tr><td><b>强势</b>：宽度强(≥60%)、强动量(≥+10%)、线上(&gt;MA200)、浅回撤(&lt;5%)</td><td>死扛 / 不止损</td><td>X20：宽度强 −19.4（t −3.9）、浅回撤 −12.0（t −2.8）、强动量 −9.9（t −2.1）、线上 −8.8（t −3.0）</td><td>涨势里止损＝卖在回调底部；这也是"止盈"最该克制的时候</td></tr>
<tr><td><b>高波动（事前）</b>：20 日波动率处于过去 3 年 75% 分位以上</td><td>没有——止损不再占优</td><td>X03 −5.4（t −1.7）、X07 −0.7、X15 +0.6、X20 −0.6</td><td>v1 的"高波动中止损有效"用的是全样本 75% 分位，选中的其实是 2015-07、2016-01、2018-10、2020-03 等恐慌底</td></tr>
<tr><td>任何状态</td><td>均线择时（MA200 等）</td><td>事前强势状态显著落后：线上 t −4.0、宽度强 −3.6、强动量 −2.6、中回撤 −3.4；弱势状态方向为正但不显著（弱动量 +2.2）</td><td>择时只在"跌的时候不在场"有贡献，又被"反弹时也不在场"与换手抵掉；事前没有任何一档显著为正</td></tr>
<tr><td>任何状态</td><td>追涨（打板 / 放量突破 / 三连阳 / 金叉）</td><td>308 个"规则×状态"格子里，追涨类最好的格也只有 +1.4%/笔（t 0.8），最差 −6.4%</td><td>没有"豁免状态"；"追涨只在急涨里成立"是 v1 事后标签的产物</td></tr>
<tr><td>任何状态</td><td>超跌低吸（RSI&lt;30、跌破年线、回撤20%）</td><td>E14 各状态 −0.04~−2.30%/笔；E17 −0.19~−1.90%</td><td>超卖不是买入理由，只是亏得少一点</td></tr>
<tr><td>熊市（全样本标签）</td><td>死扛（X22 均笔 +28.4%）</td><td>但"熊市"标签之后一年等权 +21.1%</td><td><b>不可外推</b>：标签自带均值回复（§1.4）</td></tr>
<tr><td>全期平均</td><td>——</td><td>FDR 校正后没有任何出场规则显著优于 X22；显著更差的只有 X06 与 X12</td><td>"条件占优"与"平均占优"是两件事：条件效应正负相抵，全期≈0</td></tr>
</tbody></table></div>

{SEC_NEW}
<div class="sec"><h2>⑫ 规则总清单（137 条，可按动作类型/可量化筛选）</h2>
<div class="chips" id="chipsCat"></div>
<div class="chips" id="chipsQ"></div>
<div class="tblwrap"><table id="tbl"><thead><tr><th>编号</th><th>动作类型</th><th>规则</th><th>出处/来源</th><th>可量化</th><th>量化定义/检验方式</th><th>不可量化原因</th><th>结果编号</th></tr></thead>
<tbody>{cat_html}</tbody></table></div></div>

<div class="foot">数据：腾讯后复权日线（356 只主板样本股 + 12 只 ETF）+ 新浪指数（沪深300 等 6 条）。回测区间 2010-01-04~2026-12-31（ETF 择时 2013 起，再平衡 2014 起，估值分组 2019-12~2026-11）。<br>
成本：股票买 0.13%/卖 0.18%（含滑点 0.1%、佣金 0.03%、印花税 0.05%）；ETF 买卖各 0.13%。全部结果由 交易准则验证/ 下脚本生成，报告见 交易准则验证报告_2027-01-01.md。本页仅为历史统计分析，不构成投资建议。</div>
</div>
<script>
const D = {json.dumps(opts, ensure_ascii=False)};
const PAL = ['#2563eb','#f59e0b','#10b981','#ef4444','#8b5cf6','#06b6d4','#f97316','#64748b'];
const base = {{animation:false, textStyle:{{fontFamily:'Microsoft YaHei, sans-serif', fontSize:12}}, tooltip:{{confine:true}}}};
const labs = opts => ({{axisLabel:{{fontSize:11, interval:0, rotate:opts||0}}}});

// 1 入场柱
(function(){{
  const d=D.entry; const colors=d.cat.map(c=>c==='追涨'?'#c0392b':(c==='低吸'?'#2e7d32':'#64748b'));
  echarts.init(document.getElementById('c1')).setOption({{
    ...base, grid:{{left:60,right:30,top:20,bottom:110}},
    tooltip:{{trigger:'axis',axisPointer:{{type:'shadow'}},formatter:p=>{{const i=p[0].dataIndex;return d.labels[i]+'<br>年化: '+d.ann[i]+'%<br>单笔超额: '+d.ex[i]+'%'}}}},
    xAxis:{{type:'category',data:d.labels,axisLabel:{{rotate:38,fontSize:11,interval:0}}}},
    yAxis:{{type:'value',name:'年化 %',axisLabel:{{formatter:'{{value}}%'}}}},
    series:[{{type:'bar',data:d.ann.map((v,i)=>({{value:v,itemStyle:{{color:colors[i]}}}})),barMaxWidth:26,
      markLine:{{symbol:'none',data:[{{yAxis:D.entry.ann[0],name:'E00基准'}}],lineStyle:{{color:'#64748b',type:'dashed'}},label:{{formatter:'E00基准 4.6%',position:'insideEndTop'}}}}}}]
  }});
}})();

// 2 出场散点
(function(){{
  const pts=D.exit.pts;
  echarts.init(document.getElementById('c2')).setOption({{
    ...base, grid:{{left:70,right:40,top:30,bottom:55}},
    tooltip:{{formatter:p=>`${{p.data[2]}} ${{p.data[3]}}<br>年化 ${{p.data[1]}}%<br>最大回撤 −${{p.data[0]}}%<br>夏普 ${{p.data[4]}}`}},
    xAxis:{{type:'value',name:'最大回撤（%）',nameLocation:'middle',nameGap:32,min:15,max:49,axisLabel:{{formatter:'−{{value}}%'}}}},
    yAxis:{{type:'value',name:'年化 %',axisLabel:{{formatter:'{{value}}%'}}}},
    series:[{{type:'scatter',data:pts,symbolSize:v=>9+ (v[4]+0.4)*11,
      itemStyle:{{color:v=>v.data[1]>6?'#b91c1c':(v.data[1]>4?'#f59e0b':'#64748b'),opacity:.85}},
      label:{{show:true,formatter:p=>p.data[2],position:'top',fontSize:9,color:'#334155'}},
      markLine:{{symbol:'none',data:[{{yAxis:6.0}}],lineStyle:{{type:'dashed',color:'#64748b'}},label:{{formatter:'X22 6.0%',position:'insideStartTop'}}}}}}]
  }});
}})();

// 通用热力图
function heatmap(id, codes, dims, data){{
  echarts.init(document.getElementById(id)).setOption({{
    ...base, grid:{{left:80,right:90,top:20,bottom:70}},
    tooltip:{{formatter:p=>`${{codes[p.data[1]]}} · ${{dims[p.data[0]]}}<br>${{p.data[2]}}%`}},
    xAxis:{{type:'category',data:dims,splitArea:{{show:true}},axisLabel:{{fontSize:11}}}},
    yAxis:{{type:'category',data:codes,splitArea:{{show:true}},axisLabel:{{fontSize:11}}}},
    visualMap:{{min:-8,max:8,calculable:true,orient:'vertical',right:15,top:'center',itemHeight:220,
      inRange:{{color:['#1e7a46','#7fc89a','#f7f7f7','#e8a09a','#b32222']}},precision:1,text:['正','负']}},
    series:[{{type:'heatmap',data:data,label:{{show:true,fontSize:10,formatter:p=>p.data[2]}},
      itemStyle:{{borderColor:'#fff',borderWidth:1}}}}]
  }});
}}
heatmap('c3', D.heatX.codes, D.heatX.dims, D.heatX.data);
heatmap('c4', D.heatE.codes, D.heatE.dims, D.heatE.data);

// 5 分散
(function(){{
  const d=D.div;
  echarts.init(document.getElementById('c5')).setOption({{
    ...base, legend:{{top:0,type:'scroll',textStyle:{{fontSize:11}}}}, grid:{{left:56,right:30,top:52,bottom:40}},
    tooltip:{{trigger:'axis'}},
    xAxis:{{type:'category',data:d.n}},
    yAxis:[{{type:'value',name:'%',axisLabel:{{formatter:'{{value}}%'}}}}],
    series:[
      {{name:'中位年收益',type:'bar',data:d.med,itemStyle:{{color:'#2563eb'}},barMaxWidth:30,label:{{show:true,position:'top',formatter:'{{c}}%',fontSize:10}}}},
      {{name:'平均年收益',type:'line',data:d.mean,symbolSize:5,itemStyle:{{color:'#64748b'}},lineStyle:{{type:'dashed'}}}},
      {{name:'亏损概率',type:'line',data:d.loss,symbolSize:6,itemStyle:{{color:'#dc2626'}},label:{{show:true,position:'bottom',formatter:'{{c}}%',fontSize:10}}}},
      {{name:'平均年内最大回撤(绝对值)',type:'line',data:d.dd.map(v=>Math.abs(v)),symbolSize:6,itemStyle:{{color:'#f59e0b'}}}},
      {{name:'年收益标准差',type:'line',data:d.std,symbolSize:5,itemStyle:{{color:'#8b5cf6'}},lineStyle:{{type:'dotted'}}}}
    ]
  }});
}})();

// 6 再平衡
(function(){{
  const d=D.rb;
  echarts.init(document.getElementById('c6')).setOption({{
    ...base, legend:{{top:0}}, grid:{{left:56,right:56,top:40,bottom:70}},
    tooltip:{{trigger:'axis'}},
    xAxis:{{type:'category',data:d.labels,axisLabel:{{rotate:32,fontSize:10,interval:0}}}},
    yAxis:[{{type:'value',name:'%',max:40,axisLabel:{{formatter:'{{value}}%'}}}}],
    series:[
      {{name:'年化收益',type:'bar',data:d.ann,itemStyle:{{color:'#b91c1c'}},barMaxWidth:24,label:{{show:true,position:'top',formatter:'{{c}}%',fontSize:10}}}},
      {{name:'最大回撤(绝对值)',type:'bar',data:d.dd.map(v=>Math.abs(v)),itemStyle:{{color:'#15803d'}},barMaxWidth:24,label:{{show:true,position:'top',formatter:'{{c}}%',fontSize:10}}}}
    ]
  }});
}})();

// 7 加仓
(function(){{
  const d=D.ap;
  echarts.init(document.getElementById('c7')).setOption({{
    ...base, legend:{{top:0,textStyle:{{fontSize:11}}}}, grid:{{left:56,right:30,top:44,bottom:56}},
    tooltip:{{trigger:'axis'}},
    xAxis:{{type:'category',data:d.labels,axisLabel:{{fontSize:10,interval:0}}}},
    yAxis:[{{type:'value',name:'%',axisLabel:{{formatter:'{{value}}%'}}}}],
    series:[
      {{name:'36月总收益均值',type:'bar',data:d.ret,itemStyle:{{color:'#2563eb'}},barMaxWidth:34,label:{{show:true,position:'top',formatter:'{{c}}%',fontSize:10}}}},
      {{name:'平均最大回撤(绝对值)',type:'line',data:d.dd.map(v=>Math.abs(v)),symbolSize:7,itemStyle:{{color:'#dc2626'}},label:{{show:true,position:'top',formatter:'{{c}}%',fontSize:10}}}},
      {{name:'跑赢一次性占比',type:'line',data:d.win,symbolSize:6,itemStyle:{{color:'#f59e0b'}},connectNulls:true,label:{{show:true,position:'bottom',formatter:'{{c}}%',fontSize:10}}}}
    ]
  }});
}})();

// 8 单标的择时
(function(){{
  const d=D.timing;
  echarts.init(document.getElementById('c8')).setOption({{
    ...base, grid:{{left:56,right:30,top:30,bottom:60}},
    tooltip:{{trigger:'axis'}},
    xAxis:{{type:'category',data:d.labels,axisLabel:{{rotate:22,fontSize:11,interval:0}}}},
    yAxis:{{type:'value',name:'年化 %',min:-1.5,axisLabel:{{formatter:'{{value}}%'}}}},
    series:[{{type:'bar',data:d.ann.map(v=>({{value:v,itemStyle:{{color:v>=4.95?'#b91c1c':'#64748b'}}}})),barMaxWidth:34,
      label:{{show:true,position:'top',formatter:'{{c}}%',fontSize:11}},
      markLine:{{symbol:'none',data:[{{yAxis:5.0}}],lineStyle:{{color:'#b91c1c',type:'dashed'}},label:{{formatter:'买入持有 5.0%',position:'insideEndTop'}}}}}}]
  }});
}})();

{JS_NEW}
// 表格筛选
const cats=[...new Set([...document.querySelectorAll('#tbl tbody tr')].map(tr=>tr.dataset.cat))];
let curCat='全部', curQ='全部';
function fill(el,arr,key,first){{
  el.innerHTML=''; [first,...arr].forEach(v=>{{
    const b=document.createElement('div'); b.className='chip'+(v===first?' on':''); b.textContent=v;
    b.onclick=()=>{{ el.querySelectorAll('.chip').forEach(x=>x.classList.remove('on')); b.classList.add('on');
      if(key==='cat') curCat=v; else curQ=v; apply(); }};
    el.appendChild(b);
  }});
}}
function apply(){{
  document.querySelectorAll('#tbl tbody tr').forEach(tr=>{{
    const okC = curCat==='全部' || tr.dataset.cat===curCat;
    const okQ = curQ==='全部' || tr.dataset.q===curQ;
    tr.style.display = okC && okQ ? '' : 'none';
  }});
}}
fill(document.getElementById('chipsCat'), cats, 'cat', '全部');
fill(document.getElementById('chipsQ'), ['是','部分','否'], 'q', '全部');
</script></body></html>"""

outp = os.path.join(HERE, "交易准则验证_看板.html")
open(outp, "w", encoding="utf-8").write(HTML)
print("written", outp, len(HTML))
