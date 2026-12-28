#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
查找更早上市的ETF
"""

import sys
import os
import pandas as pd

# 添加当前目录到路径
sys.path.append('.')

from batch_download_all import load_universe, ETF_DIR

def check_etf_earliest_data():
    """检查ETF的最早数据时间"""
    universe = load_universe('etf')
    
    early_etfs = []
    
    for item in universe[:50]:  # 检查前50只ETF
        code = item['code']
        name = item.get('name', 'N/A')
        
        file_path = os.path.join(ETF_DIR, f'{code}.csv')
        
        if os.path.exists(file_path):
            try:
                df = pd.read_csv(file_path)
                if len(df) > 0:
                    min_date = df['date'].min()
                    early_etfs.append({
                        'code': code,
                        'name': name,
                        'earliest_date': min_date,
                        'total_rows': len(df)
                    })
            except:
                pass
    
    # 按最早日期排序
    early_etfs.sort(key=lambda x: x['earliest_date'])
    
    print("最早的ETF数据：")
    for etf in early_etfs[:20]:
        print(f"{etf['code']} - {etf['name']}: {etf['earliest_date']} ({etf['total_rows']}行)")

if __name__ == '__main__':
    check_etf_earliest_data()