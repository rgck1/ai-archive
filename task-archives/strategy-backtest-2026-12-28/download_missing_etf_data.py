#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
专门下载ETF 2007-2018年缺失的历史数据
只下载确实缺失的数据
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
    load_universe, STOCK_DIR, ETF_DIR, 
    to_tx_code, BS_FIELDS, TX_HOSTS, TX_HEADERS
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
            # 转换为DataFrame
            df = pd.DataFrame(data_list)
            
            # 保存到文件
            out_file = os.path.join(ETF_DIR, f'{code}.csv')
            
            # 如果文件已存在，追加数据；否则创建新文件
            if os.path.exists(out_file):
                existing_df = pd.read_csv(out_file)
                # 合并数据，去重
                combined_df = pd.concat([df, existing_df])
                combined_df = combined_df.drop_duplicates(subset=['date'], keep='first')
                combined_df = combined_df.sort_values('date')
                combined_df.to_csv(out_file, index=False, encoding='utf-8-sig')
            else:
                df.to_csv(out_file, index=False, encoding='utf-8-sig')
            
            return 'ok', len(data_list)
        else:
            return 'empty', 0
            
    except Exception as e:
        print(f"下载ETF {code} 失败: {e}")
        return 'fail', 0

def check_etf_data_range(code):
    """检查ETF数据的时间范围"""
    file_path = os.path.join(ETF_DIR, f'{code}.csv')
    if os.path.exists(file_path):
        df = pd.read_csv(file_path)
        if len(df) > 0:
            min_date = df['date'].min()
            max_date = df['date'].max()
            return min_date, max_date, len(df)
    return None, None, 0

def download_missing_etf_data(limit=None):
    """下载缺失的ETF历史数据"""
    print("===== 开始下载缺失的ETF 2007-2018年历史数据 =====")
    
    # 加载数据池
    universe = load_universe('etf')
    if limit:
        universe = universe[:limit]
    
    total = len(universe)
    success = 0
    skip = 0
    empty = 0
    fail = 0
    need_download = []
    
    start_time = time.time()
    
    # 第一遍：检查哪些ETF需要下载
    print("第一阶段：检查数据覆盖情况...")
    for i, item in enumerate(universe):
        code = item['code']
        name = item.get('name', 'N/A')
        
        # 显示进度
        if i % 100 == 0 or i == total - 1:
            print(f"  检查进度 {i+1}/{total}")
        
        min_date, max_date, rows = check_etf_data_range(code)
        
        # 如果数据不存在或者不包含2007-2018年期间的数据
        if min_date is None or max_date is None:
            print(f"  需要下载: {code} ({name}) - 无数据")
            need_download.append(item)
        elif min_date > '2018-12-31' or max_date < '2007-01-01':
            print(f"  需要下载: {code} ({name}) - 时间范围不覆盖2007-2018")
            need_download.append(item)
        else:
            print(f"  跳过: {code} ({name}) - 已有{rows}行数据，时间范围: {min_date} 到 {max_date}")
            skip += 1
    
    print(f"\n第二阶段：下载{len(need_download)}只ETF的2007-2018年历史数据...")
    
    # 第二遍：下载缺失的数据
    for i, item in enumerate(need_download):
        code = item['code']
        name = item.get('name', 'N/A')
        
        # 显示进度
        if i % 10 == 0 or i == len(need_download) - 1:
            elapsed = time.time() - start_time
            print(f"  下载进度 {i+1}/{len(need_download)} | 成功{success} 跳过{skip} 空{empty} 失败{fail} | 耗时{elapsed:.0f}s")
        
        # 下载历史数据
        status, rows = download_etf_tencent_historical(code, '2007-01-01', '2018-12-31')
        
        # 统计结果
        if status == 'ok':
            success += 1
            print(f"  成功下载: {code} ({name}) - {rows}行数据")
        elif status == 'empty':
            empty += 1
            print(f"  无数据: {code} ({name})")
        else:
            fail += 1
            print(f"  下载失败: {code} ({name})")
        
        time.sleep(0.1)  # 避免请求过快
    
    elapsed = time.time() - start_time
    print(f"===== 完成 ETF | 成功{success} 跳过{skip} 空{empty} 失败{fail} | 总行数{success*252:.0f} | 耗时{elapsed:.0f}s =====")
    
    # 保存结果
    result_file = f'download_etf_missing_2007_2018_result.json'
    result = {
        'data_type': 'etf',
        'target_period': '2007-2018',
        'total_checked': total,
        'total_needed': len(need_download),
        'success': success,
        'skip': skip,
        'empty': empty,
        'fail': fail,
        'elapsed_time': elapsed,
        'timestamp': datetime.now().isoformat()
    }
    
    with open(result_file, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    
    return result

if __name__ == '__main__':
    # 下载缺失的ETF历史数据
    result = download_missing_etf_data(limit=50)  # 先测试50只
    
    print("\n=== 下载完成 ===")
    print(f"检查总数: {result['total_checked']}")
    print(f"需要下载: {result['total_needed']}")
    print(f"成功下载: {result['success']}")
    print(f"跳过: {result['skip']}")
    print(f"无数据: {result['empty']}")
    print(f"下载失败: {result['fail']}")
    print(f"总耗时: {result['elapsed_time']:.0f}秒")