# -*- coding: utf-8 -*-
"""公共模块：数据加载、指标、市况划分、绩效指标。"""
import os, json
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(ROOT, "out")
PX = os.path.join(DATA, "px")
IDX = os.path.join(DATA, "idx")

# 交易成本假设（单边）：滑点 0.10% + 佣金 0.03%；卖出另加印花税 0.05%（2023-08-28 前 0.10%）
SLIP = 0.001
COMM = 0.0003
STAMP = 0.0005
COST_STOCK_BUY = SLIP + COMM
COST_STOCK_SELL = SLIP + COMM + STAMP
COST_ETF_BUY = SLIP + COMM
COST_ETF_SELL = SLIP + COMM


def _load_csv(fp):
    d = pd.read_csv(fp, parse_dates=["date"])
    d = d.dropna(subset=["close"]).sort_values("date").drop_duplicates("date").set_index("date")
    return d


def load_universe():
    u = json.load(open(os.path.join(DATA, "universe.json")))
    return u["codes"], u["etfs"]


def load_panel(kind="stock", codes=None, start="2010-01-04", end="2026-12-31"):
    """返回 {code: DataFrame[open,high,low,close,volume]}，已按日历重索引。"""
    if codes is None:
        codes, etfs = load_universe()
        if kind == "etf":
            codes = etfs
    out = {}
    for c in codes:
        fp = os.path.join(PX, c + ".csv")
        if not os.path.exists(fp):
            continue
        d = _load_csv(fp)
        d = d[(d.index >= start) & (d.index <= end)]
        if len(d) < 60:
            continue
        out[c] = d[["open", "high", "low", "close", "volume"]].astype(float)
    return out


def load_index(sym="sh000300", start="2005-01-04"):
    d = _load_csv(os.path.join(IDX, sym + ".csv"))
    return d[(d.index >= start)]


def indicators(d):
    """单标的指标字典（numpy 数组，长度 n）。"""
    o = d["open"].values; h = d["high"].values; l = d["low"].values; c = d["close"].values
    v = d["volume"].values
    n = len(c)
    S = lambda x, w: pd.Series(x).rolling(w, min_periods=w).mean().values
    A = lambda x, w: pd.Series(x).rolling(w, min_periods=w).max().values
    B = lambda x, w: pd.Series(x).rolling(w, min_periods=w).min().values
    sd = lambda x, w: pd.Series(x).rolling(w, min_periods=w).std(ddof=0).values
    ret = np.zeros(n); ret[1:] = c[1:] / c[:-1] - 1
    ma = {w: S(c, w) for w in (5, 10, 20, 60, 120, 250)}
    out = dict(o=o, h=h, l=l, c=c, v=v, n=n, ret=ret, ma=ma)
    out["ma5"] = ma[5]; out["ma10"] = ma[10]; out["ma20"] = ma[20]
    out["ma60"] = ma[60]; out["ma120"] = ma[120]; out["ma250"] = ma[250]
    out["ret5"] = pd.Series(c).pct_change(5).values
    out["ret20"] = pd.Series(c).pct_change(20).values
    out["ret60"] = pd.Series(c).pct_change(60).values
    # 前 N 日(不含当日) 最高/最低
    hh20 = np.full(n, np.nan); hh60 = np.full(n, np.nan); hh250 = np.full(n, np.nan)
    ll10 = np.full(n, np.nan); ll20 = np.full(n, np.nan)
    hh20[1:] = A(h, 20)[:-1]; hh60[1:] = A(h, 60)[:-1]; hh250[1:] = A(h, 250)[:-1]
    ll10[1:] = B(l, 10)[:-1]; ll20[1:] = B(l, 20)[:-1]
    out.update(hh20=hh20, hh60=hh60, hh250=hh250, ll10=ll10, ll20=ll20)
    out["sd20"] = sd(c, 20)
    out["boll_low"] = ma[20] - 2 * out["sd20"]
    out["vol20"] = S(v, 20); out["vratio"] = v / np.where(out["vol20"] > 0, out["vol20"], np.nan)
    # RSI14 (Wilder)
    diff = np.diff(c, prepend=c[0])
    up = np.where(diff > 0, diff, 0.0); dn = np.where(diff < 0, -diff, 0.0)
    au = pd.Series(up).ewm(alpha=1 / 14, adjust=False).mean().values
    ad = pd.Series(dn).ewm(alpha=1 / 14, adjust=False).mean().values
    out["rsi14"] = 100 * au / np.where(au + ad > 0, au + ad, np.nan)
    # ATR14
    pc = np.concatenate(([c[0]], c[:-1]))
    tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    out["atr14"] = S(tr, 14)
    out["amount20"] = S(c * v, 20)
    return out


