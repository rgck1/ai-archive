# -*- coding: utf-8 -*-
"""汇总 12 只策略的对账总表 → 十二策略_对账总表.csv / _oil2/batch_payload.json"""
import json
from pathlib import Path
import pandas as pd

ROOT = Path(".")
PLAT = {  # 平台披露：年化/回撤/夏普/基准年化/发布日/模型
 "OIL": dict(name="原油商品轮动", author="量化交易员", model="轮动策略", pub="2020-07-20", ann=25.78, mdd=-15.09, sharpe=1.234, bench=3.39, p0="2017-03-15", p1="2026-12-31"),
 "B01": dict(name="创业板涨幅动量策略", author="量化交易员", model="择时策略", pub="2020-03-12", ann=20.03, mdd=-25.50, sharpe=0.854, bench=19.31, p0="2012-01-10", p1="2026-12-31"),
 "B02": dict(name="2024", author="花开花落", model="轮动策略", pub="2025-05-16", ann=74.42, mdd=-36.39, sharpe=1.937, bench=0.00, p0="2024-01-02", p1="2026-12-31"),
 "B03": dict(name="#NY02-2.0纳指原油", author="无术@", model="轮动策略", pub="2025-06-01", ann=43.60, mdd=-20.24, sharpe=1.615, bench=0.00, p0="2017-06-12", p1="2026-12-31"),
 "B04": dict(name="简单轮动就够", author="ETF老渔民", model="轮动策略", pub="2024-03-06", ann=74.16, mdd=-30.64, sharpe=1.789, bench=18.96, p0="2020-03-25", p1="2026-12-31"),
 "B05": dict(name="中证银行-创业板50轮动-优化", author="新年养个红霸虎", model="轮动策略", pub="2025-06-04", ann=43.35, mdd=-12.25, sharpe=1.699, bench=15.59, p0="2020-05-07", p1="2026-12-31"),
 "B06": dict(name="大资金容量宽基轮动-普通版", author="慢慢变富的旅程", model="轮动策略", pub="2024-04-17", ann=61.37, mdd=-32.46, sharpe=1.594, bench=22.32, p0="2020-03-25", p1="2026-12-31"),
 "B07": dict(name="财富福鑫定开混合择时", author="大雪山", model="择时策略", pub="2026-01-13", ann=49.21, mdd=-30.11, sharpe=1.528, bench=0.00, p0="2017-12-29", p1="2026-12-31"),
 "B08": dict(name="跨境轮动★无优化7", author="大智若鱼", model="轮动策略", pub="2024-12-18", ann=32.04, mdd=-10.81, sharpe=1.709, bench=0.00, p0="2019-09-19", p1="2026-12-30"),
 "B09": dict(name="神奇九转策略", author="ETF之家", model="择时策略", pub="2026-11-15", ann=8.09, mdd=-40.38, sharpe=0.379, bench=3.66, p0="2012-06-13", p1="2026-12-31"),
 "B10": dict(name="轮动调仓B+", author="yancey", model="轮动策略", pub="2025-03-07", ann=98.78, mdd=-30.75, sharpe=2.119, bench=32.97, p0="2020-05-15", p1="2026-12-31"),
 "B11": dict(name="趋に势轮动（涨幅版）~优化版".replace("に", ""), author="重庆松哥门面", model="轮动策略", pub="2025-12-16", ann=86.95, mdd=-20.75, sharpe=2.023, bench=8.96, p0="2020-04-23", p1="2026-12-31"),
 "B12": dict(name="金纳油创豆恒r（每日优化版）", author="重庆松哥门面", model="轮动策略", pub="2025-12-13", ann=113.15, mdd=-20.65, sharpe=2.559, bench=0.00, p0="2022-11-01", p1="2026-12-31"),
 "B13": dict(name="金纳油创 61-17", author="重庆松哥门面", model="轮动策略", pub="2026-06-11", ann=54.93, mdd=-27.88, sharpe=1.781, bench=23.84, p0="2017-07-31", p1="2026-12-31"),
 "B14": dict(name="常持4只", author="基情飞阳", model="资产配置策略", pub="2026-11-24", ann=17.38, mdd=-7.86, sharpe=1.299, bench=12.05, p0="2022-07-06", p1="2026-12-31"),
}
det = json.load(open("_oil2/details2.json", encoding="utf-8"))
DET = {"B01": "d04", "B02": "d06", "B03": "d10", "B04": "d14", "B05": "d18", "B06": "d22",
       "B07": "d26", "B08": "d30", "B09": "d36", "B10": "d39", "B11": "d43", "B12": "d47",
       "B13": "d50", "B14": "d54"}
