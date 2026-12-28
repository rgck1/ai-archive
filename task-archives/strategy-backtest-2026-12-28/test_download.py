#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试下载脚本修改后的功能
"""
import os
import sys
import time
sys.path.append('.')

from batch_download_all import START_DATE, TX_SEGMENTS, load_universe, to_tx_code

def test_config():
    """测试配置修改"""
    print("=== 测试配置修改 ===")
    print(f"START_DATE: {START_DATE}")
    print(f"TX_SEGMENTS 数量: {len(TX_SEGMENTS)}")
    print("分段时间范围:")
    for i, (start, end) in enumerate(TX_SEGMENTS):
        print(f"  {i+1:2d}. {start} ~ {end}")
    print()

def test_universe_loading():
    """测试股票池加载"""
    print("=== 测试股票池加载 ===")
    try:
        stocks = load_universe('stock')
        etfs = load_universe('etf')
        print(f"主板股票数量: {len(stocks)}")
        print(f"ETF数量: {len(etfs)}")
        
        # 显示前3只股票
        if stocks:
            print("前3只股票:")
            for i, stock in enumerate(stocks[:3]):
                print(f"  {i+1}. {stock['code']} - {stock.get('name', 'N/A')}")
        
        # 显示前3只ETF
        if etfs:
            print("前3只ETF:")
            for i, etf in enumerate(etfs[:3]):
                print(f"  {i+1}. {etf['code']} - {etf.get('name', 'N/A')}")
        print()
        
    except Exception as e:
        print(f"股票池加载失败: {e}")
        print()

def test_tx_code_conversion():
    """测试腾讯代码转换"""
    print("=== 测试腾讯代码转换 ===")
    test_codes = ['000001', '600000', '300750', '159919', '510050']
    for code in test_codes:
        tx_code = to_tx_code(code)
        print(f"股票代码 {code} -> 腾讯代码 {tx_code}")
    print()

def test_download_single_stock():
    """测试单只股票下载（仅测试不实际下载）"""
    print("=== 测试单只股票下载准备 ===")
    try:
        stocks = load_universe('stock')
        if stocks:
            test_stock = stocks[0]
            print(f"测试股票: {test_stock['code']} - {test_stock.get('name', 'N/A')}")
            
            # 检查输出目录
            from batch_download_all import STOCK_DIR
            print(f"输出目录: {STOCK_DIR}")
            
            # 检查文件是否存在
            test_file = os.path.join(STOCK_DIR, f"{test_stock['code']}_daily.csv")
            if os.path.exists(test_file):
                print(f"文件已存在: {test_file}")
                # 检查文件大小
                size = os.path.getsize(test_file)
                print(f"文件大小: {size} 字节")
            else:
                print(f"文件不存在: {test_file}")
                print("准备下载...")
            print()
            
    except Exception as e:
        print(f"测试下载失败: {e}")
        print()

def test_download_single_etf():
    """测试单只ETF下载（仅测试不实际下载）"""
    print("=== 测试单只ETF下载准备 ===")
    try:
        etfs = load_universe('etf')
        if etfs:
            test_etf = etfs[0]
            print(f"测试ETF: {test_etf['code']} - {test_etf.get('name', 'N/A')}")
            
            # 检查输出目录
            from batch_download_all import ETF_DIR
            print(f"输出目录: {ETF_DIR}")
            
            # 检查文件是否存在
            test_file = os.path.join(ETF_DIR, f"{test_etf['code']}.csv")
            if os.path.exists(test_file):
                print(f"文件已存在: {test_file}")
                # 检查文件大小
                size = os.path.getsize(test_file)
                print(f"文件大小: {size} 字节")
            else:
                print(f"文件不存在: {test_file}")
                print("准备下载...")
            print()
            
    except Exception as e:
        print(f"测试ETF下载失败: {e}")
        print()

def main():
    """主函数"""
    print("开始测试 batch_download_all.py 修改后的功能")
    print("=" * 50)
    
    test_config()
    test_universe_loading()
    test_tx_code_conversion()
    test_download_single_stock()
    test_download_single_etf()
    
    print("测试完成！")
    print("\n注意：实际下载请使用以下命令：")
    print("python batch_download_all.py --type stock --limit 5  # 测试下载5只股票")
    print("python batch_download_all.py --type etf --limit 5    # 测试下载5只ETF")
    print("python batch_download_all.py --type stock --shard 0/4 # 分片下载股票")

if __name__ == '__main__':
    main()