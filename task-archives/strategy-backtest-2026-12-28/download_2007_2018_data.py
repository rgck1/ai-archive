#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
专门下载2007-2018年历史数据
跳过已存在的数据，只补齐缺失部分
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

def download_stock_baostock(code, start_date='2007-01-01', end_date='2018-12-31'):
    """使用baostock下载股票历史数据"""
    try:
        import baostock as bs
        lg = bs.login()
        
        # 转换为baostock需要的格式
        if code.startswith('6'):
            bs_code = f'sh.{code}'
        elif code.startswith('000') or code.startswith('001') or code.startswith('002') or code.startswith('003'):
            bs_code = f'sz.{code}'
        else:
            bs_code = code  # 保持原样
        
        # 设置查询日期
        rs = bs.query_history_k_data_plus(
            bs_code, 
            BS_FIELDS,
            start_date=start_date, 
            end_date=end_date,
            frequency="d",
            adjustflag="3"  # 3=前复权
        )
        
        # 获取数据
        data_list = []
        while (rs.error_code == '0') & rs.next():
            data_list.append(rs.get_row_data())
        
        bs.logout()
        
        if data_list:
            # 转换为DataFrame
            df = pd.DataFrame(data_list, columns=BS_FIELDS.split(','))
            
            # 保存到文件
            out_file = os.path.join(STOCK_DIR, f'{code}_daily.csv')
            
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
        print(f"下载股票 {code} 失败: {e}")
        return 'fail', 0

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

def download_historical_data(data_type, limit=None):
    """下载历史数据"""
    print(f"===== 开始下载 {data_type} 2007-2018年历史数据 =====")
    
    # 加载数据池
    universe = load_universe(data_type)
    if limit:
        universe = universe[:limit]
    
    total = len(universe)
    success = 0
    skip = 0
    empty = 0
    fail = 0
    
    start_time = time.time()
    
    for i, item in enumerate(universe):
        code = item['code']
        name = item.get('name', 'N/A')
        
        # 显示进度
        if i % 50 == 0 or i == total - 1:
            elapsed = time.time() - start_time
            print(f"  进度 {i+1}/{total} | 成功{success} 跳过{skip} 空{empty} 失败{fail} | 耗时{elapsed:.0f}s")
        
        # 检查文件是否存在
        if data_type == 'stock':
            file_path = os.path.join(STOCK_DIR, f'{code}_daily.csv')
        else:
            file_path = os.path.join(ETF_DIR, f'{code}.csv')
        
        # 如果文件已存在且有数据，跳过
        if os.path.exists(file_path):
            print(f"文件存在: {file_path}")
            df = pd.read_csv(file_path)
            if len(df) > 0:
                print(f"跳过: {code} (已有{len(df)}行数据)")
                skip += 1
                continue
        else:
            print(f"需要下载: {code} (文件不存在)")
        
        # 下载历史数据
        if data_type == 'stock':
            status, rows = download_stock_baostock(code, '2007-01-01', '2018-12-31')
        else:
            status, rows = download_etf_tencent_historical(code, '2007-01-01', '2018-12-31')
        
        # 统计结果
        if status == 'ok':
            success += 1
        elif status == 'skip':
            skip += 1
        elif status == 'empty':
            empty += 1
        else:
            fail += 1
        
        time.sleep(0.1)  # 避免请求过快
    
    elapsed = time.time() - start_time
    print(f"===== 完成 {data_type} | 成功{success} 跳过{skip} 空{empty} 失败{fail} | 总行数{success*252:.0f} | 耗时{elapsed:.0f}s =====")
    
    # 保存结果
    result_file = f'download_{data_type}_2007_2018_result.json'
    result = {
        'data_type': data_type,
        'target_period': '2007-2018',
        'total': total,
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
    # 下载股票历史数据
    print("开始下载股票2007-2018年历史数据...")
    stock_result = download_historical_data('stock', limit=100)  # 先测试100只
    
    # 下载ETF历史数据
    print("\n开始下载ETF 2007-2018年历史数据...")
    etf_result = download_historical_data('etf', limit=50)  # 先测试50只
    
    print("\n=== 下载完成 ===")
    print(f"股票: 成功{stock_result['success']} 跳过{stock_result['skip']} 空{stock_result['empty']} 失败{stock_result['fail']}")
    print(f"ETF: 成功{etf_result['success']} 跳过{etf_result['skip']} 空{etf_result['empty']} 失败{etf_result['fail']}")