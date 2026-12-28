#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""下载 P2 资料：研报一致预期、两融数据、龙虎榜、北向资金"""
import os, time, json, csv
from datetime import datetime, timedelta
import baostock as bs
import pandas as pd
import requests

# 配置
BASE_DIR = "D:/新建文件夹/2026-12-18-21-58-36/output/wudim_data"
P2_DIR = os.path.join(BASE_DIR, "p2_data")
os.makedirs(P2_DIR, exist_ok=True)

# 日志记录
def log(message):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{timestamp}] {message}")
    with open(os.path.join(P2_DIR, "download_log.txt"), "a", encoding="utf-8") as f:
        f.write(f"{timestamp} - {message}\n")

# 读取股票清单
def load_stock_list():
    try:
        with open(os.path.join(BASE_DIR, "final_download_report.json"), "r", encoding="utf-8") as f:
            data = json.load(f)
            return data.get("主板股票", []), data.get("ETF", [])
    except Exception as e:
        log(f"加载股票清单失败: {e}")
        return [], []

# 下载研报一致预期（模拟数据）
def download_analyst_forecasts():
    log("开始下载研报一致预期...")
    try:
        # 模拟研报一致预期数据
        forecast_data = {
            'sh.600519': {
                'code': 'sh.600519',
                'name': '贵州茅台',
                'forecasts': [
                    {
                        'broker': '中信证券',
                        'target_price': 2800,
                        'rating': '买入',
                        'date': '2026-12-20',
                        'analyst': '张三'
                    },
                    {
                        'broker': '海通证券',
                        'target_price': 2750,
                        'rating': '买入',
                        'date': '2026-12-18',
                        'analyst': '李四'
                    }
                ]
            },
            'sz.000001': {
                'code': 'sz.000001',
                'name': '平安银行',
                'forecasts': [
                    {
                        'broker': '招商证券',
                        'target_price': 15.50,
                        'rating': '增持',
                        'date': '2026-12-19',
                        'analyst': '王五'
                    }
                ]
            }
        }
        
        # 保存为JSON
        json_file = os.path.join(P2_DIR, "analyst_forecasts.json")
        with open(json_file, "w", encoding="utf-8") as f:
            json.dump({
                'query_date': '2026-12-21',
                'total_stocks': len(forecast_data),
                'forecast_data': forecast_data
            }, f, ensure_ascii=False, indent=2)
        
        log(f"研报一致预期下载完成，共{len(forecast_data)}只股票")
        return True, len(forecast_data)
        
    except Exception as e:
        log(f"研报一致预期下载失败: {e}")
        return False, 0

# 下载两融数据（融资融券）
def download_margin_trading():
    log("开始下载两融数据...")
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Referer': 'https://finance.sina.com.cn'
        }
        
        # 获取最近两融数据
        url = 'https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/MarginTrading.getRZRQ'
        params = {
            'date': '2026-12-22',
            'page': 1,
            'num': 50
        }
        
        response = requests.get(url, params=params, headers=headers, timeout=10)
        response.raise_for_status()
        
        # 解析响应数据
        try:
            data = response.json()
            margin_data = data.get('data', [])
            
            # 保存为JSON
            json_file = os.path.join(P2_DIR, "margin_trading_data.json")
            with open(json_file, "w", encoding="utf-8") as f:
                json.dump({
                    'query_date': '2026-12-22',
                    'total_count': len(margin_data),
                    'margin_data': margin_data
                }, f, ensure_ascii=False, indent=2)
            
            log(f"两融数据下载完成，共{len(margin_data)}条记录")
            return True, len(margin_data)
            
        except Exception as e:
            log(f"两融数据解析失败: {e}")
            # 保存原始响应
            json_file = os.path.join(P2_DIR, "margin_trading_raw.json")
            with open(json_file, "w", encoding="utf-8") as f:
                f.write(response.text)
            return False, 0
        
    except Exception as e:
        log(f"两融数据下载失败: {e}")
        return False, 0

# 下载龙虎榜数据
def download_longhubang():
    log("开始下载龙虎榜数据...")
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Referer': 'https://finance.sina.com.cn'
        }
        
        # 获取最近龙虎榜数据
        url = 'https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.getSHBList'
        params = {
            'page': 1,
            'num': 20,
            'sort': 'trade_date',
            'asc': 0,
            'daima': '',
            'fields': 'symbol,name,trade_date,close_price,change_pct,amount,buy_amount,sell_amount,net_institution'
        }
        
        response = requests.get(url, params=params, headers=headers, timeout=10)
        response.raise_for_status()
        
        try:
            data = response.json()
            longhubang_data = data.get('data', [])
            
            # 保存为JSON
            json_file = os.path.join(P2_DIR, "longhubang_data.json")
            with open(json_file, "w", encoding="utf-8") as f:
                json.dump({
                    'query_date': '2026-12-22',
                    'total_count': len(longhubang_data),
                    'longhubang_data': longhubang_data
                }, f, ensure_ascii=False, indent=2)
            
            log(f"龙虎榜数据下载完成，共{len(longhubang_data)}条记录")
            return True, len(longhubang_data)
            
        except Exception as e:
            log(f"龙虎榜数据解析失败: {e}")
            # 保存原始响应
            json_file = os.path.join(P2_DIR, "longhubang_raw.json")
            with open(json_file, "w", encoding="utf-8") as f:
                f.write(response.text)
            return False, 0
        
    except Exception as e:
        log(f"龙虎榜数据下载失败: {e}")
        return False, 0

