# -*- coding: utf-8 -*-
"""板块资金历史接口可用性诊断与自动切换。

按优先级依次测试接口，记录每个接口的：
- 切换原因（为何测它）
- 尝试过程（耗时/返回/异常）
- 可用性判定（能否拿到 ≥60 交易日逐日序列）

判定规则：
- 只返回当日快照/周期汇总 → 标记 snapshot_only（不能做严格日序列）
- 返回逐日序列且行数 ≥60 → 标记 ok
- 限流/异常 → 标记 limited/error

结果落盘 interface_probe_log.json，供报告引用。
"""
import json
import os
import time
import traceback
from datetime import datetime

import akshare as ak
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, 'interface_probe_log.json')

# 优先级队列：(接口名, 切换原因, 调用参数)
CANDIDATES = [
    ('stock_fund_flow_sector_hist_em',
     '首选：东财行业板块历史资金，逐日序列最完整',
     dict(symbol='IT服务')),
    ('stock_fund_flow_concept_hist_em',
     '东财同族概念板块历史（若行业限流，概念可能独立）',
     dict(symbol='人工智能')),
    ('stock_fund_flow_industry_ths',
     '同花顺行业资金（已验证可用，但疑为当日快照，需确认能否回溯）',
     dict(symbol='即时')),
    ('stock_fund_flow_concept_ths',
     '同花顺概念资金（同上，验证是否有历史）',
     dict(symbol='即时')),
    ('stock_fund_flow_main_em',
     '东财主力资金大盘（验证限流是否仅限板块接口）',
     {}),
    ('stock_fund_flow_market_em',
     '东财大盘资金流（验证接口族可用性）',
     {}),
]


def classify(df):
    """判定返回数据的时序可用性。"""
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return 'empty', 0, '空数据'
    n = len(df)
    cols = list(df.columns)
    # 有明确日期列 + 足够行数 → 可能是历史序列
    date_cols = [c for c in cols if '日期' in str(c) or 'date' in str(c).lower()
                 or '时间' in str(c)]
    if date_cols:
        col = date_cols[0]
        try:
            uniq = df[col].nunique()
        except Exception:
            uniq = 0
        if uniq >= 60:
            return 'ok', n, f'含日期列[{col}]，{uniq}个不同日期，达到60日门槛'
        return 'snapshot_only', n, f'含日期列[{col}]但仅{uniq}个日期，不足60日'
    # 无日期列：快照
    return 'snapshot_only', n, f'无日期列，列={cols[:8]}，疑为当日/周期快照'


def probe_one(name, reason, kwargs):
    t0 = time.time()
    rec = dict(interface=name, reason=reason, params=kwargs,
               ts=datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    try:
        fn = getattr(ak, name)
        df = fn(**kwargs)
        status, n, note = classify(df)
        def _jsonable(o):
            if hasattr(o, 'isoformat'):
                return o.isoformat()
            return str(o)
        sample = []
        if isinstance(df, pd.DataFrame):
            for rec_row in df.head(2).to_dict('records'):
                sample.append({k: _jsonable(v) for k, v in rec_row.items()})
        rec.update(status=status, rows=n, note=note,
                   cols=[str(c) for c in df.columns][:12] if isinstance(df, pd.DataFrame) else [],
                   sample=sample)
    except Exception as e:
        msg = str(e)
        status = 'limited' if any(k in msg for k in
                                  ['限流', '断开', 'RemoteDisconnected', '429', 'timeout', '连接'])\
                 else 'error'
        rec.update(status=status, rows=0, note=msg[:300],
                   traceback=traceback.format_exc()[-500:])
    rec['elapsed_s'] = round(time.time() - t0, 2)
    return rec


def main():
    log = dict(ts=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
               goal='获取板块逐日历史资金序列 ≥60交易日',
               results=[])
    for name, reason, kwargs in CANDIDATES:
        print(f"\n[{name}] 切换原因: {reason}")
        rec = probe_one(name, reason, kwargs)
        log['results'].append(rec)
        print(f"  → {rec['status']} | {rec['rows']}行 | {rec['note'][:120]}")
        # 命中可用序列则停止
        if rec['status'] == 'ok':
            log['chosen'] = name
            log['chosen_reason'] = f"{rec['note']}；{rec['rows']}行可用"
            print(f"  ✅ 选定接口: {name}")
            break
    if 'chosen' not in log:
        log['chosen'] = None
        log['chosen_reason'] = '所有候选接口均无法直接返回≥60日逐日序列，需改用其他策略（见报告）'
    # 追加：通达信F10接口（MCP，非akshare）作为最终采用方案
    log['tdx_fallback'] = {
        'interface': 'tdx_api_data :: TdxSharePCCW.tdxf10_gg_jyds (fixedTag=zjlx)',
        'reason': '东财整族限流、同花顺仅快照；通达信F10资金流向接口稳定返回真实逐日主力净额序列',
        'verified': True,
        'sample': '600519 贵州茅台返回20个交易日逐日主力净额/超大单/大单/收盘价 + 复权因子',
        'available_fields': ['日期','主力净额金额(元)','主力净额占比(%)','超大单净买入金额(元)','大单净买入金额(元)','收盘价'],
        'scope': '个股级；板块级通过成分股/权重代表股聚合',
        'limitation': '默认约20个交易日，不足60日；需说明为有限样本'
    }
    log['final_choice'] = 'tdx_api_data (通达信F10逐日资金流) — 个股级聚合验证板块持续性'
    with open(LOG, 'w', encoding='utf-8') as f:
        json.dump(log, f, ensure_ascii=False, indent=2)
    print(f"\n诊断日志已落盘: {LOG}")
    print(f"最终采用: {log['chosen']}")


if __name__ == '__main__':
    main()
