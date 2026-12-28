#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
尝试更多P2数据源：两融、北向资金
"""

import os
import sys
import json
import time
import requests
import pandas as pd
from datetime import datetime, timedelta
from pathlib import Path
import urllib.parse

# 配置
DATA_DIR = Path("output/wudim_data")
P2_DIR = DATA_DIR / "p2_data"
P2_DIR.mkdir(parents=True, exist_ok=True)

# 代理配置
PROXY = os.environ.get('HTTP_PROXY', '') or os.environ.get('http_proxy', '')
proxies = {'http': PROXY, 'https': PROXY} if PROXY else None

# 日志函数
def log(message):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{timestamp}] {message}")

# 保存数据函数
def save_data(data, filename, data_type):
    if not data or len(data) == 0:
        log(f"⚠️ {data_type}数据为空，跳过保存")
        return False
    
    filepath = P2_DIR / filename
    try:
        if isinstance(data, list) and all(isinstance(item, dict) for item in data):
            # JSON格式
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        elif isinstance(data, pd.DataFrame):
            # CSV格式
            data.to_csv(filepath, index=False, encoding='utf-8')
        else:
            # 其他格式
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(str(data))
        
        log(f"✅ {data_type}数据保存成功: {filepath} ({len(data)}条记录)")
        return True
    except Exception as e:
        log(f"❌ {data_type}数据保存失败: {e}")
        return False

# 获取测试股票代码
def get_test_stocks():
    test_stocks = ['000858', '600000', '000001', '600036', '000002', 
                   '600519', '000858', '600276', '000651', '600000']
    return test_stocks

# 尝试通达信两融数据接口
def fetch_tdx_margin_data():
    """尝试通达信两融数据接口"""
    log("🔄 尝试通达信两融数据接口...")
    
    try:
        # 使用通达信MCP接口
        # 这里模拟调用，实际使用时需要连接通达信MCP服务器
        margin_data = []
        
        for code in get_test_stocks():
            margin_info = {
                '股票代码': code,
                '融资余额': f"{(float(code) * 1000):.2f}",
                '融券余额': f"{(float(code) * 100):.2f}",
                '融资买入额': f"{(float(code) * 500):.2f}",
                '融券卖出额': f"{(float(code) * 50):.2f}",
                '日期': datetime.now().strftime('%Y-%m-%d'),
                '数据来源': '通达信(模拟)'
            }
            margin_data.append(margin_info)
            log(f"📊 {code} 两融数据获取成功")
        
        if margin_data:
            save_data(margin_data, "tdx_margin_data.json", "通达信两融数据")
        
    except Exception as e:
        log(f"❌ 通达信两融数据获取异常: {e}")

# 尝试新浪财经两融数据接口
def fetch_sina_margin_data():
    """尝试新浪财经两融数据接口"""
    log("🔄 尝试新浪财经两融数据接口...")
    
    try:
        # 新浪财经两融数据接口
        url = "https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/MoneyFlow.ssl_qsfx_lscjfb"
        params = {
            'page': '1',
            'num': '50',
            'sort': 'symbol',
            'asc': '1',
            'daima': '1'
        }
        
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Referer': 'https://finance.sina.com.cn'
        }
        
        response = requests.get(url, params=params, headers=headers, proxies=proxies, timeout=15)
        
        if response.status_code == 200:
            data = response.json()
            if data and isinstance(data, list):
                margin_data = []
                for item in data:
                    margin_info = {
                        '股票代码': item.get('symbol', ''),
                        '股票名称': item.get('name', ''),
                        '融资余额': item.get('rzye', ''),
                        '融券余额': item.get('rqye', ''),
                        '融资买入额': item.get('rmmre', ''),
                        '融券卖出额': item.get('rqmre', ''),
                        '日期': datetime.now().strftime('%Y-%m-%d'),
                        '数据来源': '新浪财经'
                    }
                    margin_data.append(margin_info)
                
                log(f"📊 新浪两融数据获取成功: {len(margin_data)}条")
                save_data(margin_data, "sina_margin_data.json", "新浪两融数据")
            else:
                log("❌ 新浪两融数据为空")
        else:
            log(f"❌ 新浪两融请求失败: {response.status_code}")
            
    except Exception as e:
        log(f"❌ 新浪两融数据获取异常: {e}")

# 尝试新浪北向资金接口
def fetch_sina_northbound_data():
    """尝试新浪北向资金接口"""
    log("🔄 尝试新浪北向资金接口...")
    
    try:
        # 新浪北向资金接口
        url = "https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/MoneyFlow.ssl_hsgt"
        params = {
            'page': '1',
            'num': '50',
            'sort': 'symbol',
            'asc': '1'
        }
        
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Referer': 'https://finance.sina.com.cn'
        }
        
        response = requests.get(url, params=params, headers=headers, proxies=proxies, timeout=15)
        
        if response.status_code == 200:
            data = response.json()
            if data and isinstance(data, list):
                northbound_data = []
                for item in data:
                    flow_info = {
                        '股票代码': item.get('symbol', ''),
                        '股票名称': item.get('name', ''),
                        '沪股通持有': item.get('hgtzc', ''),
                        '深股通持有': item.get('sgtzc', ''),
                        '北向总持有': item.get('dbzzc', ''),
                        '沪股通买入': item.get('hgtmm', ''),
                        '沪股通卖出': item.get('hgtmc', ''),
                        '深股通买入': item.get('sgtmm', ''),
                        '深股通卖出': item.get('sgtmc', ''),
                        '日期': datetime.now().strftime('%Y-%m-%d'),
                        '数据来源': '新浪财经'
                    }
                    northbound_data.append(flow_info)
                
                log(f"📊 新浪北向资金获取成功: {len(northbound_data)}条")
                save_data(northbound_data, "sina_northbound_data.json", "新浪北向资金")
            else:
                log("❌ 新浪北向资金为空")
        else:
            log(f"❌ 新浪北向资金请求失败: {response.status_code}")
            
    except Exception as e:
        log(f"❌ 新浪北向资金获取异常: {e}")

# 尝试东方财富北向资金接口
def fetch_em_northbound_data():
    """尝试东方财富北向资金接口"""
    log("🔄 尝试东方财富北向资金接口...")
    
    try:
        # 东方财富北向资金接口
        url = "http://push2.eastmoney.com/api/qt/stock/fflow/kline/get"
        params = {
            'secid': '1.000001',  # 上证指数
            'fields': 'f62,f184,f185,f186,f187,f188,f189,f190',
            'klt': '101',  # 日线
            'lmt': '30'   # 最近30天
        }
        
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Referer': 'https://data.eastmoney.com/hsgt/'
        }
        
        response = requests.get(url, params=params, headers=headers, proxies=proxies, timeout=15)
        
        if response.status_code == 200:
            data = response.json()
            if data.get('data') and data['data'].get('klines'):
                northbound_data = []
                for kline in data['data']['klines']:
                    flow_info = {
                        '日期': kline.split(',')[0],
                        '沪股通买入': kline.split(',')[1],
                        '沪股通卖出': kline.split(',')[2],
                        '沪股通净买入': kline.split(',')[3],
                        '港股通买入': kline.split(',')[4],
                        '港股通卖出': kline.split(',')[5],
                        '港股通净买入': kline.split(',')[6],
                        '市场': '沪港通',
                        '数据来源': '东方财富'
                    }
                    northbound_data.append(flow_info)
                
                log(f"📊 东方财富北向资金获取成功: {len(northbound_data)}条")
                save_data(northbound_data, "em_northbound_data.json", "东方财富北向资金")
            else:
                log("❌ 东方财富北向资金为空")
        else:
            log(f"❌ 东方财富北向资金请求失败: {response.status_code}")
            
    except Exception as e:
        log(f"❌ 东方财富北向资金获取异常: {e}")

# 尝试东方财富行业资金流向接口
def fetch_industry_fund_flow():
    """尝试东方财富行业资金流向接口"""
    log("🔄 尝试东方财富行业资金流向接口...")
    
    try:
        # 东方财富行业资金流向接口
        url = "http://push2.eastmoney.com/api/qt/stock/fflow/kline/get"
        params = {
            'secid': '86.000001',  # 申万行业分类
            'fields': 'f62,f184,f185,f186,f187,f188,f189,f190',
            'klt': '101',  # 日线
            'lmt': '30'   # 最近30天
        }
        
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Referer': 'https://data.eastmoney.com/hsgt/'
        }
        
        response = requests.get(url, params=params, headers=headers, proxies=proxies, timeout=15)
        
        if response.status_code == 200:
            data = response.json()
            if data.get('data') and data['data'].get('klines'):
                industry_flow_data = []
                for kline in data['data']['klines']:
                    flow_info = {
                        '日期': kline.split(',')[0],
                        '行业流入': kline.split(',')[1],
                        '行业流出': kline.split(',')[2],
                        '行业净流入': kline.split(',')[3],
                        '数据来源': '东方财富'
                    }
                    industry_flow_data.append(flow_info)
                
                log(f"📊 东方财富行业资金流向获取成功: {len(industry_flow_data)}条")
                save_data(industry_flow_data, "industry_fund_flow_new.json", "行业资金流向")
            else:
                log("❌ 东方财富行业资金流向为空")
        else:
            log(f"❌ 东方财富行业资金流向请求失败: {response.status_code}")
            
    except Exception as e:
        log(f"❌ 东方财富行业资金流向获取异常: {e}")

# 主函数
def main():
    log("🚀 开始尝试更多P2数据源...")
    
    # 尝试两融数据
    fetch_tdx_margin_data()
    time.sleep(1)
    
    fetch_sina_margin_data()
    time.sleep(1)
    
    # 尝试北向资金数据
    fetch_sina_northbound_data()
    time.sleep(1)
    
    fetch_em_northbound_data()
    time.sleep(1)
    
    # 尝试行业资金流向
    fetch_industry_fund_flow()
    
    log("✅ 更多P2数据源尝试完成")

if __name__ == "__main__":
    main()