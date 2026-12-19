# -*- coding: utf-8 -*-
"""五维择时 · 单维信号模块 + 数据清洗

规则来源：抖音视频13（量化舵）逐字稿，见 transcripts/五维择时规则提取.md
通用打分：指标曲线画上下轨，冲上轨记-1、破下轨记+1、中间沿用上期方向；
          "反折用"=符号取反。
"""
import numpy as np
import pandas as pd

# ---------- 数据清洗 ----------

def clean_series(s: pd.Series, method='ffill') -> pd.Series:
    """通用清洗：去inf、替换占位坏值(<=0的隐波)、前向填充。"""
    s = pd.to_numeric(s, errors='coerce')
    s = s.replace([np.inf, -np.inf], np.nan)
    s = s.where(s > 0, np.nan)  # 隐波/持仓/成交量等正值字段，<=0视为坏值
    return s.ffill() if method == 'ffill' else s.dropna()


def clean_iv(s: pd.Series) -> pd.Series:
    """隐波专用清洗：0.01占位坏值（通达信T型报价实测）替换为NaN后ffill。"""
    s = pd.to_numeric(s, errors='coerce')
    s = s.replace([np.inf, -np.inf], np.nan)
    s = s.where(s > 0.02, np.nan)  # 隐波0.01为占位坏值，阈值0.02
    return s.ffill()


# ---------- 通用打分引擎 ----------

def band_score(series: pd.Series, window=20, k=2.0, mode='direct', hold=True) -> pd.Series:
    """布林带式打分：冲上轨-1、破下轨+1、中间沿用上期方向。
    mode='direct' 顺着用；'reverse' 反折用(取反)。
    window/k 为待确认参数（视频未说明），默认20/2.0。
    """
    s = pd.to_numeric(series, errors='coerce').ffill()
    ma = s.rolling(window, min_periods=window).mean()
    sd = s.rolling(window, min_periods=window).std()
    upper, lower = ma + k * sd, ma - k * sd
    raw = pd.Series(0, index=s.index, dtype=float)
    raw[s > upper] = -1.0
    raw[s < lower] = 1.0
    # 中间区间：沿用上期方向（hold）或记0
    if hold:
        last = 0.0
        vals = []
        for i in range(len(s)):
            if pd.isna(s.iloc[i]) or pd.isna(upper.iloc[i]):
                vals.append(np.nan)
            elif raw.iloc[i] != 0:
                last = raw.iloc[i]; vals.append(last)
            else:
                vals.append(last)
        raw = pd.Series(vals, index=s.index)
    if mode == 'reverse':
        raw = -raw
    return raw


def combine_signals(signals: dict, weights: dict = None) -> pd.Series:
    """多路信号加权求和后取正负号 -> -1/0/+1。"""
    df = pd.DataFrame(signals)
    if weights:
        df = df * pd.Series(weights)
    total = df.sum(axis=1, min_count=1)
    return np.sign(total)


# ---------- 五个维度 ----------

def parse_date(s):
    """兼容 20240102(int) 与 2024-01-02(str) 两种日期。"""
    s = s.astype(str).str.strip()
    # 纯8位数字用 %Y%m%d；带横杠/斜杠用通用解析
    pure = s.str.fullmatch(r'\d{8}')
    out = pd.Series(pd.NaT, index=s.index, dtype='datetime64[ns]')
    if pure.any():
        out.loc[pure] = pd.to_datetime(s.loc[pure], format='%Y%m%d', errors='coerce')
    if (~pure).any():
        out.loc[~pure] = pd.to_datetime(s.loc[~pure], errors='coerce')
    return out


def dim1_option_pcr(option_df: pd.DataFrame, window=20, k=2.0) -> pd.DataFrame:
    """维度1 期权PCR（反向）：成交量PCR 25% + (成交额PCR 25%,缺) + 持仓量PCR 50%。
    实际可用：成交量PCR + 持仓量PCR，按 1/3 : 2/3 归一化（成交额PCR缺失）。
    """
    d = option_df.copy()
    d['date'] = parse_date(d['date'])
    d = d.dropna(subset=['date']).drop_duplicates('date', keep='last').set_index('date').sort_index()
    vol = clean_series(d['vol_pcr'])
    oi = clean_series(d['oi_pcr'])
    s_vol = band_score(vol, window, k, mode='reverse')
    s_oi = band_score(oi, window, k, mode='reverse')
    # 成交额PCR缺失，把其25%权重并入持仓量PCR -> vol 1/3, oi 2/3
    combined = combine_signals({'vol': s_vol, 'oi': s_oi}, {'vol': 1/3, 'oi': 2/3})
    return pd.DataFrame({'vol_pcr': vol, 'oi_pcr': oi, 's_vol': s_vol, 's_oi': s_oi, 'dim1': combined})


