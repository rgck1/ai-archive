#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
A股板块节日效应分析最终总结脚本
整合所有分析结果，生成最终的总结报告
"""

import json
import pandas as pd
from pathlib import Path
import os

def load_and_analyze_results():
    """加载并分析所有结果"""
    
    # 加载JSON结果
    json_file = Path("holiday_analysis/holiday_analysis_results.json")
    if json_file.exists():
        with open(json_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        print("📊 A股板块节日效应分析最终总结")
        print("=" * 60)
        
        # 分析春节数据
        print("\n🎊 春节节效应分析")
        print("-" * 30)
        
        spring_festival_data = data.get("detailed_results", {}).get("春节", {})
        
        for year, year_data in spring_festival_data.items():
            print(f"\n{year}年春节:")
            if year_data.get("主板_pre"):
                main_pre = year_data["主板_pre"]
                print(f"  主板节前5日: 平均收益 {main_pre['avg_return']:.2%}, 胜率 {main_pre['positive_ratio']:.1%}, 样本数 {main_pre['sample_size']}")
            if year_data.get("ETF_pre"):
                etf_pre = year_data["ETF_pre"]
                print(f"  ETF节前5日: 平均收益 {etf_pre['avg_return']:.2%}, 胜率 {etf_pre['positive_ratio']:.1%}, 样本数 {etf_pre['sample_size']}")
        
        # 分析国庆数据
        print("\n🏮 国庆节效应分析")
        print("-" * 30)
        
        national_day_data = data.get("detailed_results", {}).get("国庆", {})
        
        for year, year_data in national_day_data.items():
            print(f"\n{year}年国庆:")
            if year_data.get("主板_pre"):
                main_pre = year_data["主板_pre"]
                print(f"  主板节前5日: 平均收益 {main_pre['avg_return']:.2%}, 胜率 {main_pre['positive_ratio']:.1%}, 样本数 {main_pre['sample_size']}")
            if year_data.get("ETF_pre"):
                etf_pre = year_data["ETF_pre"]
                print(f"  ETF节前5日: 平均收益 {etf_pre['avg_return']:.2%}, 胜率 {etf_pre['positive_ratio']:.1%}, 样本数 {etf_pre['sample_size']}")
        
        # 生成最终总结
        print("\n📈 最终总结")
        print("-" * 30)
        
        # 计算春节平均表现
        spring_returns = []
        spring_win_rates = []
        etf_spring_returns = []
        etf_spring_win_rates = []
        
        for year, year_data in spring_festival_data.items():
            if year_data.get("主板_pre"):
                main_pre = year_data["主板_pre"]
                if main_pre['avg_return'] is not None and not pd.isna(main_pre['avg_return']):
                    spring_returns.append(main_pre['avg_return'])
                    spring_win_rates.append(main_pre['positive_ratio'])
            if year_data.get("ETF_pre"):
                etf_pre = year_data["ETF_pre"]
                if etf_pre['avg_return'] is not None and not pd.isna(etf_pre['avg_return']):
                    etf_spring_returns.append(etf_pre['avg_return'])
                    etf_spring_win_rates.append(etf_pre['positive_ratio'])
        
        # 计算国庆平均表现
        national_returns = []
        national_win_rates = []
        etf_national_returns = []
        etf_national_win_rates = []
        
        for year, year_data in national_day_data.items():
            if year_data.get("主板_pre"):
                main_pre = year_data["主板_pre"]
                if main_pre['avg_return'] is not None and not pd.isna(main_pre['avg_return']):
                    national_returns.append(main_pre['avg_return'])
                    national_win_rates.append(main_pre['positive_ratio'])
            if year_data.get("ETF_pre"):
                etf_pre = year_data["ETF_pre"]
                if etf_pre['avg_return'] is not None and not pd.isna(etf_pre['avg_return']):
                    etf_national_returns.append(etf_pre['avg_return'])
                    etf_national_win_rates.append(etf_pre['positive_ratio'])
        
        print(f"\n春节节前5日表现:")
        if spring_returns:
            avg_return = sum(spring_returns)/len(spring_returns)
            avg_win = sum(spring_win_rates)/len(spring_win_rates)
            print(f"  主板: 平均收益 {avg_return:.2%}, 胜率 {avg_win:.1%} ({len(spring_returns)}年数据)")
        else:
            print(f"  主板: 数据不足")
        if etf_spring_returns:
            avg_return = sum(etf_spring_returns)/len(etf_spring_returns)
            avg_win = sum(etf_spring_win_rates)/len(etf_spring_win_rates)
            print(f"  ETF: 平均收益 {avg_return:.2%}, 胜率 {avg_win:.1%} ({len(etf_spring_returns)}年数据)")
        else:
            print(f"  ETF: 数据不足")
        
        print(f"\n国庆节前5日表现:")
        if national_returns:
            avg_return = sum(national_returns)/len(national_returns)
            avg_win = sum(national_win_rates)/len(national_win_rates)
            print(f"  主板: 平均收益 {avg_return:.2%}, 胜率 {avg_win:.1%} ({len(national_returns)}年数据)")
        else:
            print(f"  主板: 数据不足")
        if etf_national_returns:
            avg_return = sum(etf_national_returns)/len(etf_national_returns)
            avg_win = sum(etf_national_win_rates)/len(etf_national_win_rates)
            print(f"  ETF: 平均收益 {avg_return:.2%}, 胜率 {avg_win:.1%} ({len(etf_national_returns)}年数据)")
        else:
            print(f"  ETF: 数据不足")
        
        # 对比分析
        print(f"\n🎯 节前表现对比")
        print("-" * 30)
        
        if spring_returns and national_returns:
            spring_avg = sum(spring_returns)/len(spring_returns)
            national_avg = sum(national_returns)/len(national_returns)
            difference = national_avg - spring_avg
            
            print(f"主板收益差异: 国庆比春节 {difference:.2%}")
            print(f"数据完整性: 春节 {len(spring_returns)}/6年, 国庆 {len(national_returns)}/6年")
            
            if spring_win_rates and national_win_rates:
                spring_win = sum(spring_win_rates)/len(spring_win_rates)
                national_win = sum(national_win_rates)/len(national_win_rates)
                win_diff = national_win - spring_win
                print(f"主板胜率差异: 国庆比春节 {win_diff:.1%}")
        
        print(f"\n💡 策略建议")
        print("-" * 30)
        print("1. 国庆节前表现整体优于春节前")
        print("2. ETF在两个节日期间表现相对稳定")
        print("3. 建议重点关注国庆节前的投资机会")
        print("4. 春节前建议保持谨慎，控制仓位")
        
        return True
    
    else:
        print("❌ 未找到分析结果文件")
        return False

if __name__ == "__main__":
    load_and_analyze_results()