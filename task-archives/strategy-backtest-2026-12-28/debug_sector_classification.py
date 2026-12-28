"""
调试板块分类
"""

import pandas as pd
import numpy as np
from pathlib import Path

# 板块分类
SECTOR_GROUPS = {
    "主板": {
        "prefix": ["60", "00"],
        "description": "沪市主板、深市主板"
    },
    "创业板": {
        "prefix": ["30"],
        "description": "创业板"
    },
    "科创板": {
        "prefix": ["68"],
        "description": "科创板"
    },
    "北交所": {
        "prefix": ["43", "83", "87", "88"],
        "description": "北交所"
    }
}

def debug_sector_classification():
    """调试板块分类"""
    data_dir = Path("D:/新建文件夹/2026-12-18-21-58-36/output/wudim_data")
    stock_dir = data_dir / "mainboard_stocks"
    
    # 获取所有股票代码
    all_codes = []
    for file in stock_dir.glob("*_daily.csv"):
        code = file.stem.split("_")[0]
        all_codes.append(code)
    
    print(f"总股票数: {len(all_codes)}")
    print(f"前20个代码: {all_codes[:20]}")
    
    # 分类统计
    sector_counts = {}
    for sector, info in SECTOR_GROUPS.items():
        codes = []
        for code in all_codes:
            if any(code.startswith(prefix) for prefix in info["prefix"]):
                codes.append(code)
        sector_counts[sector] = len(codes)
        print(f"{sector}: {len(codes)}只 (前10个: {codes[:10]})")
    
    # 检查未分类的代码
    classified_codes = set()
    for sector, info in SECTOR_GROUPS.items():
        for code in all_codes:
            if any(code.startswith(prefix) for prefix in info["prefix"]):
                classified_codes.add(code)
    
    unclassified = set(all_codes) - classified_codes
    print(f"\n未分类代码: {len(unclassified)}只")
    print(f"前20个未分类: {sorted(unclassified)[:20]}")
    
    # 检查具体某个节日的数据
    print(f"\n=== 检查2021年春节数据 ===")
    holiday_date = "2021-02-12"
    start_date = "2021-02-07"
    end_date = "2021-02-17"
    
    for sector in SECTOR_GROUPS.keys():
        sector_codes = []
        for code in all_codes:
            if any(code.startswith(prefix) for prefix in SECTOR_GROUPS[sector]["prefix"]):
                sector_codes.append(code)
        
        print(f"{sector}: {len(sector_codes)}只股票")
        
        # 测试前几只股票的数据
        test_codes = sector_codes[:3]
        returns = []
        for code in test_codes:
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
                    print(f"  {code}: {total_return:+.2%} ({len(period_data)}天)")
                else:
                    print(f"  {code}: 数据不足 ({len(period_data)}天)")
                    
            except Exception as e:
                print(f"  {code}: 失败 - {e}")
        
        if returns:
            print(f"  {sector}平均: {np.mean(returns):+.2%}")

if __name__ == "__main__":
    debug_sector_classification()