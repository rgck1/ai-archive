#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试单个参数组合，诊断问题
"""

import pandas as pd
import numpy as np
import os
import warnings
warnings.filterwarnings('ignore')

# 导入信号和回测模块
from signals import all_available_signals
from backtest_engine import run_backtest

def test_single_param(window=15, k=2.5):
    """测试单个参数组合"""
    
    print(f"测试 window={window}, k={k}")
    
    try:
        # 生成信号
        signals = all_available_signals(DATA, window=window, k=k)
        print(f"信号形状: {signals.shape}")
        print(f"信号范围: [{signals.min().min():.3f}, {signals.max().max():.3f}]")
        print(f"信号非零数量: {(signals != 0).sum().sum()}")
        
        # 运行回测
        backtest_result = run_backtest(signals, small_cap, dividend_lowvol)
        
        print(f"回测结果:")
        print(f"  总收益: {backtest_result['total_return']:.2%}")
        print(f"  年化: {backtest_result['annual_return']:.2%}")
        print(f"  夏普: {backtest_result['sharpe']:.3f}")
        print(f"  最大回撤: {backtest_result['max_drawdown']:.2%}")
        print(f"  交易次数: {backtest_result['trades']}")
        print(f"  胜率: {backtest_result['win_rate']:.1%}")
        
        return backtest_result
        
    except Exception as e:
        print(f"错误: {e}")
        import traceback
        traceback.print_exc()
        return None

if __name__ == "__main__":
    # 加载数据
    DATA = '.'
    small_cap = pd.read_csv('small_cap.csv', index_col='date', parse_dates=True)
    dividend_lowvol = pd.read_csv('dividend_lowvol.csv', index_col='date', parse_dates=True)
    
    # 测试最佳参数
    result = test_single_param(window=15, k=2.5)
    
    if result is not None:
        print("\n测试成功！")