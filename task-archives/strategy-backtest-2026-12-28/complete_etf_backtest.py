"""
完整的ETF回测脚本
包含所有ETF的回测，包括时间过短的ETF使用替代方案
"""

import json
import pandas as pd
import os
from datetime import datetime, timedelta
import numpy as np
import glob

def load_etf_pool():
    """加载ETF标的池"""
    with open('output/wudim_data/universe/universe_etf.json', 'r', encoding='utf-8') as f:
        universe = json.load(f)
    return universe['etfs']

def load_replacement_plan():
    """加载ETF替换计划"""
    with open('etf_replacement_plan.json', 'r', encoding='utf-8') as f:
        return json.load(f)

def load_etf_data(code):
    """加载ETF历史数据"""
    file_path = f'output/wudim_data/etf_universe/{code}.csv'
    if os.path.exists(file_path):
        try:
            df = pd.read_csv(file_path)
            if len(df) > 0:
                df['date'] = pd.to_datetime(df['date'])
                df = df.sort_values('date')
                return df
        except Exception as e:
            print(f'Error loading {code}: {e}')
    return None

def calculate_returns(df, start_date, end_date):
    """计算收益率指标"""
    mask = (df['date'] >= start_date) & (df['date'] <= end_date)
    df_period = df[mask]
    
    if len(df_period) < 2:
        return None, None, None, None, None
    
    # 计算日收益率
    df_period['daily_return'] = df_period['close'].pct_change()
    
    # 计算累计收益率
    df_period['cumulative_return'] = (1 + df_period['daily_return']).cumprod() - 1
    
    # 计算年化收益率
    days = (df_period['date'].iloc[-1] - df_period['date'].iloc[0]).days
    if days > 0:
        annual_return = (1 + df_period['cumulative_return'].iloc[-1]) ** (365 / days) - 1
    else:
        annual_return = 0
    
    # 计算最大回撤
    cumulative = (1 + df_period['daily_return']).cumprod()
    running_max = cumulative.expanding().max()
    drawdown = (cumulative - running_max) / running_max
    max_drawdown = drawdown.min()
    
    # 计算夏普比率（假设无风险利率为3%）
    risk_free_rate = 0.03
    excess_returns = df_period['daily_return'] - (risk_free_rate / 252)
    sharpe_ratio = np.sqrt(252) * excess_returns.mean() / excess_returns.std() if excess_returns.std() > 0 else 0
    
    # 计算胜率
    positive_returns = (df_period['daily_return'] > 0).sum()
    win_rate = positive_returns / len(df_period['daily_return'].dropna())
    
    return annual_return, max_drawdown, sharpe_ratio, win_rate, len(df_period)

def get_etf_type_by_code(code, name):
    """根据ETF代码和名称判断ETF类型"""
    code_str = str(code)
    name_str = str(name).lower() if name else ''
    
    if code_str.startswith('51'):
        if code_str.startswith('510'):
            if '50' in code_str:
                return '大盘指数-上证50'
            elif '300' in code_str:
                return '大盘指数-沪深300'
            elif '500' in code_str:
                return '中盘指数-中证500'
            elif '180' in code_str:
                return '大盘指数-上证180'
            else:
                return '其他指数'
        elif code_str.startswith('511'):
            return '债券ETF'
        elif code_str.startswith('512'):
            return '行业ETF'
        elif code_str.startswith('513'):
            return '跨境ETF'
        elif code_str.startswith('518'):
            return '商品ETF'
        else:
            return '股票指数ETF'
    elif code_str.startswith('15') or code_str.startswith('16'):
        if code_str.startswith('159'):
            if '300' in code_str:
                return '大盘指数-沪深300'
            elif '500' in code_str:
                return '中盘指数-中证500'
            elif '100' in code_str:
                return '大盘指数-深证100'
            else:
                return '深交所ETF'
        elif code_str.startswith('158'):
            return '跨境ETF'
        else:
            return '深交所ETF'
    else:
        return '其他ETF'

