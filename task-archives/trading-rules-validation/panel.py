# -*- coding: utf-8 -*-
"""面板与矩阵指标：把样本股/ETF 对齐到统一交易日历，输出 (T,N) 矩阵。"""
import numpy as np
import pandas as pd
from common import load_panel, load_index, load_universe, indicators


class Panel:
    def __init__(self, kind="stock", codes=None, start="2010-01-04", end="2026-12-31"):
        self.kind = kind
        idx = load_index("sh000300", start="2005-01-04")
        cal = idx.loc[(idx.index >= start) & (idx.index <= end)].index
        self.dates = cal
        self.raw = load_panel(kind, codes, start="2008-01-01", end=end)
        self.codes = sorted(self.raw.keys())
        T = len(cal); N = len(self.codes)
        def mat(col):
            df = pd.DataFrame(index=cal, columns=self.codes, dtype=float)
            for c in self.codes:
                s = self.raw[c][col]
                df[c] = s.reindex(cal)
            return df
        self.O = mat("open"); self.H = mat("high"); self.L = mat("low")
        self.C = mat("close"); self.V = mat("volume")
        # 停牌日价格延续，但当日不可交易（O/H/L 缺失）
        self.C = self.C.ffill()
        self.valid = self.O.notna() & self.C.notna()
        self.RET = self.C.pct_change()
        self.ma = {w: self.C.rolling(w, min_periods=w).mean() for w in (5, 10, 20, 60, 120, 250)}
        self.vol20 = self.V.rolling(20, min_periods=10).mean()
        self.amount20 = (self.C * self.V).rolling(20, min_periods=10).mean()
        # 剔除次新股：上市满约250个交易日；样本起点(2010-01)前已上市的视为已满足
        fv = self.valid.values.argmax(axis=0)
        cnt = self.valid.cumsum()
        _rows = np.arange(len(cnt))[:, None]
        self.seasoned = (cnt >= 250) | (_rows <= (fv[None, :] + 1)) & (fv[None, :] <= 5)
        # 涨跌停可成交性（主板 ±10%，用后复权价近似；除息日涨跌幅阈值略偏，忽略ST 5%）
        pc = self.C.shift(1)
        lim_up = (pc * 1.10).round(2); lim_dn = (pc * 0.90).round(2)
        self.limit_up = lim_up; self.limit_dn = lim_dn
        self.block_buy = self.valid & (self.O >= lim_up - 0.005)      # 开盘即涨停 → 买不到
        self.block_sell = self.valid & (self.O <= lim_dn + 0.005)     # 开盘即跌停 → 卖不出
        self.oneword_dn = self.valid & (self.H <= lim_dn + 0.005) & (self.L >= lim_dn - 0.005)
        self.can_buy = self.valid & ~self.block_buy
        self.can_sell = self.valid & ~self.block_sell

    def ind(self):
        """逐标的 RSI/ATR/布林/新高新低 矩阵。"""
        C, H, L, V = self.C, self.H, self.L, self.V
        out = {}
        out["ret1"] = self.RET
        out["ret5"] = C.pct_change(5); out["ret20"] = C.pct_change(20); out["ret60"] = C.pct_change(60)
        out["hh20"] = H.shift(1).rolling(20, min_periods=20).max()
        out["hh60"] = H.shift(1).rolling(60, min_periods=60).max()
        out["hh250"] = H.shift(1).rolling(250, min_periods=250).max()
        out["ll10"] = L.shift(1).rolling(10, min_periods=10).min()
        out["sd20"] = C.rolling(20, min_periods=20).std(ddof=0)
        out["boll_low"] = self.ma[20] - 2 * out["sd20"]
        diff = C.diff()
        up = diff.clip(lower=0); dn = (-diff).clip(lower=0)
        au = up.ewm(alpha=1 / 14, adjust=False).mean(); ad = dn.ewm(alpha=1 / 14, adjust=False).mean()
        out["rsi14"] = 100 * au / (au + ad).replace(0, np.nan)
        pc = C.shift(1)
        tr = pd.concat([(H - L), (H - pc).abs(), (L - pc).abs()]).groupby(level=0).max()
        tr = tr.reindex(C.index)
        out["atr14"] = tr.rolling(14, min_periods=14).mean()
        out["vratio"] = V / self.vol20
        return out


def panel_indicators(p):
    return p.ind() if hasattr(p, "ind") else None
