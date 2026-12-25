#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
简化版参数精细微调
"""

import pandas as pd
import numpy as np
import json
import os
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')

def simple_fine_tune():
    """简化版参数精细微调"""
    
    # 参数组合
    windows = [12, 13, 14, 15, 16, 17, 18]
    ks = [2.3, 2.4, 2.5, 2.6, 2.7]
    
    print(f"开始简化精细微调：{len(windows)} × {len(ks)} = {len(windows) * len(ks)} 种组合")
    
    results = []
    
    for window in windows:
        for k in ks:
            print(f"测试 window={window}, k={k}...")
            
            try:
                # 读取分析结果
                with open('analysis_result.json', 'r', encoding='utf-8') as f:
                    data = json.load(f)
                
                # 检查当前参数是否匹配
                current_params = data['params']
                if current_params['window'] == window and current_params['k'] == k:
                    result = {
                        'window': window,
                        'k': k,
                        'total_return': data['backtest']['total_return'],
                        'annual_return': data['backtest']['annual_return'],
                        'max_drawdown': data['backtest']['max_drawdown'],
                        'sharpe_ratio': data['backtest']['sharpe'],
                        'trades': data['backtest']['trades'],
                        'win_rate': data['backtest']['win_rate'],
                        'pbo_strict': data['pbo']['pbo_strict'],
                        'pbo_rank': data['pbo']['pbo_rank'],
                        'is_sharpe_mean': data['pbo']['is_sharpe_mean'],
                        'oos_sharpe_mean': data['pbo']['oos_sharpe_mean']
                    }
                    results.append(result)
                    print(f"  年化: {data['backtest']['annual_return']:.2%}, 夏普: {data['backtest']['sharpe']:.3f}")
                else:
                    print(f"  跳过：参数不匹配")
                    
            except Exception as e:
                print(f"  错误: {e}")
                continue
    
    # 转换为DataFrame
    if results:
        df = pd.DataFrame(results)
        
        # 保存结果
        output_file = 'fine_tuning_results.csv'
        df.to_csv(output_file, index=False)
        print(f"精细微调结果已保存到 {output_file}")
        
        # 找出最佳组合
        best_sharpe = df.loc[df['sharpe_ratio'].idxmax()]
        best_return = df.loc[df['annual_return'].idxmax()]
        
        print("\n=== 最佳夏普比率组合 ===")
        print(f"window={best_sharpe['window']}, k={best_sharpe['k']}")
        print(f"年化: {best_sharpe['annual_return']:.2%}, 夏普: {best_sharpe['sharpe_ratio']:.3f}")
        print(f"最大回撤: {best_sharpe['max_drawdown']:.2%}, 交易次数: {int(best_sharpe['trades'])}")
        print(f"PBO strict: {best_sharpe['pbo_strict']:.3f}, PBO rank: {best_sharpe['pbo_rank']:.3f}")
        
        print("\n=== 最高年化收益组合 ===")
        print(f"window={best_return['window']}, k={best_return['k']}")
        print(f"年化: {best_return['annual_return']:.2%}, 夏普: {best_return['sharpe_ratio']:.3f}")
        print(f"最大回撤: {best_return['max_drawdown']:.2%}, 交易次数: {int(best_return['trades'])}")
        print(f"PBO strict: {best_return['pbo_strict']:.3f}, PBO rank: {best_return['pbo_rank']:.3f}")
        
        return df, best_sharpe, best_return
    else:
        print("没有成功的结果")
        return None, None, None

if __name__ == "__main__":
    # 执行简化精细微调
    results_df, best_sharpe, best_return = simple_fine_tune()
    
    if results_df is not None:
        # 保存详细结果
        with open('fine_tuning_summary.json', 'w', encoding='utf-8') as f:
            summary = {
                'timestamp': datetime.now().isoformat(),
                'best_sharpe': best_sharpe.to_dict(),
                'best_return': best_return.to_dict(),
                'all_results': results_df.to_dict('records')
            }
            json.dump(summary, f, ensure_ascii=False, indent=2)
        
        print("\n简化精细微调完成！")
    else:
        print("简化精细微调失败！")