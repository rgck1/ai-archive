#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试Baostock连接和数据获取
"""

import baostock as bs
import pandas as pd
import logging

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def test_baostock():
    """测试Baostock功能"""
    print("=== 测试Baostock连接 ===")
    
    try:
        # 登录
        lg = bs.login()
        print(f"登录状态: {lg.error_code}, {lg.error_msg}")
        
        # 测试获取股票列表
        print("\n=== 测试获取股票列表 ===")
        try:
            # 尝试不同的日期
            today = pd.Timestamp.now().strftime('%Y-%m-%d')
            yesterday = (pd.Timestamp.now() - pd.Timedelta(days=1)).strftime('%Y-%m-%d')
            
            print(f"尝试今天({today})的股票列表...")
            stock_list_today = bs.query_all_stock(day=today).get_data()
            print(f"今天股票列表行数: {len(stock_list_today)}")
            
            print(f"尝试昨天({yesterday})的股票列表...")
            try:
                stock_list_yesterday = bs.query_all_stock(day=yesterday).get_data()
                print(f"昨天股票列表行数: {len(stock_list_yesterday)}")
            except Exception as e:
                print(f"获取昨天股票列表失败: {e}")
                stock_list_yesterday = pd.DataFrame()
            
            # 测试获取具体股票数据（不依赖股票列表）
            print("\n=== 测试获取具体股票数据 ===")
            # 获取浦发银行数据
            rs = bs.query_history_k_data_plus(
                "sh.600000",
                "date,code,open,high,low,close,volume",
                start_date="2024-01-01",
                end_date="2024-12-31",
                frequency="d",
                adjustflag="2"
            )
            
            data_list = []
            while rs.error_code == '0' and rs.next():
                data_list.append(rs.get_row_data())
            
            df = pd.DataFrame(data_list, columns=rs.fields)
            print(f"浦发银行数据: {len(df)} 行")
            if len(df) > 0:
                print(df.head())
            
            # 测试获取指数数据
            print("\n=== 测试获取指数数据 ===")
            rs_index = bs.query_history_k_data_plus(
                "sh.000001",
                "date,code,open,high,low,close",
                start_date="2024-01-01",
                end_date="2024-12-31",
                frequency="d",
                adjustflag="3"
            )
            
            data_list_index = []
            while rs_index.error_code == '0' and rs_index.next():
                data_list_index.append(rs_index.get_row_data())
            
            df_index = pd.DataFrame(data_list_index, columns=rs_index.fields)
            print(f"上证指数数据: {len(df_index)} 行")
            if len(df_index) > 0:
                print(df_index.head())
            
        except Exception as e:
            print(f"获取数据时出错: {e}")
            import traceback
            traceback.print_exc()
        
        # 登出
        bs.logout()
        print("Baostock测试完成")
        
    except Exception as e:
        print(f"测试失败: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_baostock()