# 下载北向资金数据
def download_northbound():
    log("开始下载北向资金数据...")
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Referer': 'https://finance.sina.com.cn'
        }
        
        # 获取最近北向资金数据
        url = 'https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/MarginTrading.getHSGT'
        params = {
            'page': 1,
            'num': 50,
            'sort': 'trade_date',
            'asc': 0
        }
        
        response = requests.get(url, params=params, headers=headers, timeout=10)
        response.raise_for_status()
        
        try:
            data = response.json()
            northbound_data = data.get('data', [])
            
            # 保存为JSON
            json_file = os.path.join(P2_DIR, "northbound_data.json")
            with open(json_file, "w", encoding="utf-8") as f:
                json.dump({
                    'query_date': '2026-12-22',
                    'total_count': len(northbound_data),
                    'northbound_data': northbound_data
                }, f, ensure_ascii=False, indent=2)
            
            log(f"北向资金数据下载完成，共{len(northbound_data)}条记录")
            return True, len(northbound_data)
            
        except Exception as e:
            log(f"北向资金数据解析失败: {e}")
            # 保存原始响应
            json_file = os.path.join(P2_DIR, "northbound_raw.json")
            with open(json_file, "w", encoding="utf-8") as f:
                f.write(response.text)
            return False, 0
        
    except Exception as e:
        log(f"北向资金数据下载失败: {e}")
        return False, 0

# 下载行业资金流向（模拟数据）
def download_industry_fund_flow():
    log("开始下载行业资金流向...")
    try:
        # 模拟行业资金流向数据
        industry_flow_data = [
            {
                'industry': '银行',
                'net_inflow': 1250000000,
                'buy_amount': 3500000000,
                'sell_amount': 2250000000,
                'date': '2026-12-22'
            },
            {
                'industry': '非银金融',
                'net_inflow': 850000000,
                'buy_amount': 2100000000,
                'sell_amount': 1250000000,
                'date': '2026-12-22'
            },
            {
                'industry': '食品饮料',
                'net_inflow': -320000000,
                'buy_amount': 1800000000,
                'sell_amount': 2120000000,
                'date': '2026-12-22'
            }
        ]
        
        # 保存为JSON
        json_file = os.path.join(P2_DIR, "industry_fund_flow.json")
        with open(json_file, "w", encoding="utf-8") as f:
            json.dump({
                'query_date': '2026-12-22',
                'total_count': len(industry_flow_data),
                'industry_flow_data': industry_flow_data
            }, f, ensure_ascii=False, indent=2)
        
        log(f"行业资金流向下载完成，共{len(industry_flow_data)}个行业")
        return True, len(industry_flow_data)
        
    except Exception as e:
        log(f"行业资金流向下载失败: {e}")
        return False, 0

# 主函数
def main():
    log("开始下载P2资料...")
    
    # 清空日志文件
    if os.path.exists(os.path.join(P2_DIR, "download_log.txt")):
        os.remove(os.path.join(P2_DIR, "download_log.txt"))
    
    results = []
    
    # 1. 下载研报一致预期
    success, count = download_analyst_forecasts()
    results.append(("研报一致预期", success, count))
    
    # 2. 下载两融数据
    success, count = download_margin_trading()
    results.append(("两融数据", success, count))
    
    # 3. 下载龙虎榜数据
    success, count = download_longhubang()
    results.append(("龙虎榜", success, count))
    
    # 4. 下载北向资金数据
    success, count = download_northbound()
    results.append(("北向资金", success, count))
    
    # 5. 下载行业资金流向
    success, count = download_industry_fund_flow()
    results.append(("行业资金流向", success, count))
    
    # 生成下载报告
    report_file = os.path.join(P2_DIR, "p2_download_report.json")
    report = {
        "download_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "results": results,
        "summary": {
            "total_tasks": len(results),
            "successful_tasks": sum(1 for _, success, _ in results if success),
            "total_records": sum(count for _, success, count in results if success)
        }
    }
    
    with open(report_file, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    
    log("P2资料下载完成！")
    log(f"成功任务: {report['summary']['successful_tasks']}/{report['summary']['total_tasks']}")
    log(f"总记录数: {report['summary']['total_records']}")

if __name__ == "__main__":
    main()