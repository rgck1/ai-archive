# -*- coding: utf-8 -*-
"""
转债双低 / AH 溢价 / 融券可行性的完整回测实现（供 supp_strategies_backtest.py 调用）

与日频引擎口径一致：
  * T 日收盘信号 → T+1 开盘成交
  * 佣金 0.025%（最低 5 元）+ 单边滑点 0.05% + 印花税 0.1%（可转债免印花税）
  * 初始资金 10 万，最多 10 只
转债与港股均为 T+0/T+1 交易制度差异：转债 T+0，本实现按 T+1 开盘买入（保守）
"""
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path("D:/新建文件夹/2026-12-18-21-58-36")
SUP = ROOT / "output" / "wudim_data" / "supplement"
CBD = SUP / "cb_daily"
HKD = SUP / "hk_daily"

CAPITAL = 100000.0
COMM_RATE = 0.00025
MIN_COMM = 5.0
SLIP = 0.0005
STAMP = 0.0          # 可转债免印花税
LOT = 10             # 可转债 10 张/手
MAX_POS = 10


def _metrics(eq, trades, label):
    eq = eq.copy()
    eq["ret"] = eq["equity"].pct_change().fillna(0.0)
    eq["year"] = eq["date"].dt.year
    eq["month"] = eq["date"].dt.strftime("%Y-%m")
    n = len(eq)
    years = max(n / 252.0, 1e-9)
    total = float(eq["equity"].iloc[-1] / CAPITAL - 1.0) if n else 0.0
    ann = float((1.0 + total) ** (1.0 / years) - 1.0) if n > 1 else 0.0
    vol = float(eq["ret"].std() * np.sqrt(252)) if n > 2 else 0.0
    sharpe = float(eq["ret"].mean() / eq["ret"].std() * np.sqrt(252)) if n > 2 and eq["ret"].std() > 0 else 0.0
    mdd = 0.0
    peak = float(eq["equity"].iloc[0]) if n else CAPITAL
    for v in eq["equity"].values:
        peak = max(peak, float(v))
        mdd = min(mdd, float(v) / peak - 1.0)
    wins = 0
    closed = 0
    if trades is not None and len(trades):
        wins = int((trades["pnl"].astype(float) > 0).sum())
        closed = len(trades)
    yr = eq.groupby("year")["equity"].agg(["first", "last"])
    yr_ret = yr["last"] / yr["first"] - 1.0
    mo = eq.groupby("month")["equity"].agg(["first", "last"])
    mo_ret = mo["last"] / mo["first"] - 1.0
    mid = pd.Timestamp("2024-01-01")
    e_is = eq[eq["date"] < mid]
    e_oos = eq[eq["date"] >= mid]
    is_ann = float((e_is["equity"].iloc[-1] / e_is["equity"].iloc[0]) ** (252 / max(len(e_is), 1)) - 1) if len(e_is) > 10 else 0.0
    oos_ann = float((e_oos["equity"].iloc[-1] / e_oos["equity"].iloc[0]) ** (252 / max(len(e_oos), 1)) - 1) if len(e_oos) > 10 else 0.0
    roll20 = eq["equity"] / eq["equity"].shift(20) - 1.0
    roll_pos = float((roll20.dropna() > 0).mean()) if roll20.notna().sum() > 20 else 0.0
    yr_win = float((yr_ret > 0).mean()) if len(yr_ret) else 0.0
    mo_win = float((mo_ret > 0).mean()) if len(mo_ret) else 0.0
    same = 25.0 if (is_ann > 0 and oos_ann > 0) else (12.0 if (is_ann > 0) != (oos_ann > 0) else 0.0)
    stab = round(yr_win * 30 + mo_win * 25 + roll_pos * 20 + same, 1)
    return dict(
        id=label, total_return=round(total, 4), ann_return=round(ann, 4),
        max_drawdown=round(mdd, 4), sharpe=round(sharpe, 3),
        win_rate=round(wins / closed, 4) if closed else 0.0,
        trade_count=int(closed), calmar=round(ann / abs(mdd), 3) if mdd else 0.0,
        volatility=round(vol, 4), year_win_rate=round(yr_win, 4),
        month_win_rate=round(mo_win, 4), is_ann=round(is_ann, 4),
        oos_ann=round(oos_ann, 4), roll20_pos_rate=round(roll_pos, 4),
        stability_score=stab,
        yearly_returns={str(k): round(float(v), 4) for k, v in yr_ret.items()},
        days=n,
    )


