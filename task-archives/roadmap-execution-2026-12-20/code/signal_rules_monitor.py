# -*- coding: utf-8 -*-
"""第2步 · 监控层规则增强（混入 parameter_monitor / risk_management）

五条规则（来源：博主方法论解析 P0/P1，均已注明口径来源）：
1. 信号三态机：顺信号 / 退潮日反向 / 极差<25弃用
2. 极差<25弃用：当日各主题 signal 分 max-min < 25 → 信号无区分度，弃用
3. 1日发酵窗口：高信号主题首日不否定，留 1 个交易日发酵
4. R-TRIN 联合判读：R极端但TRIN不极端 → 抑制切换（见 breadth_signals）
5. ATM IV 变化率：看隐波变化率而非绝对值（>阈值预警情绪突变）

用法：
    from signal_rules_monitor import SignalRulesMixin
    class EnhancedMonitor(SignalRulesMixin, ParameterMonitor): pass
    class EnhancedRisk(SignalRulesMixin, RiskManager): pass
或独立调用：SignalRulesMixin().check_xxx(...)
"""
import numpy as np
import pandas as pd
from datetime import datetime


class SignalRulesMixin:
    """信号规则混入类：所有方法无状态依赖，可独立调用也可混入。"""

    RULES_CONFIG = {
        'signal_tristate': {
            'range_discard': 25,        # 极差<25弃用（博主明确：05号）
            'ferment_days': 1,          # 1日发酵窗口（博主明确：09号）
            'ebb_reverse': True,        # 退潮日反向使用（博主明确：13号）
            'source': '博主明确口径',
        },
        'r_trin_joint': {
            'r_high': 1.5, 'r_low': 0.6, 'trin_neutral': 1.2,
            'source': '博主明确口径(01/12/16)',
        },
        'atm_iv_change': {
            'lookback': 5,              # 5日变化率
            'surge_threshold': 0.30,    # 隐波5日涨幅>30%预警情绪突变
            'source': '变化率口径博主明确(01)，阈值30%按常见做法补齐(待审计)',
        },
    }

    # ---------- 规则1+2：信号三态机 + 极差弃用 ----------
    def check_signal_tristate(self, theme_scores, sentiment_state='修复',
                              prev_theme_scores=None):
        """theme_scores: dict {主题名: signal分0-100}"""
        cfg = self.RULES_CONFIG['signal_tristate']
        if not theme_scores:
            return {'state': '弃用', 'reason': '无信号', 'action': 'hold'}

        vals = list(theme_scores.values())
        spread = max(vals) - min(vals)
        top_theme = max(theme_scores, key=theme_scores.get)

        # 极差<25 → 弃用
        if spread < cfg['range_discard']:
            return {
                'state': '弃用', 'spread': round(spread, 2),
                'reason': f'信号极差{spread:.1f}<{cfg["range_discard"]}，无区分度',
                'action': 'discard', 'top_theme': None,
            }
        # 退潮日 → 反向使用（低信号高资金=抗跌核心）
        if sentiment_state in ('退潮', '冰点') and cfg['ebb_reverse']:
            bottom_theme = min(theme_scores, key=theme_scores.get)
            return {
                'state': '逆信号', 'spread': round(spread, 2),
                'reason': f'{sentiment_state}态→反向使用，低信号主题[{bottom_theme}]或为抗跌核心',
                'action': 'reverse', 'top_theme': bottom_theme,
            }
        # 高信号首日 → 发酵窗口（若上期该主题也是最高，则已发酵，可确认）
        if prev_theme_scores is None:
            fermented = False
        else:
            prev_top = max(prev_theme_scores, key=prev_theme_scores.get) if prev_theme_scores else None
            fermented = (prev_top == top_theme)
        if not fermented:
            return {
                'state': '顺信号(待发酵)', 'spread': round(spread, 2),
                'reason': f'高信号主题[{top_theme}]首日，留{cfg["ferment_days"]}日发酵窗口',
                'action': 'observe', 'top_theme': top_theme,
            }
        return {
            'state': '顺信号', 'spread': round(spread, 2),
            'reason': f'高信号主题[{top_theme}]已发酵确认',
            'action': 'follow', 'top_theme': top_theme,
        }

    # ---------- 规则3：R-TRIN 联合判读（委托 breadth_signals） ----------
    def check_r_trin_joint(self, r, trin):
        try:
            from breadth_signals import r_trin_joint
            cfg = self.RULES_CONFIG['r_trin_joint']
            return r_trin_joint(r, trin, cfg['r_high'], cfg['r_low'], cfg['trin_neutral'])
        except Exception as e:
            return {'signal': 0, 'label': '错误', 'note': str(e)[:60]}

    # ---------- 规则4：ATM IV 变化率 ----------
    def check_atm_iv_change(self, atm_iv_series):
        """atm_iv_series: 日期索引的 ATM IV 序列"""
        cfg = self.RULES_CONFIG['atm_iv_change']
        s = pd.to_numeric(atm_iv_series, errors='coerce').replace([np.inf, -np.inf], np.nan).dropna()
        if len(s) < cfg['lookback'] + 1:
            return {'alert': False, 'note': '数据不足', 'change': None}
        cur = s.iloc[-1]
        prev = s.iloc[-1 - cfg['lookback']]
        chg = (cur - prev) / prev if prev != 0 else 0.0
        surge = chg > cfg['surge_threshold']
        return {
            'alert': surge,
            'change': round(float(chg), 4),
            'lookback': cfg['lookback'],
            'current': round(float(cur), 4),
            'note': (f'ATM IV 5日+{chg:.1%}>{cfg["surge_threshold"]:.0%}，情绪突变预警'
                     if surge else f'ATM IV 5日变化{chg:+.1%}，正常'),
            'source': cfg['source'],
        }

    # ---------- 汇总供监控器调用 ----------
    def generate_signal_rules_report(self, theme_scores, sentiment_state='修复',
                                     prev_theme_scores=None, r=None, trin=None,
                                     atm_iv_series=None):
        return {
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'signal_tristate': self.check_signal_tristate(theme_scores, sentiment_state, prev_theme_scores),
            'r_trin_joint': self.check_r_trin_joint(r, trin),
            'atm_iv_change': self.check_atm_iv_change(atm_iv_series) if atm_iv_series is not None else None,
        }


