#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
5 个模板（T1~T5）+ 12 个现有策略的配置。
信号一律在信号日收盘（前复权价）计算，次日开盘由 vq_exec.Portfolio 按 Vibe-Quant 口径执行。
"""
from datetime import date

import numpy as np
import pandas as pd

import vq_core

BENCH = "510300"

INDUSTRY_21 = ["516950", "515880", "515790", "515220", "515210", "515050", "515030", "512880", "512800",
               "512690", "512660", "512400", "512200", "512170", "512010", "159998", "159996", "159995",
               "159869", "159865", "159745"]

# ------------------------------------------------------------------ 模板参数表
TEMPLATES = {
    "T1": "RSI 超跌反转（超跌买入、反弹/止盈/超时退出）",
    "T2": "截面动量轮动 TOP-K（相对排名或绝对动量门槛）",
    "T3": "股债比 z-score / 相对强弱二值切换",
    "T4": "固定比例·离散权重重平衡（定期回到目标权重）",
    "T5": "多资产动量 + 固定风险预算（多腿并行）",
}


def vq_pairs(days, start, end, freq):
    """VQ signal_dates 的本地版：额外保证窗口内首个交易日尝试建仓。"""
    start_d, end_d = date.fromisoformat(start), date.fromisoformat(end)
    win = [d for d in days if start_d <= d <= end_d]
    if not win:
        return []
    pairs = []
    day_number = 0
    for i in range(1, len(days)):
        prev, cur = days[i - 1], days[i]
        if cur < win[0] or cur > end_d:
            continue
        if freq == "daily":
            hit = True
        elif freq == "weekly":
            hit = cur.isocalendar()[:2] != prev.isocalendar()[:2]
        elif freq == "monthly":
            hit = (cur.year, cur.month) != (prev.year, prev.month)
        else:
            hit = day_number % int(freq) == 0
        day_number += 1
        if hit:
            pairs.append((prev, cur))
    if not pairs or pairs[0][1] != win[0]:
        # 找到 win[0] 的前一交易日
        idx = days.index(win[0])
        pairs.insert(0, (days[idx - 1], win[0]))
    return pairs


def _rsi(s: pd.Series, n: int) -> pd.Series:
    d = s.diff()
    up = d.clip(lower=0.0)
    dn = (-d).clip(lower=0.0)
    au = up.ewm(alpha=1.0 / n, adjust=False).mean()
    ad = dn.ewm(alpha=1.0 / n, adjust=False).mean()
    return 100.0 * au / (au + ad)


class SpecEngine:
    def __init__(self, spec):
        self.spec = spec
        self.start = spec["start"]
        self.end = spec.get("end", "2026-12-31")
        codes = list(dict.fromkeys(spec["pool"] + [BENCH]))
        self.days = vq_core.calendar(codes)
        self.adj = vq_core.adj_close_frame(codes, self.days)
        self.idx = {d: i for i, d in enumerate(self.days)}
        self.pairs = vq_pairs(self.days, self.start, self.end, spec["freq"])
        self.tpl = spec["template"]
        self.p = spec["params"]

    # ---------- 工具 ----------
    def row(self, frame, sig, code):
        return frame.at[pd.Timestamp(sig), code]

    def last_valid(self, series: pd.Series, sig):
        s = series.loc[:pd.Timestamp(sig)]
        s = s.dropna()
        return s.iloc[-1] if len(s) else np.nan

    # ---------- 各模板 ----------
    def t1(self):
        p, pool = self.p, self.spec["pool"]
        if p.get("mode") == "reversal":
            return self.t1_reversal()
        fast = {c: _rsi(self.adj[c], p.get("rsi_fast", 6)) for c in pool}
        slow = {c: _rsi(self.adj[c], p["rsi_slow"]) for c in pool}
        bench_ma = None
        if p.get("market"):
            bc, bn = p["market"]
            bench_ma = self.adj[bc].rolling(bn).mean()
        cash = p.get("cash_etf")
        k = p["k"]
        hold = {}          # code -> (entry_idx, entry_adj)
        out = []
        last_w = None
        for sig, ex in self.pairs:
            i = self.idx[sig]
            # 退出
            for c in list(hold):
                e_idx, e_px = hold[c]
                px = self.adj.at[pd.Timestamp(sig), c]
                if np.isnan(px):
                    continue
                gain = px / e_px - 1
                days_held = i - e_idx
                if p.get("tp") is not None and gain >= p["tp"]:
                    del hold[c]
                elif p.get("max_hold") is not None and days_held >= p["max_hold"]:
                    del hold[c]
                elif p.get("rsi_exit") is not None and fast[c].loc[:pd.Timestamp(sig)].iloc[-1] >= p["rsi_exit"]:
                    del hold[c]
            # 新开仓
            room = k - len(hold)
            market_ok = True
            if p.get("market"):
                bc, bn = p["market"]
                bench_now = self.last_valid(self.adj[bc], sig)
                ma_now = self.last_valid(bench_ma, sig)
                market_ok = (bench_now < ma_now) if p.get("market_below", True) else (bench_now > ma_now)
            if room > 0 and market_ok:
                cand = []
                for c in pool:
                    if c in hold:
                        continue
                    r = slow[c].loc[:pd.Timestamp(sig)].iloc[-1]
                    if np.isnan(r):
                        continue
                    if p.get("entry") is not None and r >= p["entry"]:
                        continue
                    cand.append((r, c))
                cand.sort()
                for r, c in cand[:room]:
                    px = self.adj.at[pd.Timestamp(sig), c]
                    if np.isnan(px):
                        continue
                    hold[c] = (i, px)
            if hold:
                w = {c: 1.0 / k for c in hold}
            else:
                w = {cash: 1.0} if cash else {}
            if w != last_w:
                out.append((sig, ex, w))
                last_w = w
        return out

    def t1_reversal(self):
        """T1 变体：T-1 单日跌幅超阈值买入（等权 1/k，现金补足），反弹/超时退出（原油商品轮动）"""
        p, pool = self.p, self.spec["pool"]
        k = p["k"]
        cash = p.get("cash_etf")
        r1 = {c: self.adj[c] / self.adj[c].shift(1) - 1 for c in pool}
        fma = p.get("filter_ma")
        ma = {c: self.adj[c].rolling(fma).mean() for c in pool} if fma else {}
        hold = {}
        out, last_w = [], None
        for sig, ex in self.pairs:
            i = self.idx[sig]
            ts = pd.Timestamp(sig)
            for c in list(hold):
                e_idx, e_px = hold[c]
                px = self.adj.at[ts, c]
                if np.isnan(px):
                    continue
                if ma and p.get("exit_ma"):
                    mm = ma[c].loc[:ts].iloc[-1]
                    if not np.isnan(mm) and px < mm:
                        del hold[c]
                        continue
                v1 = r1[c].loc[:ts].iloc[-1]
                if p.get("exit_up") is not None and not np.isnan(v1) and v1 >= p["exit_up"]:
                    del hold[c]
                elif p.get("tp") is not None and px / e_px - 1 >= p["tp"]:
                    del hold[c]
                elif p.get("max_hold") is not None and i - e_idx >= p["max_hold"]:
                    del hold[c]
            room = k - len(hold)
            if room > 0:
                cand = []
                for c in pool:
                    if c in hold:
                        continue
                    v = r1[c].loc[:ts].iloc[-1]
                    if np.isnan(v) or v > -p["drop"]:
                        continue
                    if ma:
                        mm = ma[c].loc[:ts].iloc[-1]
                        px0 = self.adj.at[ts, c]
                        if np.isnan(mm) or np.isnan(px0) or px0 < mm:
                            continue
                    cand.append((v, c))
                cand.sort()
                for v, c in cand[:room]:
                    px = self.adj.at[ts, c]
                    if np.isnan(px):
                        continue
                    hold[c] = (i, px)
            if hold:
                w = {c: 1.0 / k for c in hold}
                if len(hold) < k and cash:
                    w[cash] = 1.0 - len(hold) / k
            else:
                w = {cash: 1.0} if cash else {}
            if w != last_w:
                out.append((sig, ex, w))
                last_w = w
        return out

    def t2(self):
        p, pool = self.p, self.spec["pool"]
        lb = p["lookback"]
        topk = p["topk"]
        mode = p.get("mode", "relative")
        cash = p.get("cash_etf")
        ret = {c: self.adj[c] / self.adj[c].shift(lb) - 1 for c in pool}
        out, last_w = [], None
        for sig, ex in self.pairs:
            vals = {}
            for c in pool:
                r = ret[c].loc[:pd.Timestamp(sig)].iloc[-1]
                if not np.isnan(r):
                    vals[c] = r
            ranked = sorted(vals.items(), key=lambda kv: (-kv[1], kv[0]))
            if mode == "absolute":
                picks = [c for c, r in ranked[:topk] if r > p.get("threshold", 0.0)]
            else:
                picks = [c for c, _ in ranked[:topk]]
                if p.get("defensive") and picks and all(vals[c] < 0 for c in picks):
                    picks = [p["defensive"]]
            if picks:
                w = {c: 1.0 / len(picks) for c in picks}
            else:
                w = {cash: 1.0} if cash else {}
            if w != last_w:
                out.append((sig, ex, w))
                last_w = w
        return out

    def t3(self):
        p = self.p
        s, b = p["stock"], p["bond"]
        mode = p["mode"]
        out = []
        if mode == "ratio_z":
            r = self.adj[s] / self.adj[b]
            ma = r.rolling(p["window"]).mean()
            sd = r.rolling(p["window"]).std()
            z = (r - ma) / sd
            holding = b
            last_w = None
            for sig, ex in self.pairs:
                zz = z.loc[:pd.Timestamp(sig)].iloc[-1]
                if np.isnan(zz):
                    continue
                if holding == b and zz <= -p["entry_z"]:
                    holding = s
                elif holding == s and zz >= p["exit_z"]:
                    holding = b
                w = {holding: 1.0}
                if w != last_w:
                    out.append((sig, ex, w))
                    last_w = w
        else:
            lb = p["lookback"]
            rs = (self.adj[s] / self.adj[s].shift(lb) - 1) - (self.adj[b] / self.adj[b].shift(lb) - 1)
            state, last_w = None, None
            for sig, ex in self.pairs:
                v = rs.loc[:pd.Timestamp(sig)].iloc[-1]
                if np.isnan(v):
                    continue
                holding = s if v > 0 else b
                w = {holding: 1.0}
                if w != last_w:
                    out.append((sig, ex, w))
                    last_w = w
        return out

    def t4(self):
        p = self.p
        out = []
        if p.get("dynamic") == "triple_momentum":
            risk, bond = p["risk"], p["bond"]
            lb = p["lookback"]
            mom = {c: self.adj[c] / self.adj[c].shift(lb) - 1 for c in risk + bond}
            for sig, ex in self.pairs:
                picks = {}
                for grp in (risk, bond):
                    best = max(((mom[c].loc[:pd.Timestamp(sig)].iloc[-1], c) for c in grp), key=lambda t: (t[0], t[1]))
                    if not np.isnan(best[0]) and best[0] > 0:
                        picks[best[1]] = 0.5
                # 两组都为正 → 各 50%；只有一组为正 → 该组 100%
                if len(picks) == 1:
                    picks = {list(picks)[0]: 1.0}
                out.append((sig, ex, picks))
        else:
            w0 = dict(p["weights"])
            for sig, ex in self.pairs:
                out.append((sig, ex, dict(w0)))
        return out

    def t5(self):
        p = self.p
        lb = p["lookback"]
        ru = p["risk_universe"]
        mom = {c: self.adj[c] / self.adj[c].shift(lb) - 1 for c in ru}
        out = []
        for sig, ex in self.pairs:
            vals = {c: mom[c].loc[:pd.Timestamp(sig)].iloc[-1] for c in ru}
            vals = {c: v for c, v in vals.items() if not np.isnan(v)}
            w = dict(p.get("legs", {}))
            if vals:
                best = max(vals.items(), key=lambda kv: (kv[1], kv[0]))
                if best[1] > 0:
                    w[best[0]] = w.get(best[0], 0.0) + p["risk_weight"]
                else:
                    w[p["defensive"]] = w.get(p["defensive"], 0.0) + p["risk_weight"]
            else:
                w[p["defensive"]] = w.get(p["defensive"], 0.0) + p["risk_weight"]
            out.append((sig, ex, w))
        return out

    def build(self):
        fn = {"T1": self.t1, "T2": self.t2, "T3": self.t3, "T4": self.t4, "T5": self.t5}[self.tpl]
        return fn()


# ------------------------------------------------------------------ 12 个策略
SPECS = [
    dict(id="S01", name="行业轮动（高收益）", author="重庆松哥门面", template="T1",
         pool=INDUSTRY_21, freq="daily", start="2021-12-14", end="2026-12-31",
         params=dict(k=2, rsi_fast=6, rsi_slow=24, entry=30, tp=0.03, max_hold=30, rsi_exit=None,
                     market=(BENCH, 20), market_below=True, cash_etf="511880"),
         platform=dict(total=2.9825, annual=0.3148, mdd=-0.0910, sharpe=1.651, vol=0.1561,
                       window="2021-12-14~2026-12-31", src="平台披露"),
         replay="行业轮动高收益_调仓明细.csv"),
    dict(id="S02", name="鹏华盛世创新择时", author="大雪人", template="T3",
         pool=["160613", "511260"], freq="daily", start="2017-09-01", end="2026-12-31",
         params=dict(mode="rel_strength", stock="160613", bond="511260", lookback=5),
         platform=dict(total=209.5572, annual=0.3446, mdd=-0.2846, sharpe=1.318, vol=None,
                       window="2008-12-08~2026-12-29", src="平台披露"),
         replay="timing_events_transcribed.csv"),
    dict(id="S03", name="⭐A 纳指择时3.0（高收益）", author="重庆松哥门面", template="T1",
         pool=["513100"], freq="daily", start="2015-10-30", end="2026-12-31",
         params=dict(k=1, rsi_fast=6, rsi_slow=6, entry=25, tp=0.06, max_hold=5, rsi_exit=70,
                     market=None, cash_etf=None),
         platform=dict(total=21.9447, annual=0.3237, mdd=-0.2243, sharpe=1.711, vol=0.1543,
                       window="2015-10-30~2026-12-29", src="平台披露"),
         replay="nasdaq30_timing_legs.csv"),
    dict(id="S04", name="简单高效全球资产轮动优化版", author="慢即是快666", template="T2",
         pool=["159915", "160723", "513100", "162411", "159920", "515450", "515900", "161716"],
         freq="daily", start="2020-05-25", end="2026-12-31",
         params=dict(lookback=3, topk=1, mode="relative"),
         platform=dict(total=57.8592, annual=0.8537, mdd=-0.1818, sharpe=2.143, vol=0.2956,
                       window="2020-05-25~2026-12-30", src="平台披露"),
         replay="global_rotation_events.csv"),
    dict(id="S05", name="中证银行-创业板50轮动-优化", author="新年养个红霸虎", template="T2",
         pool=["512730", "159949", "516160", "511020"], freq="daily", start="2020-08-27", end="2026-12-31",
         params=dict(lookback=5, topk=1, mode="relative"),
         platform=dict(total=10.0074, annual=0.4342, mdd=-0.1225, sharpe=1.701, vol=0.2070,
                       window="2020-08-27~2026-12-30", src="平台披露"),
         replay="strategy5_series1_events.csv"),
    dict(id="S06", name="SP0001-3.0国泰商品", author="无术@", template="T2",
         pool=["160216", "161716"], freq="weekly", start="2016-06-01", end="2026-12-31",
         params=dict(lookback=10, topk=1, mode="relative"),
         platform=dict(total=11.5654, annual=0.2701, mdd=-0.0986, sharpe=1.642, vol=0.1337,
                       window="2016-06-01~2026-12-30", src="平台披露"),
         replay="strategy6_events.csv"),
    dict(id="S07", name="LD40-1.0纳豆红利轮动", author="无术@", template="T2",
         pool=["515450", "515100", "515080", "513100", "512890", "159985"], freq="weekly",
         start="2020-11-17", end="2026-12-31",
         params=dict(lookback=60, topk=1, mode="absolute", threshold=0.0),
         platform=dict(total=4.2615, annual=0.3119, mdd=-0.1182, sharpe=1.663, vol=0.1534,
                       window="2020-11-17~2026-12-30", src="平台披露"),
         replay="strategy7_legs.csv"),
    dict(id="S08", name="红利标普医疗轮动", author="慢即是快666", template="T2",
         pool=["515100", "515080", "512890", "161126", "161716"], freq="weekly",
         start="2021-07-13", end="2026-12-31",
         params=dict(lookback=10, topk=2, mode="relative"),
         platform=dict(total=2.9595, annual=0.2861, mdd=-0.0984, sharpe=2.047, vol=0.1123,
                       window="2021-07-13~2026-12-30", src="平台披露"),
         replay="strategy8_legs.csv"),
    dict(id="S09", name="三重动量稳健", author="KomorebiA", template="T4",
         pool=["518880", "513100", "511090", "161119"], freq="20", start="2023-11-10", end="2026-12-31",
         params=dict(dynamic="triple_momentum", risk=["518880", "513100"], bond=["511090", "161119"],
                     lookback=20),
         platform=dict(total=0.8806, annual=0.2228, mdd=-0.0820, sharpe=1.679, vol=0.1062,
                       window="2023-11-10~2026-12-30", src="平台披露"),
         replay="strategy9_legs.csv"),
    dict(id="S10", name="#*ZH01中证红利择时01", author="无术@", template="T3",
         pool=["515080", "161716"], freq="weekly", start="2020-03-27", end="2026-12-31",
         params=dict(mode="ratio_z", stock="515080", bond="161716", window=60, entry_z=1.0, exit_z=1.0),
         platform=dict(total=2.3479, annual=0.1956, mdd=-0.0837, sharpe=1.798, vol=0.0855,
                       window="2020-03-27~2026-12-30", src="平台披露"),
         replay="strategy10_events.csv"),
    dict(id="S11", name="四维轮动（55债/15红利/15纳指/15黄金）", author="网传策略", template="T4",
         pool=["511260", "512890", "513100", "518880"], freq="monthly", start="2019-01-18", end="2026-12-31",
         params=dict(weights={"511260": 0.55, "512890": 0.15, "513100": 0.15, "518880": 0.15}),
         platform=dict(total=None, annual=0.1084, mdd=-0.0601, sharpe=1.264, vol=None,
                       window="2019-01~2026-12（网传）", src="网传披露"),
         replay=None),
    dict(id="S12", name="浙商多资产ETF轮动（风险50/纳指37.5/黄金12.5）", author="浙商证券研报", template="T5",
         pool=["510300", "510500", "159915", "512890", "511010", "513100", "518880"], freq="monthly",
         start="2019-01-18", end="2026-12-31",
         params=dict(risk_universe=["510300", "510500", "159915", "512890"], lookback=20,
                     risk_weight=0.50, legs={"513100": 0.375, "518880": 0.125}, defensive="511010",
                     topk=1),
         platform=dict(total=None, annual=0.2074, mdd=-0.1013, sharpe=None, vol=None,
                       window="研报窗口未披露", src="网传披露"),
         replay=None),
]
