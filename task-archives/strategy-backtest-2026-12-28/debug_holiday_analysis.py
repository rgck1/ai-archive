"""
调试节日效应分析
"""

import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime, timedelta

def debug_data_loading():
    """调试数据加载"""
    data_dir = Path("D:/新建文件夹/2026-12-18-21-58-36/output/wudim_data")
    
    # 检查股票数据
    stock_dir = data_dir / "mainboard_stocks"
    stocks_data = {}
    
    print("=== 调试股票数据 ===")
    for i, file in enumerate(stock_dir.glob("*_daily.csv")):
        if i >= 5:  # 只看前5个
            break
        code = file.stem.split("_")[0]
        try:
            df = pd.read_csv(file, encoding="utf-8-sig")
            print(f"{code}: 列={list(df.columns)}, 行数={len(df)}, 日期范围={df['date'].min()}~{df['date'].max()}")
            
            # 检查2021-02-12（春节）附近数据
            df["date"] = pd.to_datetime(df["date"])
            df = df.set_index("date").sort_index()
            feb_2021 = df.loc["2021-02-01":"2021-02-20"]
            print(f"  2021-02-12附近数据: {len(feb_2021)}行")
            if len(feb_2021) > 0:
                print(f"  日期: {feb_2021.index.min()}~{feb_2021.index.max()}")
        except Exception as e:
            print(f"{code} 失败: {e}")

def debug_holiday_periods():
    """调试节日时间段"""
    print("\n=== 调试节日时间段 ===")
    
    holidays = {
        "春节": ["2021-02-12", "2022-02-01", "2023-01-22", "2024-02-10", "2025-01-29", "2026-02-17"],
        "国庆": ["2021-10-01", "2022-10-01", "2023-10-01", "2024-10-01", "2025-10-01", "2026-10-01"]
    }
    
    for holiday_name, dates in holidays.items():
        for date in dates[:2]:  # 只看前2个
            hd = pd.to_datetime(date)
            start = (hd - timedelta(days=5)).strftime("%Y-%m-%d")
            end = (hd + timedelta(days=5)).strftime("%Y-%m-%d")
            print(f"{holiday_name} {date}: {start} ~ {end}")

def debug_sector_analysis():
    """调试板块分析"""
    print("\n=== 调试板块分析 ===")
    
    # 模拟数据
    data_dir = Path("D:/新建文件夹/2026-12-18-21-58-36/output/wudim_data")
    stock_dir = data_dir / "mainboard_stocks"
    
    # 获取一些股票代码
    codes = []
    for file in stock_dir.glob("*_daily.csv"):
        code = file.stem.split("_")[0]
        codes.append(code)
        if len(codes) >= 3:
            break
    
    print(f"测试股票代码: {codes}")
    
    # 测试时间段
    start_date = "2021-02-01"
    end_date = "2021-02-20"
    
    returns = []
    for code in codes:
        try:
            file = stock_dir / f"{code}_daily.csv"
            df = pd.read_csv(file, encoding="utf-8-sig")
            df["date"] = pd.to_datetime(df["date"])
            df = df.set_index("date").sort_index()
            
            mask = (df.index >= start_date) & (df.index <= end_date)
            period_data = df[mask]
            
            if len(period_data) >= 5:
                total_return = (period_data["close"].iloc[-1] / period_data["close"].iloc[0]) - 1
                returns.append(total_return)
                print(f"{code}: {total_return:+.2%} ({len(period_data)}天)")
            else:
                print(f"{code}: 数据不足 ({len(period_data)}天)")
                
        except Exception as e:
            print(f"{code}: 失败 - {e}")
    
    if returns:
        print(f"\n汇总: 平均收益={np.mean(returns):+.2%}, 样本数={len(returns)}")

if __name__ == "__main__":
    debug_data_loading()
    debug_holiday_periods()
    debug_sector_analysis()