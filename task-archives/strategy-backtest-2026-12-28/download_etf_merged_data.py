#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
重新下载ETF 2007-2018年历史数据，并正确合并
"""

import sys
import os
import json
import time
import requests
from datetime import datetime
import pandas as pd

# 添加当前目录到路径
sys.path.append('.')

from batch_download_all import (
    load_universe, ETF_DIR, 
    to_tx_code, TX_HOSTS, TX_HEADERS
)

def download_etf_tencent_historical(code, start_date='2007-01-01', end_date='2018-12-31'):
    """使用腾讯API下载ETF历史数据"""
    try:
        tx_code = to_tx_code(code)
        
        # 分段下载（每段最多700天）
        data_list = []
        current_date = datetime.strptime(start_date, '%Y-%m-%d')
        end_date_dt = datetime.strptime(end_date, '%Y-%m-%d')
        
        while current_date <= end_date_dt:
            segment_end = min(current_date.replace(year=current_date.year + 1) - pd.Timedelta(days=1), end_date_dt)
            
            params = {'param': f'{tx_code},day,{current_date.strftime("%Y-%m-%d")},{segment_end.strftime("%Y-%m-%d")},700,qfq'}
            
            # 尝试多个域名
            for url in TX_HOSTS:
                try:
                    r = requests.get(url, params=params, timeout=20, headers=TX_HEADERS)
                    if r.status_code == 200:
                        j = r.json()
                        if j and 'data' in j and j['data']:
                            for item in j['data']:
                                data_list.append(item)
                        break
                except:
                    continue
            
            current_date = segment_end.replace(year=segment_end.year + 1)
            time.sleep(0.1)  # 避免请求过快
        
        if data_list:
            return 'ok', data_list
        else:
            return 'empty', []
            
    except Exception as e:
        print(f"下载ETF {code} 失败: {e}")
        return 'fail', []

def merge_etf_data(code, new_data):
    """合并ETF数据"""
    file_path = os.path.join(ETF_DIR, f'{code}.csv')
    
    # 读取现有数据
    existing_data = []
    if os.path.exists(file_path):
        try:
            df = pd.read_csv(file_path)
            if len(df) > 0:
                # 转换为列表格式
                for _, row in df.iterrows():
                    existing_data.append(row.to_dict())
        except:
            pass
    
    # 合并数据
    all_data = existing_data + new_data
    
    # 去重
    seen_dates = set()
    unique_data = []
    for item in all_data:
        if 'date' in item and item['date'] not in seen_dates:
            seen_dates.add(item['date'])
            unique_data.append(item)
    
    # 按日期排序
    unique_data.sort(key=lambda x: x.get('date', ''))
    
    # 转换为DataFrame
    df = pd.DataFrame(unique_data)
    
    # 保存
    df.to_csv(file_path, index=False, encoding='utf-8-sig')
    
    return len(df)

def download_and_merge_etf_data(limit=None):
    """下载并合并ETF历史数据"""
    print("===== 开始下载并合并ETF 2007-2018年历史数据 =====")
    
    # 加载数据池
    universe = load_universe('etf')
    if limit:
        universe = universe[:limit]
    
    total = len(universe)
    success = 0
    empty = 0
    fail = 0
    
    start_time = time.time()
    
    for i, item in enumerate(universe):
        code = item['code']
        name = item.get('name', 'N/A')
        
        # 显示进度
        if i % 10 == 0 or i == total - 1:
            elapsed = time.time() - start_time
            print(f"  进度 {i+1}/{total} | 成功{success} 空{empty} 失败{fail} | 耗时{elapsed:.0f}s")
        
        # 下载历史数据
        status, data = download_etf_tencent_historical(code, '2007-01-01', '2018-12-31')
        
        if status == 'ok':
            # 合并数据
            total_rows = merge_etf_data(code, data)
            success += 1
            print(f"  成功: {code} ({name}) - 合并后共{total_rows}行数据")
        elif status == 'empty':
            empty += 1
            print(f"  无数据: {code} ({name})")
        else:
            fail += 1
            print(f"  失败: {code} ({name})")
        
        time.sleep(0.1)  # 避免请求过快
    
    elapsed = time.time() - start_time
    print(f"===== 完成 ETF | 成功{success} 空{empty} 失败{fail} | 耗时{elapsed:.0f}s =====")
    
    # 保存结果
    result_file = f'download_etf_merged_2007_2018_result.json'
    result = {
        'data_type': 'etf',
        'target_period': '2007-2018',
        'total': total,
        'success': success,
        'empty': empty,
        'fail': fail,
        'elapsed_time': elapsed,
        'timestamp': datetime.now().isoformat()
    }
    
    with open(result_file, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    
    return result

if __name__ == '__main__':
    # 下载并合并ETF历史数据
    result = download_and_merge_etf_data(limit=10)  # 先测试10只
    
    print("\n=== 下载完成 ===")
    print(f"总数: {result['total']}")
    print(f"成功: {result['success']}")
    print(f"无数据: {result['empty']}")
    print(f"失败: {result['fail']}")
    print(f"总耗时: {result['elapsed_time']:.0f}秒")