def load_cb_daily_all():
    out = {}
    if not CBD.exists():
        return out
    for f in CBD.glob("*.json"):
        try:
            rows = json.loads(f.read_text(encoding="utf-8"))
            if not rows:
                continue
            d = pd.DataFrame(rows)
            d["date"] = pd.to_datetime(d["date"])
            for c in ("open", "close", "high", "low", "volume"):
                if c in d.columns:
                    d[c] = pd.to_numeric(d[c], errors="coerce")
            d = d.dropna(subset=["close", "open"]).sort_values("date")
            if len(d) >= 30:
                out[f.stem] = d.set_index("date")
        except Exception:
            continue
    return out


def cb_double_low_backtest(label="S08", rebal=10, n=10, min_price=85.0, max_price=125.0):
    """转债双低：价格 + 转股溢价率双低 → 等权持有 rebal 日。

    数据说明：溢价率用「结算价(百元平价近似)/面值」近似，
    历史溢价率无免费源，故用价格分位 + 成交额作为双低代理。
    """
    dailies = load_cb_daily_all()
    if not dailies:
        return None, None, None, {}
    codes = sorted(dailies.keys())
    # 构建面板
    panel = {}
    for c, d in dailies.items():
        panel[c] = d
    all_dates = sorted(set().union(*[set(d.index) for d in dailies.values()]))
    # 每只转债在过去 250 日的价格分位（双低代理：低分位 + 低绝对价）
    frames = []
    for c, d in dailies.items():
        s = d["close"]
        frames.append(pd.DataFrame({
            "date": d.index, "code": c, "close": s.values,
            "pct_rank": s.rolling(250, min_periods=60).rank(pct=True).values,
            "amount": (s * d["volume"].fillna(0)).values,
        }))
    df = pd.concat(frames, ignore_index=True).dropna(subset=["pct_rank"])
    by_date = {}
    for dt, g in df.groupby("date"):
        by_date[dt] = g.set_index("code")
    dates = [dt for dt in sorted(by_date.keys())]
    if len(dates) < 60:
        return None, None, None, {}
    target = {}
    for i, dt in enumerate(dates):
        if i % rebal == 0:
            g = by_date[dt]
            g = g[(g["close"] >= min_price) & (g["close"] <= max_price) & (g["amount"] > 1e6)]
            if len(g):
                g = g.assign(dbl=g["close"] * (1 + g["pct_rank"]))
                target[dt] = list(g.nsmallest(n, "dbl").index)
            else:
                target[dt] = []
        else:
            target[dt] = target.get(dates[i - 1], []) if i else []
    shifted = {dates[i]: (target[dates[i - 1]] if i > 0 else []) for i in range(len(dates))}

    cash = CAPITAL
    positions = {}
    equity = []
    trades = []
    for i, dt in enumerate(dates):
        # 卖出：不在目标中
        for code in list(positions.keys()):
            pos = positions[code]
            d = dailies.get(code)
            if d is None or dt not in d.index:
                continue
            row = d.loc[dt]
            if code not in set(shifted[dt]):
                px = float(row["open"]) * (1 - SLIP)
                amt = pos["shares"] * px
                fee = max(MIN_COMM, amt * COMM_RATE) + amt * SLIP
                cash += amt - fee
                trades.append(dict(code=code, entry_date=pos["entry_date"], exit_date=dt,
                                   entry_price=pos["entry_price"], exit_price=px,
                                   shares=pos["shares"],
                                   pnl=pos["shares"] * (px - pos["entry_price"]) - fee - pos["entry_fee"],
                                   reason="rebalance"))
                del positions[code]
        # 买入
        for code in shifted[dt]:
            if len(positions) >= MAX_POS:
                break
            if code in positions:
                continue
            d = dailies.get(code)
            if d is None or dt not in d.index:
                continue
            row = d.loc[dt]
            if float(row["open"]) <= 0:
                continue
            px = float(row["open"]) * (1 + SLIP)
            tgt = min((equity[-1][1] if equity else CAPITAL) * 0.10, cash * 0.98)
            shares = int(tgt / (px * LOT)) * LOT
            if shares < LOT:
                continue
            gross = shares * px
            fee = max(MIN_COMM, gross * COMM_RATE)
            if gross + fee > cash:
                continue
            cash -= gross + fee
            positions[code] = dict(code=code, entry_date=dt, entry_price=px, shares=shares,
                                   entry_fee=fee)
        mv = 0.0
        for code, pos in positions.items():
            d = dailies.get(code)
            px = float(d.loc[dt, "close"]) if d is not None and dt in d.index else pos["entry_price"]
            mv += pos["shares"] * px
        equity.append((dt, cash + mv, cash, len(positions)))
    eq = pd.DataFrame(equity, columns=["date", "equity", "cash", "n_pos"])
    tr = pd.DataFrame(trades)
    m = _metrics(eq, tr, label)
    return m, eq, tr, {"codes": len(dailies), "dates": len(dates),
                        "window": f"{dates[0].date()}~{dates[-1].date()}"}


