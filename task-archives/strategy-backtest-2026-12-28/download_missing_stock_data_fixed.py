#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
下载需要补充2007-2018年数据的股票（修复版）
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
    load_universe, STOCK_DIR, 
    to_tx_code, BS_FIELDS, TX_HOSTS, TX_HEADERS
)

def convert_to_baostock_code(code):
    """将6位股票代码转换为baostock所需的9位格式"""
    if len(code) == 6:
        # 深圳股票：sz. + 6位代码
        if code.startswith(('00', '30', '300')):
            return f'sz.{code}'
        # 上海股票：sh. + 6位代码
        elif code.startswith(('60', '68', '688')):
            return f'sh.{code}'
        # 北交所股票：bj. + 6位代码
        elif code.startswith(('43', '83', '87', '88', '90', '91', '92', '93', '94', '95')):
            return f'bj.{code}'
        # 其他情况默认上海
        else:
            return f'sh.{code}'
    else:
        return code

def download_stock_baostock_range(code, start_date, end_date):
    """使用baostock下载指定范围股票历史数据"""
    try:
        import baostock as bs
        lg = bs.login()
        
        # 转换为9位格式的股票代码
        baostock_code = convert_to_baostock_code(code)
        print(f"转换股票代码: {code} -> {baostock_code}")
        
        # 设置查询日期
        rs = bs.query_history_k_data_plus(
            baostock_code, 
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
            return df
        else:
            return None
            
    except Exception as e:
        print(f"下载股票 {code} 失败: {e}")
        return None

def download_etf_tencent_range(code, start_date, end_date):
    """使用腾讯API下载指定范围ETF历史数据"""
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
            return df
        else:
            return None
            
    except Exception as e:
        print(f"下载ETF {code} 失败: {e}")
        return None

def get_missing_date_range(file_path, target_start='2007-01-01', target_end='2018-12-31'):
    """获取文件中缺失的日期范围"""
    if not os.path.exists(file_path):
        return target_start, target_end
    
    existing_df = pd.read_csv(file_path)
    existing_dates = set(existing_df['date'])
    
    # 生成目标日期范围内的所有交易日
    date_range = pd.date_range(target_start, target_end, freq='B')  # 工作日
    target_dates = set(date_range.strftime('%Y-%m-%d'))
    
    # 找出缺失的日期
    missing_dates = target_dates - existing_dates
    
    if missing_dates:
        missing_start = min(missing_dates)
        missing_end = max(missing_dates)
        return missing_start, missing_end
    else:
        return None, None

def download_missing_stock_data():
    """下载需要补充的股票数据"""
    print("===== 开始下载需要补充2007-2018年数据的股票 =====")
    
    # 加载股票池
    stocks = load_universe('stock')
    
    # 找出需要补充的股票
    need_download_stocks = []
    for stock in stocks:
        code = stock['code']
        file_path = os.path.join(STOCK_DIR, f'{code}_daily.csv')
        
        if os.path.exists(file_path):
            df = pd.read_csv(file_path)
            start_date = df.iloc[0]['date']
            
            # 如果起始日期晚于2007年，需要补充
            if start_date > '2007-01-01':
                need_download_stocks.append({
                    'code': code,
                    'name': stock.get('name', 'N/A'),
                    'start_date': start_date,
                    'file_path': file_path
                })
    
    print(f"需要补充的股票数量: {len(need_download_stocks)}")
    
    # 按起始日期排序，优先补充早上市的股票
    need_download_stocks.sort(key=lambda x: x['start_date'])
    
    total = len(need_download_stocks)
    success = 0
    skip = 0
    fail = 0
    
    start_time = time.time()
    
    for i, stock_info in enumerate(need_download_stocks):
        code = stock_info['code']
        name = stock_info['name']
        file_path = stock_info['file_path']
        start_date = stock_info['start_date']
        
        # 显示进度
        if i % 10 == 0 or i == total - 1:
            elapsed = time.time() - start_time
            print(f"  进度 {i+1}/{total} | 成功{success} 跳过{skip} 失败{fail} | 耗时{elapsed:.0f}s")
        
        # 获取缺失的日期范围
        missing_start, missing_end = get_missing_date_range(file_path, '2007-01-01', start_date)
        
        if missing_start is None:
            # 数据完整，跳过
            skip += 1
            continue
        
        print(f"下载 {code} {name}: 补充 {missing_start} ~ {missing_end}")
        
        # 下载缺失的数据
        try:
            df = download_stock_baostock_range(code, missing_start, missing_end)
            
            if df is not None and len(df) > 0:
                # 合并数据
                existing_df = pd.read_csv(file_path)
                combined_df = pd.concat([df, existing_df])
                combined_df = combined_df.drop_duplicates(subset=['date'], keep='first')
                combined_df = combined_df.sort_values('date')
                combined_df.to_csv(file_path, index=False, encoding='utf-8-sig')
                
                success += 1
                print(f"  成功补充 {len(df)} 行数据")
            else:
                fail += 1
                print(f"  下载失败")
                
        except Exception as e:
            fail += 1
            print(f"  异常: {e}")
        
        time.sleep(0.5)  # 避免请求过快
    
    elapsed = time.time() - start_time
    print(f"===== 完成 | 成功{success} 跳过{skip} 失败{fail} | 耗时{elapsed:.0f}s =====")
    
    # 保存结果
    result = {
        'target_period': '2007-2018',
        'total': total,
        'success': success,
        'skip': skip,
        'fail': fail,
        'elapsed_time': elapsed,
        'timestamp': datetime.now().isoformat()
    }
    
    with open('download_missing_stock_result_fixed.json', 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    
    return result

if __name__ == '__main__':
    result = download_missing_stock_data()
    print(f"\n=== 下载完成 ===")
    print(f"成功补充: {result['success']} 只股票")
    print(f"跳过: {result['skip']} 只股票（数据完整）")
    print(f"失败: {result['fail']} 只股票")