#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
快速参数测试：测试几个关键参数组合
"""

import pandas as pd
import numpy as np
import json
import os
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')

def quick_param_test():
    """快速参数测试"""
    
    # 测试几个关键参数组合
    param_combinations = [
        (12, 2.3), (12, 2.5), (12, 2.7),
        (15, 2.3), (15, 2.5), (15, 2.7),
        (18, 2.3), (18, 2.5), (18, 2.7)
    ]
    
    print(f"开始快速参数测试：{len(param_combinations)} 种组合")
    
    results = []
    
    for window, k in param_combinations:
        print(f"测试 window={window}, k={k}...")
        
        try:
            # 修改run_analysis.py的参数
            with open('run_analysis.py', 'r', encoding='utf-8') as f:
                content = f.read()
            
            # 替换参数
            content = content.replace(f"'window': {window}", f"'window': {window}")
            content = content.replace(f"'k': {k}", f"'k': {k}")
            
            # 写入临时文件
            temp_file = 'temp_run_analysis.py'
            with open(temp_file, 'w', encoding='utf-8') as f:
                f.write(content)
            
            # 运行分析
            import subprocess
            result = subprocess.run(['python', temp_file], capture_output=True, text=True, cwd='.')
            
            if result.returncode == 0:
                # 读取结果
                with open('analysis_result.json', 'r', encoding='utf-8') as f:
                    data = json.load(f)
                
                # 记录结果
                result_data = {
                    'window': window,
                    'k': k,
                    'total_return': data['backtest']['total_return'],
                    'annual_return': data['backtest']['annual_return'],
                    'max_drawdown': data['backtest']['max_drawdown'],
                    'sharpe_ratio': data['backtest']['sharpe'],
                    'trades': data['backtest']['trades'],
                    'win_rate': data['backtest']['win_rate'],
                    'pbo_strict': data['pbo']['pbo_strict'],
                    'pbo_rank': data['pbo']['pbo_rank']
                }
                results.append(result_data)
                print(f"  ✓ 年化: {data['backtest']['annual_return']:.2%}, 夏普: {data['backtest']['sharpe']:.3f}")
            else:
                print(f"  ✗ 错误: {result.stderr}")
            
            # 删除临时文件
            if os.path.exists(temp_file):
                os.remove(temp_file)
                
        except Exception as e:
            print(f"  ✗ 错误: {e}")
            continue
    
    # 转换为DataFrame
    if results:
        df = pd.DataFrame(results)
        
        # 保存结果
        output_file = 'quick_param_results.csv'
        df.to_csv(output_file, index=False)
        print(f"\n快速参数测试结果已保存到 {output_file}")
        
        # 找出最佳组合
        best_sharpe = df.loc[df['sharpe_ratio'].idxmax()]
        best_return = df.loc[df['annual_return'].idxmax()]
        
        print("\n=== 最佳夏普比率组合 ===")
        print(f"window={best_sharpe['window']}, k={best_sharpe['k']}")
        print(f"年化: {best_sharpe['annual_return']:.2%}, 夏普: {best_sharpe['sharpe_ratio']:.3f}")
        print(f"最大回撤: {best_sharpe['max_drawdown']:.2%}, 交易次数: {int(best_sharpe['trades'])}")
        
        print("\n=== 最高年化收益组合 ===")
        print(f"window={best_return['window']}, k={best_return['k']}")
        print(f"年化: {best_return['annual_return']:.2%}, 夏普: {best_return['sharpe_ratio']:.3f}")
        print(f"最大回撤: {best_return['max_drawdown']:.2%}, 交易次数: {int(best_return['trades'])}")
        
        return df, best_sharpe, best_return
    else:
        print("没有成功的结果")
        return None, None, None

if __name__ == "__main__":
    # 执行快速参数测试
    results_df, best_sharpe, best_return = quick_param_test()
    
    if results_df is not None:
        # 保存详细结果
        with open('quick_param_summary.json', 'w', encoding='utf-8') as f:
            summary = {
                'timestamp': datetime.now().isoformat(),
                'best_sharpe': best_sharpe.to_dict(),
                'best_return': best_return.to_dict(),
                'all_results': results_df.to_dict('records')
            }
            json.dump(summary, f, ensure_ascii=False, indent=2)
        
        print("\n快速参数测试完成！")
    else:
        print("快速参数测试失败！")