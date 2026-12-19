# -*- coding: utf-8 -*-
"""第4步 · ETF选基层：动量综合分 + 四象限轮动 + 与小盘↔红利切换联动

来源：博主周度复盘ETF（03/29号）唯一明确口径：
  动量综合分 = 当周收益×0.30 + 4周动量×0.45 + 技术分×0.25
  四象限   = RS Ratio(相对强弱) × RS Momentum(动量方向) → 领涨/改善/落后/衰退
联动：与工作台"小盘↔红利低波"切换信号共振——
  当动量综合分首选与五维切换方向一致 → 确认加仓；背离 → 降级观察。
"""
import os
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
UNIVERSE_DIR = os.path.join(HERE, 'etf_universe')

WEEK, FOUR_WEEK, TECH = 0.30, 0.45, 0.25
NAME_MAP = {
    '510300': '沪深300', '510500': '中证500', '512100': '中证1000',
    '510050': '上证50', '588000': '科创50', '159915': '创业板',
    '510880': '红利', '512890': '红利低波', '159949': '创业板50',
    '512480': '半导体', '512690': '酒', '515030': '新能源车',
}


def load_etf_prices(universe_dir=UNIVERSE_DIR):
    """加载所有ETF收盘价，返回 DataFrame（列=代码）"""
    cols = {}
    if not os.path.isdir(universe_dir):
        return pd.DataFrame()
    for f in os.listdir(universe_dir):
        if not f.endswith('.csv'):
            continue
        code = f.replace('.csv', '')
        d = pd.read_csv(os.path.join(universe_dir, f))
        if '日期' not in d.columns or '收盘' not in d.columns:
            continue
        d['日期'] = pd.to_datetime(d['日期'])
        s = pd.to_numeric(d['收盘'], errors='coerce')
        s.index = d['日期']
        cols[code] = s
    return pd.DataFrame(cols).sort_index()


def momentum_composite(prices, bench='510300'):
    """动量综合分 = 当周×0.30 + 4周动量×0.45 + 技术分×0.25
    技术分：价格在MA20上方记1、下方记-1（简化可复现口径；博主未给技术分明细→标注）
    """
    df = prices.dropna(how='all')
    if df.empty or len(df) < 25:
        return pd.DataFrame()
    ret_1w = df.pct_change(5)      # 当周（5交易日）
    ret_4w = df.pct_change(20)     # 4周动量
    ma20 = df.rolling(20).mean()
    tech = np.where(df > ma20, 1.0, -1.0)
    tech = pd.DataFrame(tech, index=df.index, columns=df.columns)
    score = WEEK * ret_1w + FOUR_WEEK * ret_4w + TECH * tech
    return score


def four_quadrant(prices, bench='510300'):
    """四象限：RS Ratio(本ETF/基准的相对强弱) × RS Momentum(相对动量方向)
    - 领涨: RS>1 且 相对动量>0
    - 改善: RS<1 但 相对动量>0
    - 落后: RS<1 且 相对动量<0
    - 衰退: RS>1 但 相对动量<0
    """
    if bench not in prices.columns:
        return pd.DataFrame()
    rs = prices.div(prices[bench], axis=0)
    rs_ratio = rs.iloc[-1]
    rs_mom = rs.pct_change(20).iloc[-1]
    out = pd.DataFrame({'rs_ratio': rs_ratio, 'rs_momentum': rs_mom})
    out['quadrant'] = '落后'
    out.loc[(out['rs_ratio'] > 1) & (out['rs_momentum'] > 0), 'quadrant'] = '领涨'
    out.loc[(out['rs_ratio'] < 1) & (out['rs_momentum'] > 0), 'quadrant'] = '改善'
    out.loc[(out['rs_ratio'] > 1) & (out['rs_momentum'] < 0), 'quadrant'] = '衰退'
    return out.sort_values('rs_momentum', ascending=False)


def rotation_decision(prices, switch_signal=0, top_n=3):
    """生成选基决策，并与小盘↔红利切换联动
    switch_signal: +1=拿小盘, -1/0=拿红利低波（来自五维择时）
    """
    score = momentum_composite(prices)
    if score.empty:
        return {'status': 'OBSERVE', 'reason': 'ETF历史数据不足'}
    latest = score.iloc[-1].dropna().sort_values(ascending=False)
    top = latest.head(top_n)
    quad = four_quadrant(prices)
    # 联动：小盘信号偏好成长/宽基，红利信号偏好红利/价值
    small_codes = {'512100', '159915', '588000', '159949', '510500', '512480'}
    div_codes = {'510880', '512890'}
    if switch_signal > 0:
        aligned = [c for c in top.index if c in small_codes]
        bias = '小盘/成长'
    else:
        aligned = [c for c in top.index if c in div_codes]
        bias = '红利/价值'
    return {
        'status': 'OK',
        'date': str(score.index[-1].date()),
        'top_picks': [{'code': c, 'name': NAME_MAP.get(c, c), 'score': round(float(v), 4),
                       'quadrant': quad.loc[c, 'quadrant'] if c in quad.index else '?'}
                      for c, v in top.items()],
        'switch_signal': switch_signal,
        'switch_bias': bias,
        'aligned_picks': [NAME_MAP.get(c, c) for c in aligned],
        'resonance': '一致(确认)' if aligned else '背离(降级观察)',
        'weights': {'当周': WEEK, '4周动量': FOUR_WEEK, '技术分': TECH},
        'tech_note': '技术分用MA20上下简化，博主未给明细→待审计',
    }


def _self_test():
    print('=' * 68)
    print('第4步 · ETF选基层自测')
    print('=' * 68)
    prices = load_etf_prices()
    if prices.empty:
        print('ETF数据未就绪，请先运行 fetch_etf_universe.py')
        return
    print(f'加载 {len(prices.columns)} 个ETF, {len(prices)} 个交易日')
    for sig in [1, -1]:
        d = rotation_decision(prices, switch_signal=sig)
        print(f'\n切换信号={sig} ({d["switch_bias"]}):')
        if d['status'] == 'OK':
            for p in d['top_picks']:
                print(f'  {p["code"]} {p["name"]}: 动量分{p["score"]:+.4f} [{p["quadrant"]}]')
            print(f'  联动: {d["resonance"]} | 一致标的: {d["aligned_picks"]}')
        else:
            print(' ', d['reason'])


if __name__ == '__main__':
    _self_test()
