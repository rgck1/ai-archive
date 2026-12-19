# -*- coding: utf-8 -*-
"""抗跌吸筹 · 板块资金层重跑（补数后）

承接 roadmap 第1步留下的缺口：大盘层"抗跌吸筹"天然难触发（全市场主力净额几乎恒为负），
本模块补入板块资金数据（同花顺行业资金流），按博主原意做三层判定：

  抗跌吸筹 = 大盘退潮/分化(条件1) + 板块主力净流入(条件2) + 多周期资金持续性(条件3)

- 条件1 大盘环境：上证跌 或 深证跌 或 全市场主力净流出（分化/退潮日）
- 条件2 板块承接：板块主力净额 > 0（当日真金白银流入）
- 条件3 中期资金底盘：3/5/10/20 日累计净额中至少 N 个为正（默认≥2，剔除单日脉冲）
  注：正值可能集中在 10/20 日（中期）而 3/5 日为负——即"短线流出、中线承接、当日回流"，
      恰合博主"退潮日反向布局核心资产"本意，不等于字面意义的"每日持续流入"。

输出：
- 板块级三规则（真主线/虚火/抗跌吸筹）清单
- 与 ETF 选基层联动：抗跌吸筹集中在价值/防御板块 → 红利低波信号确认
- 落盘 result JSON 供报告与审计引用
"""
import os
import json
from datetime import datetime

import pandas as pd

import breadth_signals as bs

HERE = os.path.dirname(os.path.abspath(__file__))
SNAPSHOT = os.path.join(HERE, 'sector_fund_flow.csv')
PERIODS = os.path.join(HERE, 'sector_fund_flow_periods.csv')
MARKET = os.path.join(HERE, 'fund_flow_market.csv')
RESULT = os.path.join(HERE, 'sector_dip_accum_result.json')

# 判定阈值（口径来源标注）
CFG = {
    'dip_persist_min': 2,        # 多周期净额为正的最少周期数（常见做法补齐，待审计）
    'strong_inflow_yi': 5.0,     # 强承接：单日净额>5亿（常见做法补齐，待审计）
    'value_sectors': [           # 价值/防御板块（红利低波代理）
        '银行', '白酒', '饮料制造', '电力', '石油加工贸易',
        '港口航运', '公路铁路运输', '机场航运', '煤炭开采加工', '保险',
    ],
}


def market_regime(flow_df):
    """判定大盘环境：退潮/分化/普涨。"""
    d = flow_df.copy()
    d['date'] = bs.parse_date(d['日期'])
    d = d.dropna(subset=['date']).sort_values('date')
    last = d.iloc[-1]
    sh = pd.to_numeric(pd.Series([last['上证-涨跌幅']]), errors='coerce').iloc[0]
    sz = pd.to_numeric(pd.Series([last['深证-涨跌幅']]), errors='coerce').iloc[0]
    main = pd.to_numeric(pd.Series([last['主力净流入-净额']]), errors='coerce').iloc[0]
    date_str = last['date'].strftime('%Y-%m-%d')

    if sh < 0 and sz < 0:
        regime = '退潮'       # 双指同跌
    elif (sh < 0) != (sz < 0) or main < 0:
        regime = '分化'       # 涨跌分化 或 主力大幅净流出
    else:
        regime = '普涨'
    is_risk_off = regime in ('退潮', '分化')
    return {
        'date': date_str, 'regime': regime, 'is_risk_off': is_risk_off,
        'sh_pct': float(sh), 'sz_pct': float(sz), 'main_net_yuan': float(main),
        'note': f'上证{sh:+.2f}% / 深证{sz:+.2f}% / 主力净额{main/1e8:+.1f}亿',
    }


def build_sector_view(snap_df, periods_df, regime):
    """构造板块级三规则 + 抗跌吸筹三层确认。"""
    s = snap_df.copy()
    s['pct_chg'] = pd.to_numeric(s['pct_chg'], errors='coerce')
    s['main_net'] = pd.to_numeric(s['main_net'], errors='coerce')

    # 多周期净额透视（每个板块有几个周期为正）
    pos_count = {}
    detail = {}
    if periods_df is not None and len(periods_df):
        p = periods_df.copy()
        p['main_net'] = pd.to_numeric(p['main_net'], errors='coerce')
        for name, g in p.groupby('name'):
            pos = int((g['main_net'] > 0).sum())
            total = len(g)
            pos_count[name] = pos
            detail[name] = {r['period']: float(r['main_net']) for _, r in g.iterrows()}
            detail[name]['_total'] = total

    s['persist'] = s['name'].map(pos_count).fillna(0).astype(int)
    s['period_detail'] = s['name'].map(detail)

    # 三规则（板块层，博主口径）
    s['rule'] = '中性'
    s.loc[(s['pct_chg'] > 0) & (s['main_net'] > 0), 'rule'] = '真主线'
    s.loc[(s['pct_chg'] > 0) & (s['main_net'] < 0), 'rule'] = '虚火'
    s.loc[(s['pct_chg'] < 0) & (s['main_net'] > 0), 'rule'] = '抗跌吸筹(原口径)'

    # 抗跌吸筹（三层确认，博主原意）
    risk_off = regime['is_risk_off']
    cond2 = s['main_net'] > 0
    cond3 = s['persist'] >= CFG['dip_persist_min']
    s['dip_accum'] = ((pd.Series(risk_off, index=s.index)) & cond2 & cond3).astype(int)
    s['strong_accum'] = ((s['dip_accum'] == 1) &
                         (s['main_net'] > CFG['strong_inflow_yi'])).astype(int)

    # 价值/防御属性
    s['is_value'] = s['name'].isin(CFG['value_sectors']).astype(int)
    return s


