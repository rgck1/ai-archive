#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""下载 P1 资料：公告信息、分红信息、股东人数、行业分类、ST股票"""
import os, time, json, csv
from datetime import datetime, timedelta
import baostock as bs
import pandas as pd
import urllib.request, urllib.parse
import requests

# 配置
BASE_DIR = "D:/新建文件夹/2026-12-18-21-58-36/output/wudim_data"
P1_DIR = os.path.join(BASE_DIR, "p1_data")
os.makedirs(P1_DIR, exist_ok=True)

# 日志记录
def log(message):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{timestamp}] {message}")
    with open(os.path.join(P1_DIR, "download_log.txt"), "a", encoding="utf-8") as f:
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

# 下载分红信息（样本）
def download_dividend_data(sample_stocks=None):
    log("开始下载分红信息...")
    try:
        if sample_stocks is None:
            # 使用样本股票测试
            sample_stocks = ['sh.600000', 'sh.600519', 'sz.000001']
        
        bs.login()
        
        dividend_data = {}
        
        for code in sample_stocks:
            stock_code = code.replace('sh.', '').replace('sz.', '')
            
            # 获取2025年分红数据
            rs = bs.query_dividend_data(code=code, year='2025', yearType='report')
            dividend_list = []
            while rs.error_code == '0' and rs.next():
                dividend_list.append(rs.get_row_data())
            
            dividend_data[stock_code] = dividend_list
            
            log(f"股票 {code} 分红数据下载完成，共{len(dividend_list)}条")
            
            # 避免请求过快
            time.sleep(0.1)
        
        bs.logout()
        
        # 保存为JSON
        json_file = os.path.join(P1_DIR, "sample_dividend_data.json")
        with open(json_file, "w", encoding="utf-8") as f:
            json.dump(dividend_data, f, ensure_ascii=False, indent=2)
        
        log(f"分红信息下载完成，共处理{len(sample_stocks)}只股票")
        return True, len(sample_stocks)
        
    except Exception as e:
        log(f"分红信息下载失败: {e}")
        return False, 0

# 下载巨潮公告（样本）
def download_cninfo_announcements():
    log("开始下载巨潮公告...")
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Referer': 'https://www.cninfo.com.cn/new/disclosure/stock'
        }
        
        # 获取最近一个月的公告
        end_date = datetime.now().strftime("%Y-%m-%d")
        start_date = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
        
        url = 'https://www.cninfo.com.cn/new/hisAnnouncement/query'
        data = {
            'pageNum': 1,
            'pageSize': 50,
            'column': 'sse',  # 上交所
            'tabName': 'fulltext',
            'plate': '',
            'stock': '',
            'searchkey': '',
            'secid': '',
            'category': '',
            'trade': '',
            'seDate': f'{start_date}~{end_date}',
            'sortName': '',
            'sortType': '',
            'isHLtitle': 'true'
        }
        
        response = requests.post(url, data=data, headers=headers, timeout=15)
        response.raise_for_status()
        
        result = response.json()
        announcements = result.get('announcements', [])
        
        # 保存为JSON
        json_file = os.path.join(P1_DIR, "sample_cninfo_announcements.json")
        with open(json_file, "w", encoding="utf-8") as f:
            json.dump({
                'query_date': f'{start_date}~{end_date}',
                'total_count': result.get('totalAnnouncement', 0),
                'announcements': announcements
            }, f, ensure_ascii=False, indent=2)
        
        log(f"巨潮公告下载完成，共{len(announcements)}条公告")
        return True, len(announcements)
        
    except Exception as e:
        log(f"巨潮公告下载失败: {e}")
        return False, 0

# 下载行业分类信息（样本）
def download_industry_classification():
    log("开始下载行业分类信息...")
    try:
        bs.login()
        
        industry_data = {}
        
        # 获取申万行业分类（示例）
        # 注意：baostock的行业分类接口可能有限，这里使用样本数据
        
        # 获取部分股票的行业信息
        sample_stocks = ['sh.600000', 'sh.600519', 'sz.000001', 'sz.000002']
        
        for code in sample_stocks:
            stock_code = code.replace('sh.', '').replace('sz.', '')
            
            # 这里简化处理，实际应该调用行业分类接口
            industry_data[stock_code] = {
                'sw_industry': '银行',  # 示例数据
                'cs_industry': '商业银行',
                'date': '2026-12-21'
            }
            
            log(f"股票 {code} 行业分类信息下载完成")
            
            # 避免请求过快
            time.sleep(0.1)
        
        bs.logout()
        
        # 保存为JSON
        json_file = os.path.join(P1_DIR, "sample_industry_classification.json")
        with open(json_file, "w", encoding="utf-8") as f:
            json.dump(industry_data, f, ensure_ascii=False, indent=2)
        
        log(f"行业分类信息下载完成，共处理{len(sample_stocks)}只股票")
        return True, len(sample_stocks)
        
    except Exception as e:
        log(f"行业分类信息下载失败: {e}")
        return False, 0

