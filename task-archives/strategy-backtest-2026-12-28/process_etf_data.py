#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
重新处理ETF数据，确保正确合并历史数据和最新数据
"""

import os
import pandas as pd
from datetime import datetime

def process_etf_data(code):
    """处理单个ETF的数据，确保时间顺序正确"""
    file_path = f'output/wudim_data/etf_universe/{code}.csv'
    
    if not os.path.exists(file_path):
        print(f"文件不存在: {file_path}")
        return False
    
    try:
        # 读取数据
        df = pd.read_csv(file_path)
        
        if len(df) == 0:
            print(f"文件为空: {file_path}")
            return False
        
        # 检查列名
        if 'date' not in df.columns:
            print(f"缺少date列: {file_path}")
            return False
        
        # 清理数据：移除空行
        df = df.dropna(subset=['date'])
        
        # 确保date列是字符串格式
        df['date'] = df['date'].astype(str)
        
        # 去重
        df = df.drop_duplicates(subset=['date'], keep='first')
        
        # 按日期排序
        df = df.sort_values('date')
        
        # 重新保存
        df.to_csv(file_path, index=False, encoding='utf-8-sig')
        
        # 显示数据范围
        min_date = df['date'].min()
        max_date = df['date'].max()
        total_rows = len(df)
        
        print(f"{code}: {min_date} 到 {max_date}, 共 {total_rows} 行")
        
        return True
        
    except Exception as e:
        print(f"处理 {code} 失败: {e}")
        return False

def main():
    print("开始处理ETF数据...")
    
    # 获取所有ETF文件
    etf_dir = 'output/wudim_data/etf_universe'
    files = [f.replace('.csv', '') for f in os.listdir(etf_dir) if f.endswith('.csv')]
    
    success_count = 0
    total_count = len(files)
    
    for code in files:
        if process_etf_data(code):
            success_count += 1
    
    print(f"\n处理完成: {success_count}/{total_count} 个ETF文件成功处理")

if __name__ == '__main__':
    main()