def dim3_futures_hold(hold_df: pd.DataFrame, window=20, k=2.0) -> pd.DataFrame:
    """维度3 期货持仓前20会员多空比（顺向）：IH/IF/IC 各1/3。"""
    d = hold_df.copy()
    d['date'] = parse_date(d['date'])
    p = d.pivot_table(index='date', columns='variety', values='ls_ratio', aggfunc='last').sort_index()
    p = p.reindex(columns=[c for c in ['IH','IF','IC'] if c in p.columns])
    p = p.apply(clean_series)
    sig = {}
    for c in p.columns:
        sig[c] = band_score(p[c], window, k, mode='direct')
    w = {c: 1/len(sig) for c in sig}
    out = pd.DataFrame(sig)
    out['dim3'] = combine_signals(sig, w)
    return out.join(p.add_prefix('ratio_'))


def dim5_fund_flow(flow_df: pd.DataFrame, window=20, k=2.0) -> pd.DataFrame:
    """维度5 主力资金（顺向）：主力/超大单两个口径各半，相反记0。"""
    d = flow_df.copy()
    d['date'] = parse_date(d['日期'])
    d = d.dropna(subset=['date']).drop_duplicates('date', keep='last').set_index('date').sort_index()
    main = clean_series(d['主力净流入-净额'])
    super_ = clean_series(d['超大单净流入-净额'])
    s_main = band_score(main, window, k, mode='direct')
    s_super = band_score(super_, window, k, mode='direct')
    # 两口径相反记0：用combine_signals的sign(和)自然实现（+1-1=0）
    combined = combine_signals({'main': s_main, 'super': s_super}, {'main': 0.5, 'super': 0.5})
    return pd.DataFrame({'main': main, 'super': super_, 's_main': s_main,
                         's_super': s_super, 'dim5': combined})


def dim2_option_skew(skew_df: pd.DataFrame, window=20, k=2.0) -> pd.DataFrame:
    """维度2 期权偏度（反向）：25-delta skew，按 0.15/0.25/0.35 三档各1/3。
    偏度升高（认沽隐波相对认购走高）=恐慌 -> 反向信号。
    """
    d = skew_df.copy()
    d['date'] = parse_date(d['date'])
    d = d.dropna(subset=['date']).drop_duplicates('date', keep='last').set_index('date').sort_index()
    skew = clean_series(d['skew_25d'])
    # 偏度可为负，clean_series 会把负值置NaN，这里单独处理
    skew = pd.to_numeric(d['skew_25d'], errors='coerce').replace([np.inf, -np.inf], np.nan).ffill()
    sig = band_score(skew, window, k, mode='reverse')
    return pd.DataFrame({'skew_25d': skew, 'dim2': sig})


def dim4_futures_basis(basis_df: pd.DataFrame, window=20, k=2.0) -> pd.DataFrame:
    """维度4 期货基差（反向）：持仓量加权基差率，IH/IF/IC 各1/3。
    基差深度贴水=恐慌 -> 反向信号。
    """
    d = basis_df.copy()
    d['date'] = parse_date(d['date'])
    d = d.dropna(subset=['date']).drop_duplicates('date', keep='last').set_index('date').sort_index()
    # 三品种基差率各1/3，先各自打分再合成
    sig = {}
    for c in ['basis_IF', 'basis_IH', 'basis_IC']:
        if c in d.columns:
            s = pd.to_numeric(d[c], errors='coerce').replace([np.inf, -np.inf], np.nan).ffill()
            sig[c] = band_score(s, window, k, mode='reverse')
    w = {c: 1/len(sig) for c in sig}
    combined = combine_signals(sig, w)
    bw = pd.to_numeric(d['basis_weighted'], errors='coerce').ffill()
    out = pd.DataFrame(sig)
    out['basis_weighted'] = bw
    out['dim4'] = combined
    return out


def all_available_signals(data_dir='.', window=20, k=2.0):
    """汇总所有可落地的单维信号。返回 DataFrame（按日期对齐）。"""
    import os
    frames = {}
    fp = os.path.join(data_dir, 'option_pcr_50etf.csv')
    if os.path.exists(fp):
        frames['dim1'] = dim1_option_pcr(pd.read_csv(fp), window, k)['dim1']
    fp = os.path.join(data_dir, 'iv_skew_50etf.csv')
    if os.path.exists(fp):
        frames['dim2'] = dim2_option_skew(pd.read_csv(fp), window, k)['dim2']
    fp = os.path.join(data_dir, 'futures_hold_ratio.csv')
    if os.path.exists(fp):
        frames['dim3'] = dim3_futures_hold(pd.read_csv(fp), window, k)['dim3']
    fp = os.path.join(data_dir, 'basis_series.csv')
    if os.path.exists(fp):
        frames['dim4'] = dim4_futures_basis(pd.read_csv(fp), window, k)['dim4']
    fp = os.path.join(data_dir, 'fund_flow_market.csv')
    if os.path.exists(fp):
        frames['dim5'] = dim5_fund_flow(pd.read_csv(fp), window, k)['dim5']
    # 按日期对齐，缺失值填充0
    out = pd.DataFrame(frames).fillna(0)
    out.index.name = 'date'
    return out