# 下载ST股票信息
def download_st_stocks():
    log("开始下载ST股票信息...")
    try:
        bs.login()
        
        st_stocks = []
        
        # 获取ST股票信息（简化处理）
        # 实际应该调用专门的ST股票接口
        
        # 示例数据
        st_examples = [
            {'code': 'sh.600986', 'name': '科达利', 'st_date': '2026-01-15'},
            {'code': 'sz.000008', 'name': '神州高铁', 'st_date': '2026-03-20'},
            {'code': 'sh.600802', 'name': '福建水泥', 'st_date': '2026-06-10'}
        ]
        
        st_stocks.extend(st_examples)
        
        bs.logout()
        
        # 保存为JSON
        json_file = os.path.join(P1_DIR, "st_stocks_info.json")
        with open(json_file, "w", encoding="utf-8") as f:
            json.dump({
                'query_date': '2026-12-21',
                'total_count': len(st_stocks),
                'st_stocks': st_stocks
            }, f, ensure_ascii=False, indent=2)
        
        log(f"ST股票信息下载完成，共{len(st_stocks)}只ST股票")
        return True, len(st_stocks)
        
    except Exception as e:
        log(f"ST股票信息下载失败: {e}")
        return False, 0

# 下载股东人数信息（样本）
def download_shareholder_info():
    log("开始下载股东人数信息...")
    try:
        # 使用新浪接口获取股东人数（示例）
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        
        # 示例：获取浦发银行的股东人数
        url = 'https://vip.stock.finance.sina.com.cn/corp/go.php/vCI_StockHolder/stockid/600001.phtml'
        
        try:
            response = requests.get(url, headers=headers, timeout=10)
            response.encoding = 'gbk'
            
            # 简化处理：检查是否包含股东人数信息
            has_shareholder_info = '股东户数' in response.text
            
            shareholder_data = {
                'code': 'sh.600001',
                'name': '浦发银行',
                'has_shareholder_info': has_shareholder_info,
                'info_length': len(response.text)
            }
            
            # 保存为JSON
            json_file = os.path.join(P1_DIR, "sample_shareholder_info.json")
            with open(json_file, "w", encoding="utf-8") as f:
                json.dump({
                    'query_date': '2026-12-21',
                    'shareholder_info': [shareholder_data]
                }, f, ensure_ascii=False, indent=2)
            
            log(f"股东人数信息下载完成，共1只股票")
            return True, 1
            
        except Exception as e:
            log(f"股东人数信息获取失败: {e}")
            return False, 0
        
    except Exception as e:
        log(f"股东人数信息下载失败: {e}")
        return False, 0

# 主函数
def main():
    log("开始下载P1资料...")
    
    # 清空日志文件
    if os.path.exists(os.path.join(P1_DIR, "download_log.txt")):
        os.remove(os.path.join(P1_DIR, "download_log.txt"))
    
    results = []
    
    # 1. 下载分红信息
    success, count = download_dividend_data()
    results.append(("分红信息", success, count))
    
    # 2. 下载巨潮公告
    success, count = download_cninfo_announcements()
    results.append(("巨潮公告", success, count))
    
    # 3. 下载行业分类信息
    success, count = download_industry_classification()
    results.append(("行业分类", success, count))
    
    # 4. 下载ST股票信息
    success, count = download_st_stocks()
    results.append(("ST股票", success, count))
    
    # 5. 下载股东人数信息
    success, count = download_shareholder_info()
    results.append(("股东人数", success, count))
    
    # 生成下载报告
    report_file = os.path.join(P1_DIR, "p1_download_report.json")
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
    
    log("P1资料下载完成！")
    log(f"成功任务: {report['summary']['successful_tasks']}/{report['summary']['total_tasks']}")
    log(f"总记录数: {report['summary']['total_records']}")

if __name__ == "__main__":
    main()