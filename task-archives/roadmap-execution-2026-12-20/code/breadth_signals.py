# -*- coding: utf-8 -*-
"""第1步 · 宽度子模块（R/TRIN/Vr/晋级率）+ 主力资金流三条规则

来源：博主「互相学习岂不快哉」布鲁斯交易系统参数图解（01 号图文）
      + 阿姆仕宽广度日报（04/08/12/16）+ 盘后复盘（05/09/13）

口径（01 号明确给出）：
- R  = 上涨家数 / 下跌家数          （市场宽度比；>1.5 强，<0.6 空头主导）
- TRIN = (上涨家数/下跌家数) / (上涨成交额/下跌成交额)
       = 阿姆士指标；>1 卖压重，<1 买盘强
- Vr = 当日成交额 / 20日均成交额    （量能比；>1.2 放量，<0.85 缩量）
- 晋级率 = 今日连板≥2家数 / 昨日涨停家数 （接力意愿；≥25% 可参与，<15% 冰点）

核心联合判读规则（工作台缺口，博主核心方法论）：
- R 极端但 TRIN 不极端 → 缩量普跌/上涨集中型，非恐慌放量 → 抑制切换

主力资金流三条规则（写进 dim5 增强层）：
- 真主线 = 板块涨幅与主力资金同向（涨且资金流入）→ 顺向确认
- 虚火   = 板块涨但主力资金流出 → 降级/回避
- 抗跌吸筹 = 情绪退潮日低信号 + 高资金承接 → 反向布局核心资产
"""
import os
import numpy as np
import pandas as pd


# ---------------- 宽度指标计算 ----------------

def calc_r(up, down):
    """R = 上涨家数 / 下跌家数"""
    if down is None or pd.isna(down) or float(down) == 0:
        return np.nan
    return float(up) / float(down)


def calc_trin(up, down, up_amt, down_amt):
    """TRIN(阿姆士) = (上涨/下跌家数比) / (上涨/下跌成交额比)
    缺成交额时返回 NaN（不伪造）。"""
    if any(v is None or pd.isna(v) for v in [up, down, up_amt, down_amt]):
        return np.nan
    if float(down) == 0 or float(down_amt) == 0:
        return np.nan
    adv = float(up) / float(down)
    adv_amt = float(up_amt) / float(down_amt)
    return adv / adv_amt if adv_amt != 0 else np.nan


