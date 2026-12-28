#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""下载 P0 核心资料：财务三表、估值、资金流、指数成分、交易日历"""
import os, time, json, csv
from datetime import datetime, timedelta
import baostock as bs
import pandas as pd

# 配置
BASE_DIR = "D:/新建文件夹/2026-12-18-21-58-36/output/wudim_data"
P0_DIR = os.path.join(BASE_DIR, "p0_core_data")
os.makedirs(P0_DIR, exist_ok=True)

# 日志记录
def log(message):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{timestamp}] {message}")
    with open(os.path.join(P0_DIR, "download_log.txt"), "a", encoding="utf-8") as f:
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

# 下载交易日历
def download_trade_calendar():
    log("开始下载交易日历...")
    try:
        bs.login()
        
        # 获取最近10年的交易日历
        end_date = datetime.now().strftime("%Y-%m-%d")
        start_date = (datetime.now() - timedelta(days=365*10)).strftime("%Y-%m-%d")
        
        rs = bs.query_trade_dates(start_date=start_date, end_date=end_date)
        trade_dates = []
        while rs.error_code == '0' and rs.next():
            row = rs.get_row_data()
            trade_dates.append({
                'calendar_date': row[0],
                'is_trading_day': row[1]
            })
        
        bs.logout()
        
        # 保存为CSV
        csv_file = os.path.join(P0_DIR, "trade_calendar.csv")
        df = pd.DataFrame(trade_dates)
        df.to_csv(csv_file, index=False, encoding='utf-8-sig')
        
        log(f"交易日历下载完成，共{len(trade_dates)}条记录")
        return True, len(trade_dates)
        
    except Exception as e:
        log(f"交易日历下载失败: {e}")
        return False, 0

# 下载指数成分股
def download_index_composition():
    log("开始下载指数成分股...")
    try:
        bs.login()
        
        index_data = {}
        
        # 沪深300
        rs = bs.query_hs300_stocks(date='2026-12-21')
        hs300_stocks = []
        while rs.error_code == '0' and rs.next():
            row = rs.get_row_data()
            hs300_stocks.append({
                'code': row[1],
                'name': row[2]
            })
        index_data['hs300'] = hs300_stocks
        
        # 中证500
        rs = bs.query_zz500_stocks(date='2026-12-21')
        zz500_stocks = []
        while rs.error_code == '0' and rs.next():
            row = rs.get_row_data()
            zz500_stocks.append({
                'code': row[1],
                'name': row[2]
            })
        index_data['zz500'] = zz500_stocks
        
        # 上证50
        rs = bs.query_sz50_stocks(date='2026-12-21')
        sz50_stocks = []
        while rs.error_code == '0' and rs.next():
            row = rs.get_row_data()
            sz50_stocks.append({
                'code': row[1],
                'name': row[2]
            })
        index_data['sz50'] = sz50_stocks
        
        bs.logout()
        
        # 保存为JSON
        json_file = os.path.join(P0_DIR, "index_composition.json")
        with open(json_file, "w", encoding="utf-8") as f:
            json.dump(index_data, f, ensure_ascii=False, indent=2)
        
        total_stocks = len(hs300_stocks) + len(zz500_stocks) + len(sz50_stocks)
        log(f"指数成分股下载完成，共{total_stocks}只股票")
        return True, total_stocks
        
    except Exception as e:
        log(f"指数成分股下载失败: {e}")
        return False, 0

# 下载财务数据（示例：最近季度）
def download_financial_data(sample_stocks=None):
    log("开始下载财务数据...")
    try:
        if sample_stocks is None:
            # 使用样本股票测试
            sample_stocks = ['sh.600000', 'sh.600519', 'sz.000001']
        
        bs.login()
        
        financial_data = {}
        current_date = datetime.now()
        
        for code in sample_stocks:
            stock_code = code.replace('sh.', '').replace('sz.', '')
            financial_data[stock_code] = {}
            
            # 获取最新季度
            quarter = (current_date.month - 1) // 3 + 1
            year = current_date.year
            
            # 利润表
            rs = bs.query_profit_data(code=code, year=year, quarter=quarter)
            profit_data = []
            while rs.error_code == '0' and rs.next():
                profit_data.append(rs.get_row_data())
            
            # 资产负债表
            rs = bs.query_balance_data(code=code, year=year, quarter=quarter)
            balance_data = []
            while rs.error_code == '0' and rs.next():
                balance_data.append(rs.get_row_data())
            
            # 现金流量表
            rs = bs.query_cash_flow_data(code=code, year=year, quarter=quarter)
            cashflow_data = []
            while rs.error_code == '0' and rs.next():
                cashflow_data.append(rs.get_row_data())
            
            financial_data[stock_code] = {
                'profit': profit_data,
                'balance': balance_data,
                'cashflow': cashflow_data
            }
            
            log(f"股票 {code} 财务数据下载完成")
            
            # 避免请求过快
            time.sleep(0.1)
        
        bs.logout()
        
        # 保存为JSON
        json_file = os.path.join(P0_DIR, "sample_financial_data.json")
        with open(json_file, "w", encoding="utf-8") as f:
            json.dump(financial_data, f, ensure_ascii=False, indent=2)
        
        log(f"财务数据下载完成，共处理{len(sample_stocks)}只股票")
        return True, len(sample_stocks)
        
    except Exception as e:
        log(f"财务数据下载失败: {e}")
        return False, 0

# 下载估值历史数据（示例）
def download_valuation_history():
    log("开始下载估值历史数据...")
    try:
        bs.login()
        
        # 使用样本股票下载8年估值历史
        sample_stock = 'sh.600519'
        rs = bs.query_history_k_data_plus(
            sample_stock,
            'date,peTTM,pbMRQ,psTTM',
            start_date='2018-01-01',
            end_date='2026-12-22',
            frequency='d',
            adjustflag='3'
        )
        
        valuation_data = []
        while rs.error_code == '0' and rs.next():
            valuation_data.append(rs.get_row_data())
        
        bs.logout()
        
        # 保存为CSV
        csv_file = os.path.join(P0_DIR, "valuation_history_sample.csv")
        df = pd.DataFrame(valuation_data)
        df.to_csv(csv_file, index=False, encoding='utf-8-sig')
        
        log(f"估值历史数据下载完成，共{len(valuation_data)}条记录")
        return True, len(valuation_data)
        
    except Exception as e:
        log(f"估值历史数据下载失败: {e}")
        return False, 0

# 主函数
def main():
    log("开始下载P0核心资料...")
    
    # 清空日志文件
    if os.path.exists(os.path.join(P0_DIR, "download_log.txt")):
        os.remove(os.path.join(P0_DIR, "download_log.txt"))
    
    results = []
    
    # 1. 下载交易日历
    success, count = download_trade_calendar()
    results.append(("交易日历", success, count))
    
    # 2. 下载指数成分股
    success, count = download_index_composition()
    results.append(("指数成分股", success, count))
    
    # 3. 下载财务数据（样本）
    success, count = download_financial_data()
    results.append(("财务数据", success, count))
    
    # 4. 下载估值历史数据
    success, count = download_valuation_history()
    results.append(("估值历史", success, count))
    
    # 生成下载报告
    report_file = os.path.join(P0_DIR, "p0_download_report.json")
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
    
    log("P0核心资料下载完成！")
    log(f"成功任务: {report['summary']['successful_tasks']}/{report['summary']['total_tasks']}")
    log(f"总记录数: {report['summary']['total_records']}")

if __name__ == "__main__":
    main()