def regime_table(idx_close=None):
    """用沪深300定义市况。返回 DataFrame[date, bull, bear, range, highvol, trend, reversal, label]。"""
    if idx_close is None:
        idx_close = load_index("sh000300")["close"]
    c = idx_close
    ma200 = c.rolling(200).mean()
    slope = ma200 - ma200.shift(60)
    bull = (c > ma200) & (slope > 0)
    bear = (c < ma200) & (slope < 0)
    rng = ~(bull | bear)
    ret = c.pct_change()
    vol20 = ret.rolling(20).std() * np.sqrt(252)
    hi = vol20 > vol20.quantile(0.75)
    ret60 = c.pct_change(60); ret20 = c.pct_change(20)
    trend = ret60.abs() >= 0.08
    rev = (np.sign(ret20) != np.sign(ret60)) & (ret20.abs() >= 0.03)
    lab = np.where(bull, "牛市", np.where(bear, "熊市", "震荡"))
    d = pd.DataFrame({"close": c, "bull": bull, "bear": bear, "range": rng, "highvol": hi,
                      "trend": trend, "reversal": rev, "label": lab})
    d["ret60"] = ret60; d["ret20"] = ret20; d["vol20"] = vol20
    return d


def perf(eq, dates=None, rf=0.0):
    """eq: 净值序列(日频，起点约1)。返回 累计/年化/最大回撤/夏普/卡玛/年化波动。"""
    eq = np.asarray(eq, float)
    eq = eq[np.isfinite(eq)]
    if len(eq) < 20:
        return {}
    r = np.diff(eq) / eq[:-1]
    n = len(eq) - 1
    years = n / 252.0
    total = eq[-1] / eq[0] - 1
    ann = (eq[-1] / eq[0]) ** (1 / years) - 1 if years > 0 else np.nan
    peak = np.maximum.accumulate(eq)
    dd = (eq / peak - 1).min()
    vol = r.std(ddof=1) * np.sqrt(252)
    sharpe = (r.mean() - rf / 252) / r.std(ddof=1) * np.sqrt(252) if r.std(ddof=1) > 0 else np.nan
    calmar = ann / abs(dd) if dd < 0 else np.nan
    return {"累计": total, "年化": ann, "最大回撤": dd, "年化波动": vol, "夏普": sharpe, "卡玛": calmar}


def trade_stats(trades):
    """trades: list of dict(ret, days) 或 DataFrame。"""
    if isinstance(trades, list):
        trades = pd.DataFrame(trades)
    if trades is None or len(trades) == 0:
        return {"次数": 0, "胜率": np.nan, "盈亏比": np.nan, "平均收益": np.nan, "均持": np.nan}
    t = trades["ret"].values
    w = t[t > 0]; ls = t[t < 0]
    return {"次数": int(len(t)), "胜率": float((t > 0).mean()),
            "盈亏比": float(w.mean() / abs(ls.mean())) if len(w) and len(ls) and ls.mean() != 0 else np.nan,
            "平均收益": float(t.mean()), "均持": float(trades["days"].mean()) if "days" in trades else np.nan}


def yearly_returns(eq, dates):
    s = pd.Series(eq, index=pd.to_datetime(dates))
    y = s.resample("YE").last()
    y0 = pd.concat([pd.Series([s.iloc[0]], index=[s.index[0]]), y])
    r = y.pct_change().dropna()
    prev = s.groupby(s.index.year).first()
    r2 = (y.values / prev.values) - 1
    return {int(yr): float(v) for yr, v in zip(y.index.year, r2)}


def ann_by_regime(daily_ret, reg):
    """把日收益序列按市况分组：返回 dict[label] -> (年化收益, 胜率(日), 样本天数)。"""
    d = pd.Series(daily_ret, index=reg.index)
    out = {}
    for col, name in [("bull", "牛市"), ("bear", "熊市"), ("range", "震荡")]:
        x = d[reg[col].values]
        if len(x) > 5:
            out[name] = (float((1 + x).prod() ** (252 / len(x)) - 1), float((x > 0).mean()), int(len(x)))
    return out


def trade_regime_matrix(trades, reg, by="label"):
    """trades: DataFrame 含 entry_date, ret, win。返回按 entry_date 市况分组的均值收益/胜率/样本数。"""
    tr = trades.copy()
    tr["entry_date"] = pd.to_datetime(tr["entry_date"])
    lab = reg[by].to_dict() if by in reg else reg["label"].to_dict()
    tr["rg"] = tr["entry_date"].map(lab)
    g = tr.dropna(subset=["rg"]).groupby("rg")["ret"]
    return {k: (float(g.get_group(k).mean()), float((g.get_group(k) > 0).mean()), int(len(g.get_group(k))))
            for k in g.groups}