def calc_vr(amount_series, window=20):
    """Vr = 当日成交额 / window 日均成交额"""
    s = pd.to_numeric(amount_series, errors='coerce')
    ma = s.rolling(window, min_periods=max(3, window // 2)).mean()
    return s / ma


def calc_promotion(today_limit_up, yesterday_limit_up):
    """晋级率(近似) = 今日涨停家数 / 昨日涨停家数 × 100
    注：精确口径应为"今日连板≥2家数/昨日涨停家数"，若池子有连板数则用之。"""
    if yesterday_limit_up is None or pd.isna(yesterday_limit_up) or float(yesterday_limit_up) == 0:
        return np.nan
    return float(today_limit_up) / float(yesterday_limit_up) * 100


def r_trin_joint(r, trin, r_high=1.5, r_low=0.6, trin_neutral=1.2):
    """R-TRIN 联合判读：识别"上涨集中型/缩量普跌"陷阱。
    Returns: dict(signal, label, note)
    - R 高但 TRIN 也高 → 上涨集中型（权重拉升，普涨存疑）→ 抑制切换
    - R 低但 TRIN 低 → 缩量普跌（非恐慌放量）→ 不触发恐慌切换
    """
    if pd.isna(r) or pd.isna(trin):
        return {'signal': 0, 'label': '数据不足', 'note': 'R/TRIN 缺数，跳过联合判读'}
    if r > r_high and trin > trin_neutral:
        return {'signal': -1, 'label': '上涨集中型',
                'note': f'R={r:.2f}>{r_high} 但 TRIN={trin:.2f}>{trin_neutral}：权重拉抬、赚钱效应集中，抑制追高切换'}
    if r < r_low and trin < 1.0:
        return {'signal': 0, 'label': '缩量普跌',
                'note': f'R={r:.2f}<{r_low} 但 TRIN={trin:.2f}<1：缩量阴跌非恐慌放量，不触发恐慌切换'}
    if r > r_high and trin < 1.0:
        return {'signal': 1, 'label': '健康普涨',
                'note': f'R={r:.2f}>{r_high} 且 TRIN={trin:.2f}<1：量价共振的广度行情'}
    return {'signal': 0, 'label': '中性', 'note': 'R/TRIN 未落入极端区间'}


def build_breadth_frame(breadth_df, market_amount=None):
    """从落盘的宽度CSV构造指标帧。
    breadth_df 需含: date, up_count, down_count, limit_up, limit_down, broken_rate ...
    market_amount: 可选 Series（日期索引的全市场成交额），用于 Vr；无则用涨停数近似量能。
    """
    d = breadth_df.copy()
    d['date'] = parse_date(d['date'])  # 兼容 20261218(int) 与 2026-12-18(str)
    d = d.dropna(subset=['date']).set_index('date').sort_index()
    out = pd.DataFrame(index=d.index)
    out['up_count'] = pd.to_numeric(d.get('up_count'), errors='coerce')
    out['down_count'] = pd.to_numeric(d.get('down_count'), errors='coerce')
    out['limit_up'] = pd.to_numeric(d.get('limit_up'), errors='coerce')
    out['limit_down'] = pd.to_numeric(d.get('limit_down'), errors='coerce')
    out['up_ratio'] = pd.to_numeric(d.get('up_ratio'), errors='coerce')
    out['broken_rate'] = pd.to_numeric(d.get('broken_rate'), errors='coerce')

    out['R'] = [calc_r(u, dn) for u, dn in zip(out['up_count'], out['down_count'])]
    # TRIN 需上涨/下跌成交额，当前 AkShare 快照无此字段 → 留 NaN（不伪造）
    out['TRIN'] = [calc_trin(u, dn, None, None)
                   for u, dn in zip(out['up_count'], out['down_count'])]
    if market_amount is not None:
        amt = pd.to_numeric(market_amount, errors='coerce').reindex(out.index)
        out['Vr'] = calc_vr(amt)
    else:
        out['Vr'] = np.nan
    out['promotion'] = [calc_promotion(lu, None) for lu in out['limit_up']]

    # 联合判读（逐日）
    j = [r_trin_joint(r, t) for r, t in zip(out['R'], out['TRIN'])]
    out['joint_label'] = [x['label'] for x in j]
    out['joint_signal'] = [x['signal'] for x in j]
    return out


# ---------------- 主力资金流三条规则 ----------------

def fund_flow_rules(flow_df, sector_df=None, sentiment_state='修复'):
    """把三条规则写进 dim5 增强层。

    flow_df: 现有 fund_flow_market.csv（含 主力净流入-净额, 上证-涨跌幅 等）
    sector_df: 可选，板块/个股维度 [name, pct_chg, main_net]，用于"真主线/虚火"判定
    sentiment_state: 当前情绪状态（来自 emotion_state_machine），用于"抗跌吸筹"判定

    Returns: dict with 3 组规则结果
    """
    d = flow_df.copy().rename(columns={'日期': 'date'})
    d['date'] = parse_date(d['date'])
    d = d.dropna(subset=['date']).set_index('date').sort_index()
    main = pd.to_numeric(d['主力净流入-净额'], errors='coerce')
    sh_pct = pd.to_numeric(d['上证-涨跌幅'], errors='coerce')
    out = pd.DataFrame({'main_net': main, 'sh_pct': sh_pct}, index=d.index)

    # 规则1&2：真主线 / 虚火（大盘层面：指数涨 + 主力净流入=真；指数涨 + 主力净流出=虚火）
    out['true_main'] = ((sh_pct > 0) & (main > 0)).astype(int)
    out['false_fire'] = ((sh_pct > 0) & (main < 0)).astype(int)
    # 规则3：抗跌吸筹（指数跌 + 主力净流入 = 跌势中承接）
    out['dip_accum'] = ((sh_pct < 0) & (main > 0)).astype(int)

    # 板块层（若提供 sector_df）
    sector_result = None
    if sector_df is not None and len(sector_df):
        s = sector_df.copy()
        s['pct_chg'] = pd.to_numeric(s.get('pct_chg'), errors='coerce')
        s['main_net'] = pd.to_numeric(s.get('main_net'), errors='coerce')
        s['rule'] = '中性'
        s.loc[(s['pct_chg'] > 0) & (s['main_net'] > 0), 'rule'] = '真主线'
        s.loc[(s['pct_chg'] > 0) & (s['main_net'] < 0), 'rule'] = '虚火'
        s.loc[(s['pct_chg'] < 0) & (s['main_net'] > 0), 'rule'] = '抗跌吸筹'
        sector_result = s

    return {
        'frame': out,
        'sector': sector_result,
        'latest': {
            'date': str(out.index[-1].date()) if len(out) else None,
            'true_main': int(out['true_main'].iloc[-1]) if len(out) else None,
            'false_fire': int(out['false_fire'].iloc[-1]) if len(out) else None,
            'dip_accum': int(out['dip_accum'].iloc[-1]) if len(out) else None,
            'main_net': float(main.iloc[-1]) if len(main) else None,
            'sentiment_state': sentiment_state,
        },
        'rule_defs': {
            '真主线': '涨幅>0 且 主力净流入>0 → 顺向确认',
            '虚火': '涨幅>0 但 主力净流出<0 → 降级/回避',
            '抗跌吸筹': '涨幅<0 但 主力净流入>0 → 退潮日反向布局核心资产',
        },
    }


def parse_date(s):
    s = s.astype(str).str.strip()
    pure = s.str.fullmatch(r'\d{8}')
    out = pd.Series(pd.NaT, index=s.index, dtype='datetime64[ns]')
    if pure.any():
        out.loc[pure] = pd.to_datetime(s.loc[pure], format='%Y%m%d', errors='coerce')
    if (~pure).any():
        out.loc[~pure] = pd.to_datetime(s.loc[~pure], errors='coerce')
    return out


def _self_test():
    print('=' * 68)
    print('第1步 · 宽度子模块 + 资金流三规则 自测')
    print('=' * 68)
    here = os.path.dirname(os.path.abspath(__file__))
    bp = os.path.join(here, 'breadth_daily.csv')
    if os.path.exists(bp):
        b = pd.read_csv(bp)
        bf = build_breadth_frame(b)
        print('\n宽度指标（最近1日）:')
        print(bf.tail(1)[['R', 'TRIN', 'Vr', 'up_ratio', 'broken_rate', 'joint_label']].to_string())
        print('\n注：TRIN/Vr 因缺上涨下跌成交额/全市场成交额 → NaN（不伪造，待补数）')
    else:
        print('breadth_daily.csv 不存在，跳过宽度自测')

    fp = os.path.join(here, 'fund_flow_market.csv')
    if os.path.exists(fp):
        flow = pd.read_csv(fp)
        res = fund_flow_rules(flow)
        print('\n资金流三规则（最近1日）:')
        print(res['latest'])
        print('\n规则定义:', res['rule_defs'])
        f = res['frame']
        print(f"\n全样本统计: 真主线{int(f['true_main'].sum())}日 / 虚火{int(f['false_fire'].sum())}日 / 抗跌吸筹{int(f['dip_accum'].sum())}日")
    print('\n自测完成')


if __name__ == '__main__':
    _self_test()