# ---------- 风控侧规则（混入 RiskManager） ----------
class RiskRulesMixin:
    """风控规则混入：情绪态 → 仓位上限乘子 + 最小持续期约束。"""

    def emotion_position_multiplier(self, emotion_state, position_cap=None):
        """把情绪状态机的仓位上限转成 risk_management 的乘子。
        注意：这是"风险侧门控"，不直接生成买卖信号。"""
        caps = {'冰点': 0.3, '退潮': 0.4, '分歧': 0.7, '修复': 1.0, '过热': 0.6}
        cap = position_cap if position_cap is not None else caps.get(emotion_state, 1.0)
        return {
            'state': emotion_state, 'multiplier': float(cap),
            'note': f'{emotion_state}态 → 仓位上限{cap:.0%}',
            'is_risk_gate': True,
        }

    def apply_signal_gate(self, position_size, signal_rules_report):
        """根据信号三态机结果门控仓位（弃用→0，逆信号→减半，发酵期→观察仓）"""
        action = signal_rules_report.get('signal_tristate', {}).get('action', 'follow')
        factor = {'discard': 0.0, 'observe': 0.5, 'reverse': 0.5, 'follow': 1.0}.get(action, 1.0)
        return {
            'gated_position': round(float(position_size) * factor, 4),
            'gate_factor': factor, 'action': action,
        }


def _self_test():
    print('=' * 68)
    print('第2步 · 监控层五条规则 自测')
    print('=' * 68)
    m = SignalRulesMixin()
    print('\n[规则1/2] 信号三态机:')
    cases = [
        ({'AI算力': 74.7, '消费': 73.9, '券商': 74.2}, '修复', None, '极差<25弃用'),
        ({'AI算力': 28.3, '消费': 74.7, '券商': 50.0}, '退潮', None, '退潮日反向'),
        ({'AI算力': 90.0, '消费': 40.0, '券商': 55.0}, '修复', None, '高信号首日发酵'),
        ({'AI算力': 90.0, '消费': 40.0, '券商': 55.0}, '修复', {'AI算力': 88.0}, '已发酵确认'),
    ]
    for scores, st, prev, tag in cases:
        r = m.check_signal_tristate(scores, st, prev)
        print(f'  {tag}: {r["state"]} | {r["reason"]}')

    print('\n[规则3] R-TRIN 联合判读:')
    for r, t, tag in [(5.94, 1.89, '上涨集中型'), (0.23, 0.41, '缩量普跌'), (2.5, 0.8, '健康普涨')]:
        out = m.check_r_trin_joint(r, t)
        print(f'  {tag}: {out["label"]} | {out["note"]}')

    print('\n[规则4] ATM IV 变化率:')
    import numpy as np
    iv = pd.Series(np.linspace(0.12, 0.17, 10))  # 5日涨幅明显
    print(' ', m.check_atm_iv_change(iv))

    print('\n[风控门控] 情绪态仓位乘子:')
    rm = RiskRulesMixin()
    for st in ['冰点', '退潮', '分歧', '修复', '过热']:
        print(' ', rm.emotion_position_multiplier(st))
    print('\n自测完成')


if __name__ == '__main__':
    _self_test()