def run_complete_backtest(start_date='2020-01-01', end_date='2023-12-31'):
    """运行完整的ETF回测"""
    print(f"开始完整ETF回测 ({start_date} 至 {end_date})...")
    
    # 加载ETF池和替换计划
    all_etfs = load_etf_pool()
    etf_dict = {etf['code']: etf for etf in all_etfs}
    replacement_plan = load_replacement_plan()
    
    # 创建替换映射
    replacement_map = {}
    for item in replacement_plan:
        original_code = item['original']['code']
        if item['alternatives']:
            replacement_map[original_code] = item['alternatives'][0]['code']  # 使用第一个替代
    
    # 获取所有ETF文件
    etf_files = glob.glob('output/wudim_data/etf_universe/*.csv')
    
    backtest_results = []
    type_results = {}
    
    for file_path in etf_files:
        code = os.path.basename(file_path).replace('.csv', '')
        
        # 检查是否需要替换
        if code in replacement_map:
            actual_code = replacement_map[code]
            is_replacement = True
        else:
            actual_code = code
            is_replacement = False
        
        # 加载数据
        df = load_etf_data(actual_code)
        if df is None:
            continue
        
        # 计算收益指标
        annual_return, max_drawdown, sharpe_ratio, win_rate, trading_days = calculate_returns(
            df, start_date, end_date
        )
        
        if annual_return is None:
            continue
        
        # 获取ETF信息
        etf_info = etf_dict.get(code, {})
        etf_type = get_etf_type_by_code(code, etf_info.get('name', ''))
        
        result = {
            'code': code,
            'name': etf_info.get('name', '未知'),
            'actual_code': actual_code,
            'is_replacement': is_replacement,
            'etf_type': etf_type,
            'annual_return': annual_return,
            'max_drawdown': max_drawdown,
            'sharpe_ratio': sharpe_ratio,
            'win_rate': win_rate,
            'trading_days': trading_days,
            'data_start': df['date'].min().strftime('%Y-%m-%d'),
            'data_end': df['date'].max().strftime('%Y-%m-%d')
        }
        
        backtest_results.append(result)
        
        # 按类型统计
        if etf_type not in type_results:
            type_results[etf_type] = []
        type_results[etf_type].append(result)
    
    # 按年化收益率排序
    backtest_results.sort(key=lambda x: x['annual_return'], reverse=True)
    
    # 输出结果
    print(f"\\n=== 回测结果汇总 ===")
    print(f"总ETF数量: {len(backtest_results)}")
    print(f"原始ETF: {len([r for r in backtest_results if not r['is_replacement']])}")
    print(f"替代ETF: {len([r for r in backtest_results if r['is_replacement']])}")
    
    print(f"\\n=== 年化收益率排名前10 ===")
    for i, result in enumerate(backtest_results[:10]):
        status = "替代" if result['is_replacement'] else "原始"
        print(f"{i+1}. {status} {result['code']} - {result['name']}")
        print(f"   年化收益率: {result['annual_return']:.2%}, 最大回撤: {result['max_drawdown']:.2%}")
        print(f"   夏普比率: {result['sharpe_ratio']:.2f}, 胜率: {result['win_rate']:.2%}")
    
    print(f"\\n=== 按类型统计 ===")
    for etf_type, results in sorted(type_results.items(), key=lambda x: len(x[1]), reverse=True):
        if results:
            avg_return = np.mean([r['annual_return'] for r in results])
            avg_drawdown = np.mean([r['max_drawdown'] for r in results])
            count = len(results)
            print(f"{etf_type}: {count}只, 平均年化收益率: {avg_return:.2%}, 平均最大回撤: {avg_drawdown:.2%}")
    
    # 保存结果
    results = {
        'test_period': f'{start_date} 至 {end_date}',
        'total_etfs': len(backtest_results),
        'original_etfs': len([r for r in backtest_results if not r['is_replacement']]),
        'replacement_etfs': len([r for r in backtest_results if r['is_replacement']]),
        'results': backtest_results,
        'type_statistics': {etf_type: {
            'count': len(results),
            'avg_return': np.mean([r['annual_return'] for r in results]),
            'avg_drawdown': np.mean([r['max_drawdown'] for r in results]),
            'sharpe_ratio': np.mean([r['sharpe_ratio'] for r in results])
        } for etf_type, results in type_results.items()}
    }
    
    with open('complete_etf_backtest_results.json', 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=2, default=str)
    
    print(f"\\n完整回测结果已保存到 complete_etf_backtest_results.json")
    
    return results

if __name__ == '__main__':
    run_complete_backtest()