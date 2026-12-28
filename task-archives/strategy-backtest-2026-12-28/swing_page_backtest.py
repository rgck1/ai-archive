#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
投资台「波段操作」页面现行规则的可复现回测 + 与游资/经典策略结合改造验证
- 规则真源：D:/我的工作台/投资工作台_full/src/server.py::_swing_plan (line 4751)
  与常量 _SWING_* (4529-4575)、_vol_stop_dd (4535)
- 数据/成本口径：与 hotmoney_style_backtest.py 完全一致（2824只主板qfq、2021-01-04~2026-12-24、
  T日收盘信号/T+1开盘成交、佣金0.025%最低5元+滑点0.05%/边+印花税0.1%）
- 输出：swing_page_results/
"""
from __future__ import annotations
import sys, time, json
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, "D:/新建文件夹/2026-12-18-21-58-36")
import hotmoney_style_backtest as H
import hotmoney_x_classic_backtest as X

ROOT = Path("D:/新建文件夹/2026-12-18-21-58-36")
OUT = ROOT / "swing_page_results"
OUT.mkdir(exist_ok=True)


def build_swing_features(p: pd.DataFrame) -> pd.DataFrame:
    """严格复刻 server.py 的 sigma20/ma60/mom20 与 _swing_plan 的三个关键价位。"""
    p = p.sort_values(["code", "date"]).copy()
    g = p.groupby("code", sort=False)
    p["ret1"] = p["close"].groupby(p["code"], sort=False).pct_change()
    p["sigma20"] = g["ret1"].transform(lambda s: s.rolling(20, min_periods=20).std(ddof=1))
    p["ma60"] = g["close"].transform(lambda s: s.rolling(60, min_periods=60).mean())
    p["close_20ago"] = g["close"].shift(20)
    p["mom20"] = p["close"] / p["close_20ago"] - 1.0
    sd = p["ma20"] * p["sigma20"]                 # server.py: sd = ma20 * sigma20
    p["sw_sd"] = sd
    p["sw_lo2"] = p["ma20"] - 2.0 * sd            # 出手下沿 MA20-2σ
    p["sw_lo2_1s"] = p["ma20"] - 1.0 * sd
    p["sw_lo2_25s"] = p["ma20"] - 2.5 * sd
    p["sw_target"] = p["ma20"] + 2.0 * sd
    p["sw_stop"] = np.minimum(p["ma20"] - 2.5 * sd, p["sw_lo2"] * (1 - 0.06))
    p["sw_dd"] = (6.0 * p["sigma20"]).clip(0.10, 0.25)  # 波动率自适应硬止损
    p["sw_rr"] = (p["sw_target"] - p["sw_lo2"]) / (p["sw_lo2"] - p["sw_stop"]).replace(0, np.nan)
    return p


# 各变体：入场过滤 + 出场规则
VARIANTS = {
    "W0_页面现行": dict(buy_col="sw_lo2", need_ma60=True, need_mom=True, need_rr=True,
                       need_vol=None, extra=None, gate=None, exit_mode="swing", maxbar=60),
    "W1_去盈亏比门槛": dict(buy_col="sw_lo2", need_ma60=True, need_mom=True, need_rr=False,
                         need_vol=None, extra=None, gate=None, exit_mode="swing", maxbar=60),
    "W2_去MA60门槛": dict(buy_col="sw_lo2", need_ma60=False, need_mom=True, need_rr=True,
                        need_vol=None, extra=None, gate=None, exit_mode="swing", maxbar=60),
    "W3_去动量门槛": dict(buy_col="sw_lo2", need_ma60=True, need_mom=False, need_rr=True,
                        need_vol=None, extra=None, gate=None, exit_mode="swing", maxbar=60),
    "W4_买点放宽至1σ": dict(buy_col="sw_lo2_1s", need_ma60=True, need_mom=True, need_rr=True,
                          need_vol=None, extra=None, gate=None, exit_mode="swing", maxbar=60),
    "W5_买点收紧至2.5σ": dict(buy_col="sw_lo2_25s", need_ma60=True, need_mom=True, need_rr=True,
                            need_vol=None, extra=None, gate=None, exit_mode="swing", maxbar=60),
    "W6_固定持有20日": dict(buy_col="sw_lo2", need_ma60=True, need_mom=True, need_rr=True,
                          need_vol=None, extra=None, gate=None, exit_mode="hold", maxbar=20),
    "W7_固定持有60日": dict(buy_col="sw_lo2", need_ma60=True, need_mom=True, need_rr=True,
                          need_vol=None, extra=None, gate=None, exit_mode="hold", maxbar=60),
    "W8_仅布林上轨止盈": dict(buy_col="sw_lo2", need_ma60=True, need_mom=True, need_rr=True,
                           need_vol=None, extra=None, gate=None, exit_mode="boll", maxbar=60),
    "W9_叠加情绪趋势闸门G6": dict(buy_col="sw_lo2", need_ma60=True, need_mom=True, need_rr=True,
                              need_vol=None, extra=None, gate="G6", exit_mode="swing", maxbar=60),
    "W10_叠加放量确认1.5倍": dict(buy_col="sw_lo2", need_ma60=True, need_mom=True, need_rr=True,
                               need_vol=1.5, extra=None, gate=None, exit_mode="swing", maxbar=60),
    "W11_叠加缩量回踩": dict(buy_col="sw_lo2", need_ma60=True, need_mom=True, need_rr=True,
                          need_vol=None, extra="shrink", gate=None, exit_mode="swing", maxbar=60),
    "W12_叠加S7超跌反核": dict(buy_col="sw_lo2", need_ma60=True, need_mom=True, need_rr=True,
                            need_vol=None, extra="S7", gate=None, exit_mode="swing", maxbar=60),
    "W13_叠加RSI14超卖": dict(buy_col="sw_lo2", need_ma60=True, need_mom=True, need_rr=True,
                           need_vol=None, extra="rsi30", gate=None, exit_mode="swing", maxbar=60),
    "W14_S7∩RSI超卖+布林上轨": dict(buy_col="sw_lo2", need_ma60=True, need_mom=True, need_rr=True,
                                 need_vol=None, extra="S7_rsi30", gate=None, exit_mode="boll", maxbar=60),
}


def gen_swing_signals(p, daily, cfg):
    m = (p["date"] >= pd.Timestamp(H.EVAL_START)) & (p["date"] < pd.Timestamp(H.EVAL_END)) & \
        (p["amount"] >= 1e7) & (p[cfg["buy_col"]].notna()) & (p["sigma20"].notna()) & \
        (p["ma60"].notna()) & (p["volume"] > 0)
    m = m & (p["close"] <= p[cfg["buy_col"]])
    if cfg["need_ma60"]:
        m = m & (p["close"] >= p["ma60"])
    if cfg["need_mom"]:
        m = m & (p["mom20"] >= -0.03)
    if cfg["need_rr"]:
        m = m & (p["sw_rr"] >= 2.0)
    if cfg["need_vol"]:
        m = m & (p["vol_ratio20"] >= cfg["need_vol"])
    ex = cfg["extra"]
    if ex == "shrink":
        m = m & (p["volume"] < p["vol_ma5"])
    elif ex == "S7":
        m = m & (p["ret5"] <= -0.08) & (p["pctChg"] <= -3.0) & (p["vol_ratio20"] >= 2.5)
    elif ex == "rsi30":
        m = m & (p["rsi14"] < 30)
    elif ex == "S7_rsi30":
        m = m & (p["ret5"] <= -0.08) & (p["pctChg"] <= -3.0) & \
            (p["vol_ratio20"] >= 2.5) & (p["rsi14"] < 30)
    if cfg["gate"] == "G6":
        g6 = set(daily.index[(daily["sh_close"] > daily["sh_ma20"]) &
                             (daily["emo_state"] == "hot")])
        m = m & p["date"].isin(g6)
    return sorted(set(zip(p.loc[m, "date"], p.loc[m, "code"])))


def make_evaluator(p, daily):
    groups = {}
    for code, g in p.groupby("code", sort=False):
        g = g.sort_values("date")
        groups[code] = dict(
            dates=g["date"].values, open=g["open"].values, close=g["close"].values,
            ma60=g["ma60"].values, target=g["sw_target"].values, dd=g["sw_dd"].values,
            gap=g["open_gap"].values, vol=g["volume"].values,
            pos={d: i for i, d in enumerate(g["date"].values)})
    nom = 10000.0

    def evaluate(name, signals, cfg, slip=H.SLIP):
        rows = []
        for sig_date, code in signals:
            gd = groups.get(code)
            if gd is None or sig_date not in gd["pos"]:
                continue
            b = gd["pos"][sig_date] + 1
            n = len(gd["dates"])
            if b >= n or gd["vol"][b] <= 0:
                continue
            gap = gd["gap"][b]
            if np.isnan(gap) or gap >= 0.097 or gap <= -0.097:
                continue
            buy_raw = float(gd["open"][b])
            buy_px = buy_raw * (1 + slip)
            sell_idx, reason = None, None
            mode = cfg["exit_mode"]
            maxbar = cfg["maxbar"]
            if mode == "hold":
                sell_idx, reason = min(b + maxbar, n - 1), "hold_limit"
            else:
                for k in range(b + 1, min(n, b + maxbar + 1)):
                    # 仅用 k-1 日及之前收盘判定，k 日开盘成交（无未来函数，与 SwingSim 一致）
                    px = float(gd["close"][k - 1])
                    pnl = px / buy_raw - 1.0
                    dd = gd["dd"][k - 1]
                    ma60 = gd["ma60"][k - 1]
                    tgt = gd["target"][k - 1]
                    if mode == "swing":
                        if not np.isnan(dd) and pnl <= -dd:
                            sell_idx, reason = k, "hard_stop"; break
                        if not np.isnan(ma60) and px < ma60 and pnl <= -0.05:
                            sell_idx, reason = k, "break_ma60_stop"; break
                        if not np.isnan(ma60) and px < ma60:
                            sell_idx, reason = k, "break_ma60_trim"; break
                        if not np.isnan(tgt) and px > tgt and pnl >= 0.15:
                            sell_idx, reason = k, "boll_tp"; break
                    elif mode == "boll":
                        if not np.isnan(tgt) and px > tgt and pnl >= 0.15:
                            sell_idx, reason = k, "boll_tp"; break
                    sell_idx, reason = k, "hold_limit"
            if sell_idx is None or sell_idx >= n or gd["vol"][sell_idx] <= 0:
                continue
            sell_px = float(gd["open"][sell_idx]) * (1 - slip)
            gb = nom * (1 + slip)
            gs = nom * (sell_px / buy_px) * (1 - slip)
            fee = (max(H.MIN_COMM, gb * H.COMM_RATE) + gb * slip
                   + max(H.MIN_COMM, gs * H.COMM_RATE) + gs * slip + gs * H.STAMP)
            ret = (gs - gb - fee) / gb
            mkt = daily.loc[sig_date] if sig_date in daily.index else None
            rows.append(dict(code=code, sig_date=sig_date, buy_date=gd["dates"][b],
                             sell_date=gd["dates"][sell_idx], ret=ret, reason=reason,
                             hold_bars=sell_idx - b,
                             emo=mkt["emo_state"] if mkt is not None else "warm",
                             trend=mkt["trend"] if mkt is not None else "down",
                             year=sig_date.year,
                             split="IS" if sig_date <= X.IS_END else "OOS"))
        return pd.DataFrame(rows)
    return evaluate


def summarize(name, tr, n_raw, cfg):
    d = dict(name=name, raw_signals=n_raw, qualified=len(tr),
             buy_col=cfg.get("buy_col", ""), exit_mode=cfg.get("exit_mode", ""),
             maxbar=cfg.get("maxbar", np.nan))
    if len(tr) < 30:
        d.update({k: np.nan for k in ("avg_ret", "median_ret", "win_rate", "profit_factor",
                                      "t_stat", "avg_hold_bars", "trades_per_year",
                                      "pos_year_ratio", "is_avg", "oos_avg")})
        d.update(is_n=0, oos_n=0)
        return d
    r = tr["ret"]
    ir = tr.loc[tr["split"] == "IS", "ret"]
    or_ = tr.loc[tr["split"] == "OOS", "ret"]
    d.update(
        avg_ret=r.mean(), median_ret=r.median(), win_rate=(r > 0).mean(),
        profit_factor=r.clip(lower=0).sum() / max(1e-9, -r.clip(upper=0).sum()),
        t_stat=r.mean() / (r.std() / np.sqrt(len(r))) if r.std() > 0 else np.nan,
        avg_hold_bars=tr["hold_bars"].mean(), trades_per_year=len(tr) / 5.98,
        pos_year_ratio=(tr.groupby("year")["ret"].mean() > 0).mean(),
        is_n=len(ir), is_avg=ir.mean() if len(ir) else np.nan,
        oos_n=len(or_), oos_avg=or_.mean() if len(or_) else np.nan)
    return d


class SwingSim(H.Sim):
    """资金级组合模拟：沿用 H.Sim 的资金/撮合/成本，替换持仓风控为波段页规则。"""
    def __init__(self, p, daily, name, signals, mode="swing"):
        super().__init__(p, daily, name, signals)
        self.mode = mode

    def can_buy(self, row, gap):
        if row is None or row["volume"] <= 0 or np.isnan(row["open"]):
            return False, "no_data"
        return not (gap >= 0.097 or gap <= -0.097), "ok"

    def hold_days_limit(self):
        return 60

    def stop_loss(self):
        return None

    def run(self):
        cash = H.CAPITAL
        positions = {}
        equity, trades = [], []
        daily_signals = {}
        for d, c in self.signals:
            daily_signals.setdefault(d, []).append(c)
        pending = {}
        for today in self.dates:
            trow = self.by_date[today]
            mkt = self.daily.loc[today] if today in self.daily.index else None
            emo = mkt["emo_state"] if mkt is not None else "warm"
            trend = mkt["trend"] if mkt is not None else "down"
            # 卖出：先按昨日收盘风控标记（与页面一致：收盘判定→次日开盘执行）
            for code in list(positions.keys()):
                pos = positions[code]
                row = trow.loc[code] if code in trow.index else None
                if row is None or row["volume"] <= 0:
                    continue
                op = float(row["open"])
                reason = pos["exit_reason"] if pos["exit_pending"] else None
                if reason is None and pos["n_bar"] >= 60:
                    reason = "hold_limit"
                if reason:
                    sp = op * (1 - H.SLIP)
                    amt = pos["shares"] * sp
                    fee = max(H.MIN_COMM, amt * H.COMM_RATE) + amt * H.SLIP + amt * H.STAMP
                    cash += amt - fee
                    pnl = (sp - pos["entry_price"]) * pos["shares"] - pos["entry_fee"] - fee
                    trades.append(dict(code=code,
                                       sig_date=pos["sig_date"].strftime("%Y-%m-%d"),
                                       buy_date=pos["entry_date"].strftime("%Y-%m-%d"),
                                       sell_date=today.strftime("%Y-%m-%d"),
                                       ret=pnl / pos["gross"], reason=reason,
                                       hold_bars=pos["n_bar"], emo=pos["emo"], trend=pos["trend"]))
                    del positions[code]
            # 买入
            cand = list(pending)
            self.rng.shuffle(cand)
            for code in cand:
                if len(positions) >= H.MAX_POS:
                    break
                if code in positions:
                    continue
                row = trow.loc[code] if code in trow.index else None
                if row is None:
                    continue
                ok, _ = self.can_buy(row, float(row["open_gap"]))
                if not ok:
                    continue
                bp = float(row["open"]) * (1 + H.SLIP)
                last_eq = equity[-1][1] if equity else H.CAPITAL
                target = min(last_eq * 0.10, cash * 0.98)
                shares = int(target / (bp * H.LOT)) * H.LOT
                if shares < H.LOT:
                    continue
                gross = shares * bp
                fee = max(H.MIN_COMM, gross * H.COMM_RATE) + gross * H.SLIP
                if gross + fee > cash:
                    continue
                cash -= gross + fee
                positions[code] = dict(sig_date=pending[code], entry_date=today,
                                       entry_price=bp, shares=shares, gross=gross,
                                       entry_fee=fee, n_bar=0, exit_pending=False,
                                       exit_reason=None, emo=emo, trend=trend)
            # 收盘风控（仅用当日及之前数据）
            mv = 0.0
            for code, pos in positions.items():
                row = trow.loc[code] if code in trow.index else None
                px = float(row["close"]) if row is not None else pos["entry_price"]
                mv += pos["shares"] * px
                if row is None or row["volume"] <= 0:
                    continue
                pnl = px / pos["entry_price"] - 1.0
                dd, ma60, tgt = row.get("sw_dd"), row.get("ma60"), row.get("sw_target")
                if self.mode == "boll":
                    if not np.isnan(tgt) and px > tgt and pnl >= 0.15:
                        pos["exit_pending"], pos["exit_reason"] = True, "boll_tp"
                else:
                    if not np.isnan(dd) and pnl <= -dd:
                        pos["exit_pending"], pos["exit_reason"] = True, "hard_stop"
                    elif not np.isnan(ma60) and px < ma60 and pnl <= -0.05:
                        pos["exit_pending"], pos["exit_reason"] = True, "break_ma60_stop"
                    elif not np.isnan(ma60) and px < ma60:
                        pos["exit_pending"], pos["exit_reason"] = True, "break_ma60_trim"
                    elif not np.isnan(tgt) and px > tgt and pnl >= 0.15:
                        pos["exit_pending"], pos["exit_reason"] = True, "boll_tp"
                pos["n_bar"] += 1
            equity.append((today, cash + mv, cash, len(positions)))
            pending = {c: today for c in sorted(set(daily_signals.get(today, []))) if c in trow.index}
        return pd.DataFrame(equity, columns=["date", "equity", "cash", "n_pos"]), pd.DataFrame(trades)


def main():
    t0 = time.time()
    panel = H.load_panel()
    p = X.compute_classic_features(H.build_features(panel))
    p = build_swing_features(p)
    daily = H.build_market(p)
    idx = pd.read_csv(H.IDX_FILE)
    idx = idx[idx["指数代码"].astype(str).str.zfill(6) == "000001"].copy()
    idx["date"] = pd.to_datetime(idx["date"])
    idx = idx.sort_values("date").drop_duplicates("date").set_index("date")
    idx["ma20"] = idx["close"].rolling(20, min_periods=20).mean()
    daily["sh_ma20"] = idx["ma20"].reindex(daily.index)

    evaluate = make_evaluator(p, daily)
    hot = H.gen_signals(p)
    cla = X.gen_classic_signals(p)
    hot_set = {k: set(v) for k, v in hot.items()}
    cla_set = {k: set(v) for k, v in cla.items()}

    only_post = "--only-post" in sys.argv
    rows, trades_map = [], {}
    for name, cfg in ({} if only_post else VARIANTS.items()):
        sigs = gen_swing_signals(p, daily, cfg)
        tr = evaluate(name, sigs, cfg)
        trades_map[name] = tr
        rows.append(summarize(name, tr, len(sigs), cfg))
        print(f"[{name}] sig={len(sigs):6d} qual={len(tr):6d} "
              f"avg={tr['ret'].mean() if len(tr) else float('nan'):+.3%} "
              f"win={(tr['ret']>0).mean() if len(tr) else float('nan'):.1%} "
              f"IS={tr.loc[tr['split']=='IS','ret'].mean() if len(tr) else float('nan'):+.3%} "
              f"OOS={tr.loc[tr['split']=='OOS','ret'].mean() if len(tr) else float('nan'):+.3%} "
              f"({time.time()-t0:.1f}s)", flush=True)
    sm = pd.DataFrame(rows)
    if not only_post:
        sm.to_csv(OUT / "swing_variant_summary.csv", index=False, encoding="utf-8-sig")

    # 对照：C7 / C4 / S7 / S7xC6（同成本同区间）
    ref = []
    ref_list = [] if only_post else [
        ("C7_布林下轨", cla["C7"], "C7", dict(exit_mode="hold", maxbar=1)),
        ("C4_5日超跌反转", cla["C4"], "C4", dict(exit_mode="hold", maxbar=1)),
        ("S7_超跌反核", hot["S7"], "S7", dict(exit_mode="hold", maxbar=2)),
        ("S7xC6_共振", sorted(hot_set["S7"] & cla_set["C6"]), "S7", dict(exit_mode="hold", maxbar=2)),
    ]
    for name, sigs, ename, cfg in ref_list:
        tr = evaluate(name, sigs, cfg)
        ref.append(summarize(name, tr, len(sigs), cfg))
    if not only_post:
        pd.DataFrame(ref).to_csv(OUT / "swing_reference_summary.csv", index=False, encoding="utf-8-sig")

    # 分层：W0 与最优改造变体
    pick = ["W0_页面现行", "W9_叠加情绪趋势闸门G6", "W10_叠加放量确认1.5倍",
            "W12_叠加S7超跌反核", "W14_S7∩RSI超卖+布林上轨"]
    lay = []
    for name in pick:
        tr = trades_map.get(name)
        if tr is None or tr.empty or "emo" not in tr.columns:
            continue
        for col, key in [("emo", "情绪"), ("trend", "趋势"), ("year", "年度"), ("split", "样本")]:
            for v, gg in tr.groupby(col):
                lay.append(dict(name=name, dim=key, value=str(v), n=len(gg),
                                avg_ret=gg["ret"].mean(), win_rate=(gg["ret"] > 0).mean(),
                                t_stat=gg["ret"].mean() / (gg["ret"].std() / np.sqrt(len(gg)))
                                if len(gg) > 2 and gg["ret"].std() > 0 else np.nan))
    pd.DataFrame(lay).to_csv(OUT / "swing_layers.csv", index=False, encoding="utf-8-sig")

    # 资金级净值：W0 vs 两个候选改造
    port_rows = []
    for name in ["W0_页面现行", "W1_去盈亏比门槛", "W4_买点放宽至1σ",
                 "W8_仅布林上轨止盈", "W9_叠加情绪趋势闸门G6"]:
        cfg = VARIANTS[name]
        sigs = gen_swing_signals(p, daily, cfg)
        sim = SwingSim(p, daily, name, sigs, mode=cfg["exit_mode"])
        eq, tr = sim.run()
        eq.to_csv(OUT / f"equity_{name}.csv", index=False, encoding="utf-8-sig")
        if len(tr):
            tr.to_csv(OUT / f"portfolio_trades_{name}.csv", index=False, encoding="utf-8-sig")
        m = H.metrics(eq, tr)
        e_is = eq[eq["date"] <= X.IS_END]
        e_oos = eq[eq["date"] >= X.OOS_START]
        is_ret = e_is["equity"].iloc[-1] / e_is["equity"].iloc[0] - 1 if len(e_is) > 5 else np.nan
        oos_ret = e_oos["equity"].iloc[-1] / e_oos["equity"].iloc[0] - 1 if len(e_oos) > 5 else np.nan
        port_rows.append(dict(name=name, trades=m["trades"], total_return=m["total_return"],
                              max_drawdown=m["max_drawdown"], sharpe=m["sharpe"],
                              win_rate=m["win_rate"], is_ret=is_ret, oos_ret=oos_ret,
                              trades_per_year=m["trades_per_year"],
                              pos_year_ratio=m["positive_year_ratio"]))
        print(f"[port {name}] total={m['total_return']:+.2%} mdd={m['max_drawdown']:.2%} "
              f"IS={is_ret:+.2%} OOS={oos_ret:+.2%}", flush=True)
    pd.DataFrame(port_rows).to_csv(OUT / "swing_portfolio.csv", index=False, encoding="utf-8-sig")
    print(f"[done] {time.time()-t0:.1f}s -> {OUT}", flush=True)


if __name__ == "__main__":
    main()