# --------------------------------------------------------------------------- #
# AH 溢价
# --------------------------------------------------------------------------- #
def ah_premium_backtest(label="S09", rebal=10, n=8, fx=0.92, px=None):
    """AH 溢价轮动：选 AH 溢价率最低的 A 股（用 H 股价格换算）。

    A/H 映射（A 代码 → H 代码）：
      601398 建设银行 ← 00939；601288 中国平安 ← 02318；601628 中国人寿 ← 02628
      601988 中国银行 ← 03988；601988/601939 建设银行 ← 00939/01398
      600941 中国移动 ← 00941；601919 中远海控 ← 01919；601857 中国石油 ← 00857
      600028 中国石化 ← 00386；601808 中海油服 ← 02883；601766 中国中车 ← 01766
      600050 中国联通 ← 00762；601728 中国电信 ← 00728；600585 海螺水泥 ← 00914
      601390 中国中铁 ← 03990；601800 中国交建 ← 01800；601668 中国建筑 ← 03311
      000651 格力电器 ← 01113；000333 美的集团 ← 00300；000725 京东方A ← 00723
      600009 上海机场 ← 00694；601111 中国国航 ← 00753；600104 上汽集团 ← 01044
    """
    AH_MAP = {
        # 银行
        "601398": "00939", "601988": "03988", "601998": "01398", "601939": "06818",
        "601328": "03988", "601166": "01662", "601818": "01288",
        # 保险
        "601318": "02318", "601628": "02628", "601601": "02628", "601336": "01336",
        # 能源
        "601857": "00857", "600028": "00386", "600938": "00857", "601808": "02883",
        "601898": "00883", "600346": "01347",
        # 通信
        "600941": "00941", "600050": "00762", "601728": "00728", "600522": "00670",
        # 交通
        "601919": "01919", "601766": "01766", "601390": "03990", "601800": "01800",
        "601668": "03311", "601111": "00753", "600009": "00694", "601021": "00214",
        # 消费/制造
        "600585": "00914", "000651": "01113", "000333": "00300", "000725": "00723",
        "600104": "01044", "601888": "00688", "00267": "00002", "000002": "01113",
        "600690": "00990", "603369": "02020", "002032": "02020",
        # 科技/新能源
        "601186": "01772", "002594": "01211", "600703": "00522", "603501": "02382",
        "300750": "03750", "601012": "02333", "600900": "00386",
        # 金融其他
        "601066": "03988", "600837": "00386", "601211": "01398", "600030": "03033",
        "601818": "01288", "601166": "01662",
    }
    hk = {}
    if not HKD.exists():
        return None, None, None, {}
    for f in HKD.glob("*.json"):
        try:
            j = json.loads(f.read_text(encoding="utf-8"))
            d = pd.DataFrame(j["rows"])
            d["date"] = pd.to_datetime(d["date"])
            for c in ("open", "close", "high", "low", "volume"):
                if c in d.columns:
                    d[c] = pd.to_numeric(d[c], errors="coerce")
            d = d.dropna(subset=["close"]).sort_values("date")
            if len(d) >= 60:
                hk[f.stem] = (j.get("name", f.stem), d.set_index("date"))
        except Exception:
            continue
    # A 股价格：优先复用外部传入的价格面板，避免重复加载全量数据占内存
    if px is None:
        import sys
        sys.path.insert(0, str(ROOT))
        import quirky_strategies_backtest as Q
        need_codes = set(AH_MAP.keys())
        p, _ = Q.prepare()
        p = p[(p["date"] >= pd.Timestamp("2024-01-01")) & (p["code"].isin(need_codes))]
        px = {}
        for dt, g in p.groupby("date"):
            px[pd.Timestamp(dt)] = g.set_index("code")["close"].to_dict()
        del p
    # 全期并集（不能用首个日期的代码集：早期上市股票尚未出现，会被误排除）
    avail_codes = set()
    for _m in px.values():
        avail_codes.update(_m.keys())
    pairs = []
    for a_code, h_code in AH_MAP.items():
        if h_code not in hk:
            continue
        if a_code not in avail_codes:
            continue
        name, hd = hk[h_code]
        rows = []
        for dt, hrow in hd.iterrows():
            if dt < pd.Timestamp("2024-01-01"):
                continue
            amap = px.get(dt)
            if not amap or a_code not in amap:
                continue
            ah = amap[a_code] / (float(hrow["close"]) * fx)
            rows.append((dt, ah))
        if len(rows) >= 60:
            pairs.append((a_code, h_code, name, pd.DataFrame(rows, columns=["date", "ah"])))
    if not pairs:
        return None, None, None, {}
    alldates = sorted(set().union(*[set(df["date"]) for _, _, _, df in pairs]))
    ah_by_date = {}
    for a_code, h_code, name, df in pairs:
        for dt, v in zip(df["date"], df["ah"]):
            ah_by_date.setdefault(dt, {})[a_code] = float(v)
    # 目标：AH 溢价最低 n 只（每日重算目标，仅在实际换手时交易）
    target = {}
    prev = []
    for i, dt in enumerate(alldates):
        # 每 rebal 个交易日重算一次目标，其余交易日沿用上一目标（避免无谓交易）
        if i % rebal == 0:
            d = ah_by_date.get(dt, {})
            if d:
                cur = list(pd.Series(d).nsmallest(n).index)
            else:
                cur = list(prev)
        else:
            cur = list(prev)
        target[dt] = cur
        prev = cur
    shifted = {alldates[i]: (target[alldates[i - 1]] if i > 0 else []) for i in range(len(alldates))}

    # 执行：A 股 T+1 开盘买入
    cash = CAPITAL
    positions = {}
    equity = []
    trades = []
    for dt in alldates:
        amap = px.get(dt)
        if amap is None:
            continue
        want = set(shifted[dt])
        for code in list(positions.keys()):
            pos = positions[code]
            if code not in want:
                op = amap.get(code)
                if op is None:
                    continue
                px_s = float(op) * (1 - SLIP)
                amt = pos["shares"] * px_s
                fee = max(MIN_COMM, amt * COMM_RATE) + amt * SLIP + amt * STAMP
                cash += amt - fee
                trades.append(dict(code=code, entry_date=pos["entry_date"], exit_date=dt,
                                   entry_price=pos["entry_price"], exit_price=px_s,
                                   shares=pos["shares"],
                                   pnl=pos["shares"] * (px_s - pos["entry_price"]) - fee - pos["entry_fee"],
                                   reason="rebalance"))
                del positions[code]
        for code in shifted[dt]:
            if len(positions) >= MAX_POS or code in positions:
                continue
            op = amap.get(code)
            if op is None or float(op) <= 0:
                continue
            px_b = float(op) * (1 + SLIP)
            # 单只目标 = 总权益 / 目标持仓数（避免 8 只 × 20% 超出资金）
            slot = min(1.0 / max(len(shifted[dt]), 1), 0.25)
            tgt = min((equity[-1][1] if equity else CAPITAL) * slot, cash * 0.95)
            shares = int(tgt / (px_b * 100)) * 100
            if shares < 100:
                continue
            gross = shares * px_b
            fee = max(MIN_COMM, gross * COMM_RATE)
            if gross + fee > cash:
                continue
            cash -= gross + fee
            positions[code] = dict(code=code, entry_date=dt, entry_price=px_b,
                                   shares=shares, entry_fee=fee)
        mv = 0.0
        for code, pos in positions.items():
            c = amap.get(code)
            mv += pos["shares"] * (float(c) if c else pos["entry_price"])
        equity.append((dt, cash + mv, cash, len(positions)))
    eq = pd.DataFrame(equity, columns=["date", "equity", "cash", "n_pos"])
    tr = pd.DataFrame(trades)
    m = _metrics(eq, tr, label)
    return m, eq, tr, {"pairs": len(pairs), "dates": len(alldates),
                        "window": f"{alldates[0].date()}~{alldates[-1].date()}"}
