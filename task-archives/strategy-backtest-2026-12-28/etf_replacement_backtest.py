"""
ETF替代回测脚本
为时间过短的ETF选择同类型替代ETF，并运行回测
"""

import json
import pandas as pd
import os
from datetime import datetime, timedelta
import numpy as np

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
    """计算收益率"""
    mask = (df['date'] >= start_date) & (df['date'] <= end_date)
    df_period = df[mask]
    
    if len(df_period) < 2:
        return None, None, None
    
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
    
    return annual_return, max_drawdown, len(df_period)

def run_backtest(original_code, alternative_codes, start_date='2020-01-01', end_date='2023-12-31'):
    """运行回测比较"""
    results = []
    
    # 原始ETF
    original_data = load_etf_data(original_code)
    if original_data is not None:
        orig_annual, orig_drawdown, orig_days = calculate_returns(original_data, start_date, end_date)
        if orig_annual is not None:
            results.append({
                'code': original_code,
                'name': f'原始_{original_code}',
                'annual_return': orig_annual,
                'max_drawdown': orig_drawdown,
                'trading_days': orig_days,
                'is_original': True
            })
    
    # 替代ETF
    for alt_code in alternative_codes[:3]:  # 只测试前3个替代
        alt_data = load_etf_data(alt_code)
        if alt_data is not None:
            alt_annual, alt_drawdown, alt_days = calculate_returns(alt_data, start_date, end_date)
            if alt_annual is not None:
                results.append({
                    'code': alt_code,
                    'name': f'替代_{alt_code}',
                    'annual_return': alt_annual,
                    'max_drawdown': alt_drawdown,
                    'trading_days': alt_days,
                    'is_original': False
                })
    
    return results

def main():
    """主函数"""
    print("开始ETF替代回测...")
    
    # 加载替换计划
    replacement_plan = load_replacement_plan()
    
    # 回测参数
    test_start_date = '2020-01-01'
    test_end_date = '2023-12-31'
    
    backtest_results = []
    
    for i, item in enumerate(replacement_plan[:10]):  # 先测试前10个
        original = item['original']
        alternatives = item['alternatives']
        
        print(f'\\n{i+1}. 原始ETF: {original["code"]} - {original["name"]} ({original["days"]}天)')
        
        # 运行回测
        results = run_backtest(original['code'], [alt['code'] for alt in alternatives], test_start_date, test_end_date)
        
        if results:
            print(f'回测结果 ({test_start_date} 至 {test_end_date}):')
            for result in results:
                print(f'  {result["name"]}: 年化收益率={result["annual_return"]:.2%}, 最大回撤={result["max_drawdown"]:.2%}, 交易天数={result["trading_days"]}')
            
            # 保存结果
            backtest_results.append({
                'original': original,
                'alternatives': alternatives,
                'backtest': results,
                'test_period': f'{test_start_date} 至 {test_end_date}'
            })
        else:
            print(f'  回测失败：数据不足')
    
    # 保存回测结果
    with open('etf_replacement_backtest_results.json', 'w', encoding='utf-8') as f:
        json.dump(backtest_results, f, ensure_ascii=False, indent=2, default=str)
    
    print(f'\\n回测完成，结果已保存到 etf_replacement_backtest_results.json')
    print(f'共测试了 {len(backtest_results)} 个ETF的替代方案')

if __name__ == '__main__':
    main()