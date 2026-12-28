"""
A股板块节日效应分析结果展示
从JSON文件中提取并展示分析结果
"""

import json
import pandas as pd
from pathlib import Path
import numpy as np

def display_holiday_results():
    """展示节日效应分析结果"""
    
    # 读取JSON结果文件
    json_path = Path("D:/新建文件夹/2026-12-18-21-58-36/holiday_analysis/holiday_analysis_results.json")
    
    if not json_path.exists():
        print("结果文件不存在")
        return
    
    with open(json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    print("=" * 80)
    print("A股板块节日效应分析完整报告")
    print("=" * 80)
    
    # 提取并展示数据
    holiday_patterns = data.get("holiday_patterns", {})
    
    # 春节分析
    print("\n🎊 春节节效应分析")
    print("-" * 60)
    
    # 收集春节数据
    spring_festival_data = {}
    for year in ["2021-02-12", "2022-02-01", "2023-01-22", "2024-02-10", "2025-01-29", "2026-02-17"]:
        if year in data.get("detailed_results", {}).get("春节", {}):
            year_data = data["detailed_results"]["春节"][year]
            spring_festival_data[year] = year_data
    
    if spring_festival_data:
        # 展示春节节前表现
        print("\n📈 春节节前5日表现:")
        print(f"{'年份':<8} {'主板收益':<10} {'胜率':<8} {'样本数':<8} {'ETF收益':<10} {'ETF胜率':<8} {'ETF样本数':<8}")
        print("-" * 70)
        
        for year in spring_festival_data.keys():
            year_data = spring_festival_data[year]
            mainboard_pre = year_data.get("主板_pre", {})
            etf_pre = year_data.get("ETF_pre", {})
            
            mainboard_ret = mainboard_pre.get("avg_return", 0)
            mainboard_win = mainboard_pre.get("positive_ratio", 0)
            mainboard_n = mainboard_pre.get("sample_size", 0)
            
            etf_ret = etf_pre.get("avg_return", 0)
            etf_win = etf_pre.get("positive_ratio", 0)
            etf_n = etf_pre.get("sample_size", 0)
            
            print(f"{year:<8} {mainboard_ret:+8.2%} {mainboard_win:<7.1%} {mainboard_n:<8} "
                  f"{etf_ret:+8.2%} {etf_win:<7.1%} {etf_n:<8}")
        
        # 计算春节平均表现
        mainboard_returns = [d.get("主板_pre", {}).get("avg_return", 0) for d in spring_festival_data.values()]
        etf_returns = [d.get("ETF_pre", {}).get("avg_return", 0) for d in spring_festival_data.values()]
        
        mainboard_avg = np.mean(mainboard_returns)
        mainboard_win_avg = np.mean([d.get("主板_pre", {}).get("positive_ratio", 0) for d in spring_festival_data.values()])
        
        etf_avg = np.mean(etf_returns)
        etf_win_avg = np.mean([d.get("ETF_pre", {}).get("positive_ratio", 0) for d in spring_festival_data.values()])
        
        print("\n📊 春节节前5日平均表现:")
        print(f"主板: 平均收益 {mainboard_avg:+6.2%}, 平均胜率 {mainboard_win_avg:.1%}, 基于{len(mainboard_returns)}年数据")
        print(f"ETF:  平均收益 {etf_avg:+6.2%}, 平均胜率 {etf_win_avg:.1%}, 基于{len(etf_returns)}年数据")
    
    # 国庆分析
    print("\n\n🏮 国庆节效应分析")
    print("-" * 60)
    
    # 收集国庆数据
    national_day_data = {}
    for year in ["2021-10-01", "2022-10-01", "2023-10-01", "2024-10-01", "2025-10-01", "2026-10-01"]:
        if year in data.get("detailed_results", {}).get("国庆", {}):
            year_data = data["detailed_results"]["国庆"][year]
            national_day_data[year] = year_data
    
    if national_day_data:
        # 展示国庆节前表现
        print("\n📈 国庆节前5日表现:")
        print(f"{'年份':<8} {'主板收益':<10} {'胜率':<8} {'样本数':<8} {'ETF收益':<10} {'ETF胜率':<8} {'ETF样本数':<8}")
        print("-" * 70)
        
        for year in national_day_data.keys():
            year_data = national_day_data[year]
            mainboard_pre = year_data.get("主板_pre", {})
            etf_pre = year_data.get("ETF_pre", {})
            
            mainboard_ret = mainboard_pre.get("avg_return", 0)
            mainboard_win = mainboard_pre.get("positive_ratio", 0)
            mainboard_n = mainboard_pre.get("sample_size", 0)
            
            etf_ret = etf_pre.get("avg_return", 0)
            etf_win = etf_pre.get("positive_ratio", 0)
            etf_n = etf_pre.get("sample_size", 0)
            
            print(f"{year:<8} {mainboard_ret:+8.2%} {mainboard_win:<7.1%} {mainboard_n:<8} "
                  f"{etf_ret:+8.2%} {etf_win:<7.1%} {etf_n:<8}")
        
        # 计算国庆平均表现
        mainboard_returns = [d.get("主板_pre", {}).get("avg_return", 0) for d in national_day_data.values()]
        etf_returns = [d.get("ETF_pre", {}).get("avg_return", 0) for d in national_day_data.values()]
        
        mainboard_avg = np.mean(mainboard_returns)
        mainboard_win_avg = np.mean([d.get("主板_pre", {}).get("positive_ratio", 0) for d in national_day_data.values()])
        
        etf_avg = np.mean(etf_returns)
        etf_win_avg = np.mean([d.get("ETF_pre", {}).get("positive_ratio", 0) for d in national_day_data.values()])
        
        print("\n📊 国庆节前5日平均表现:")
        print(f"主板: 平均收益 {mainboard_avg:+6.2%}, 平均胜率 {mainboard_win_avg:.1%}, 基于{len(mainboard_returns)}年数据")
        print(f"ETF:  平均收益 {etf_avg:+6.2%}, 平均胜率 {etf_win_avg:.1%}, 基于{len(etf_returns)}年数据")
    
    # 节中节后分析（如果数据存在）
    print("\n\n🔄 节中节后分析")
    print("-" * 60)
    
    # 检查节中数据
    during_data_exists = False
    for holiday_name in ["春节", "国庆"]:
        for year in data.get("detailed_results", {}).get(holiday_name, {}):
            year_data = data["detailed_results"][holiday_name][year]
            if year_data.get("主板_during") or year_data.get("ETF_during"):
                during_data_exists = True
                break
    
    if during_data_exists:
        print("⚠️  节中节后数据存在，但需要进一步分析")
    else:
        print("ℹ️  节中节后交易数据不足，无法进行分析")
    
    # 策略建议
    print("\n\n💡 节日交易策略建议")
    print("-" * 60)
    
    # 基于春节数据给出建议
    if spring_festival_data:
        mainboard_positive_years = sum(1 for d in spring_festival_data.values() 
                                     if d.get("主板_pre", {}).get("avg_return", 0) > 0)
        etf_positive_years = sum(1 for d in spring_festival_data.values() 
                                if d.get("ETF_pre", {}).get("avg_return", 0) > 0)
        
        print(f"春节策略:")
        print(f"  - 主板节前5日上涨年份: {mainboard_positive_years}/{len(spring_festival_data)} ({mainboard_positive_years/len(spring_festival_data):.1%})")
        print(f"  - ETF节前5日上涨年份: {etf_positive_years}/{len(spring_festival_data)} ({etf_positive_years/len(spring_festival_data):.1%})")
        
        if mainboard_positive_years >= len(spring_festival_data) * 0.7:
            print("  ✅ 建议春节前5日适当增配主板股票")
        else:
            print("  ⚠️ 春节前主板表现不稳定，建议谨慎")
        
        if etf_positive_years >= len(spring_festival_data) * 0.7:
            print("  ✅ 建议春节前5日适当增配ETF")
        else:
            print("  ⚠️ 春节前ETF表现不稳定，建议谨慎")
    
    # 基于国庆数据给出建议
    if national_day_data:
        mainboard_positive_years = sum(1 for d in national_day_data.values() 
                                     if d.get("主板_pre", {}).get("avg_return", 0) > 0)
        etf_positive_years = sum(1 for d in national_day_data.values() 
                                if d.get("ETF_pre", {}).get("avg_return", 0) > 0)
        
        print(f"\n国庆策略:")
        print(f"  - 主板节前5日上涨年份: {mainboard_positive_years}/{len(national_day_data)} ({mainboard_positive_years/len(national_day_data):.1%})")
        print(f"  - ETF节前5日上涨年份: {etf_positive_years}/{len(national_day_data)} ({etf_positive_years/len(national_day_data):.1%})")
        
        if mainboard_positive_years >= len(national_day_data) * 0.7:
            print("  ✅ 建议国庆前5日适当增配主板股票")
        else:
            print("  ⚠️ 国庆前主板表现不稳定，建议谨慎")
        
        if etf_positive_years >= len(national_day_data) * 0.7:
            print("  ✅ 建议国庆前5日适当增配ETF")
        else:
            print("  ⚠️ 国庆前ETF表现不稳定，建议谨慎")
    
    print("\n" + "=" * 80)
    print("数据来源: 2021-2026年A股历史数据")
    print("分析时间:", data.get("analysis_date", ""))
    print("=" * 80)

if __name__ == "__main__":
    display_holiday_results()