OIL_META = dict(nprod=5, freq=22, cap="<10万", n_codes=6)
# 平台详情页里的 产品数/频率/容量（从详情页文本提取，手工校核）
STATS = {"B01": (2, 5, "<10亿"), "B02": (20, 61, "<100万"), "B03": (2, 21, "<100万"),
         "B04": (6, 21, "<60万"), "B05": (2, 24, "<100万"), "B06": (5, 19, "<600万"),
         "B07": (2, 19, "<100万"), "B08": (13, 93, "<7万"), "B09": (2, 4, "<9亿"),
         "B10": (7, 23, "<500万"), "B11": (8, 24, "<500万"), "B12": (8, 38, "<70万"),
         "B13": (4, 23, "<70万"), "B14": (4, 4, "<1亿")}

rep = pd.read_csv("十二策略_记录重放.csv").set_index("sid")
rec = pd.read_csv("_oil2/records_assembled.csv", parse_dates=["date"], dtype={"code": str})

rows = []
for sid, p in PLAT.items():
    nprod, freq, cap = (STATS.get(sid) or (5, 22, "<10万"))
    base = dict(sid=sid, 策略=p["name"], 作者=p["author"], 模型=p["model"], 发布日=p["pub"],
                平台年化=p["ann"], 平台回撤=p["mdd"], 平台夏普=p["sharpe"], 基准年化=p["bench"],
                平台区间=f'{p["p0"]}~{p["p1"]}', 产品数=nprod, 调仓频率=freq, 资金容量=cap)
    if sid in rep.index:
        r = rep.loc[sid]
        g = rec[rec.sid == sid]
        base.update(dict(记录起点=str(g.date.min().date()), 记录终点=str(g.date.max().date()),
                         调仓日数=int(r.n_dates), 腿数=int(r.n_legs), 标的数=int(r.n_codes),
                         重放窗口=f"{r.start}~{r['end']}", 重放天数=int(r.days),
                         VQ年化=round(r.vq_annual * 100, 1), VQ累计=round(r.vq_total * 100, 1),
                         VQ回撤=round(r.vq_mdd * 100, 1), VQ夏普=round(r.vq_sharpe, 2),
                         理想年化=round(r.ideal_annual * 100, 1), 理想回撤=round(r.ideal_mdd * 100, 1),
                         理想夏普=round(r.ideal_sharpe, 2), 换手=round(r.vq_turnover, 1),
                         成交=int(r.trades), 未成交=int(r.unfilled)))
        v, i, a = base["VQ年化"], base["理想年化"], base["平台年化"]
        pos = "低于VQ" if a < v else ("介于VQ与理想" if a <= i else "高于理想")
        base["平台位置"] = pos
        base["损耗pp"] = round(i - v, 1)
    else:
        base.update({k: None for k in ["记录起点", "记录终点", "调仓日数", "腿数", "标的数", "重放窗口", "VQ年化", "VQ累计",
                                      "VQ回撤", "VQ夏普", "理想年化", "理想回撤", "理想夏普", "换手", "成交", "未成交", "平台位置", "损耗pp"]})
        base["备注"] = "调仓历史截图为缩略图，记录不可读"
    rows.append(base)
out = pd.DataFrame(rows)
out.to_csv("十二策略_对账总表.csv", index=False, encoding="utf-8-sig")
print(out[["sid", "策略", "平台年化", "VQ年化", "理想年化", "平台位置", "平台回撤", "VQ回撤"]].to_string(index=False))