def link_to_etf(sector_view):
    """与 ETF 选基层联动：抗跌吸筹是否集中在价值防御板块。"""
    dip = sector_view[sector_view['dip_accum'] == 1]
    if len(dip) == 0:
        return {'signal': '无吸筹', 'confirmed': False, 'note': '当日无板块满足三层确认'}
    value_cnt = int(dip['is_value'].sum())
    total = len(dip)
    ratio = value_cnt / total
    if ratio >= 0.5:
        sig, conf = '红利低波', True
        note = f'抗跌吸筹 {total} 板块中价值防御 {value_cnt} 个（{ratio:.0%}）→ 红利低波信号确认'
    elif value_cnt == 0:
        sig, conf = '小盘成长', True
        note = f'抗跌吸筹 {total} 板块全为成长/主题 → 小盘成长信号确认'
    else:
        sig, conf = '分化', False
        note = f'抗跌吸筹价值占比 {ratio:.0%}（介于中间）→ 风格信号降级观察'
    return {'signal': sig, 'confirmed': conf, 'note': note,
            'value_cnt': value_cnt, 'total': total}


def main():
    print('=' * 68)
    print('抗跌吸筹 · 板块资金层重跑（补数后）')
    print('=' * 68)

    flow = pd.read_csv(MARKET)
    regime = market_regime(flow)
    print(f"\n[大盘环境] {regime['date']} {regime['regime']}  "
          f"{'风险偏好收缩' if regime['is_risk_off'] else '风险偏好扩张'}")
    print(f"  {regime['note']}")

    snap = pd.read_csv(SNAPSHOT)
    periods = pd.read_csv(PERIODS) if os.path.exists(PERIODS) else None
    view = build_sector_view(snap, periods, regime)

    print(f"\n[板块三规则] 共 {len(view)} 行业")
    print(f"  真主线: {int((view['rule']=='真主线').sum())}  "
          f"虚火: {int((view['rule']=='虚火').sum())}  "
          f"抗跌吸筹(原口径): {int((view['rule']=='抗跌吸筹(原口径)').sum())}")

    dip = view[view['dip_accum'] == 1].sort_values('main_net', ascending=False)
    print(f"\n[抗跌吸筹·三层确认] {len(dip)} 个板块（大盘{'退潮/分化' if regime['is_risk_off'] else '非退潮'}"
          f" + 主力净流入 + 多周期≥{CFG['dip_persist_min']}正）")
    if len(dip):
        show = dip[['name', 'pct_chg', 'main_net', 'persist', 'is_value']].head(15)
        print(show.to_string(index=False,
                             header=['板块', '涨跌%', '净额(亿)', '持续周期', '价值']))
    else:
        print('  （无）')

    link = link_to_etf(view)
    print(f"\n[ETF联动] {link['signal']} / {'确认' if link['confirmed'] else '观察'}")
    print(f"  {link['note']}")

    # 阈值敏感性（persist_min 1~4）
    orig = CFG['dip_persist_min']
    sensitivity = {}
    for k in range(1, 5):
        CFG['dip_persist_min'] = k
        v = build_sector_view(snap, periods, regime)
        names = v[v['dip_accum'] == 1]['name'].tolist()
        sensitivity[f'persist_min={k}'] = {'count': len(names), 'sectors': names}
    CFG['dip_persist_min'] = orig
    print('\n[阈值敏感性] ' + ' | '.join(
        f"{k.split('=')[1]}:{v['count']}板块" for k, v in sensitivity.items()))

    # 落盘
    result = {
        'updated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'regime': regime,
        'config': CFG,
        'rule_counts': {
            '真主线': int((view['rule'] == '真主线').sum()),
            '虚火': int((view['rule'] == '虚火').sum()),
            '抗跌吸筹_原口径': int((view['rule'] == '抗跌吸筹(原口径)').sum()),
            '抗跌吸筹_三层确认': int(len(dip)),
            '强承接': int(view['strong_accum'].sum()),
        },
        'dip_accum_sectors': [
            {
                'name': r['name'], 'pct_chg': float(r['pct_chg']),
                'main_net_yi': float(r['main_net']), 'persist': int(r['persist']),
                'is_value': int(r['is_value']),
                'period_detail': r['period_detail'],
            }
            for _, r in dip.iterrows()
        ],
        'etf_link': link,
        'sensitivity': sensitivity,
        'caveat': '条件3为正的周期可能集中在10/20日而3/5日为负（短线流出、中线承接、当日回流），'
                  '合博主"退潮日反向布局核心资产"本意，不等于字面意义的每日持续流入；'
                  '注意：周期差分还原后仅银行为真·持续承接(6-10日+11-20日双正)，'
                  '白酒/电力为单点回流——详见 continuity_analysis.py / continuity_analysis_result.json',
        'note': '板块资金来自同花顺当日快照+多周期；历史单日序列需东财hist接口（限流中，待补）',
    }
    with open(RESULT, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"\n结果已落盘: {os.path.basename(RESULT)}")


if __name__ == '__main__':
    main()
