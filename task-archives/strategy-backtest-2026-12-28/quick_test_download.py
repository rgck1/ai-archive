#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
快速测试下载功能（仅测试1只股票和1只ETF）
"""
import os
import sys
import time
sys.path.append('.')

from batch_download_all import download_stock_tencent, download_etf_tencent, load_universe

def test_stock_download():
    """测试股票下载"""
    print("=== 测试股票下载 ===")
    try:
        stocks = load_universe('stock')
        if stocks:
            test_stock = stocks[0]  # 使用第一只股票测试
            print(f"测试股票: {test_stock['code']} - {test_stock.get('name', 'N/A')}")
            
            # 检查是否已存在
            from batch_download_all import STOCK_DIR
            test_file = os.path.join(STOCK_DIR, f"{test_stock['code']}_daily.csv")
            
            if os.path.exists(test_file) and os.path.getsize(test_file) > 1000:
                print(f"文件已存在，跳过下载")
                return True
            
            print("开始下载...")
            start_time = time.time()
            status, rows = download_stock_tencent(test_stock['code'])
            elapsed = time.time() - start_time
            
            print(f"下载完成: {status}, {rows} 行数据, 耗时 {elapsed:.1f}秒")
            
            if status == 'ok':
                print("✅ 股票下载测试成功")
                return True
            else:
                print(f"❌ 股票下载测试失败: {status}")
                return False
                
    except Exception as e:
        print(f"❌ 股票下载测试异常: {e}")
        return False

def test_etf_download():
    """测试ETF下载"""
    print("\n=== 测试ETF下载 ===")
    try:
        etfs = load_universe('etf')
        if etfs:
            test_etf = etfs[0]  # 使用第一只ETF测试
            print(f"测试ETF: {test_etf['code']} - {test_etf.get('name', 'N/A')}")
            
            # 检查是否已存在
            from batch_download_all import ETF_DIR
            test_file = os.path.join(ETF_DIR, f"{test_etf['code']}.csv")
            
            if os.path.exists(test_file) and os.path.getsize(test_file) > 500:
                print(f"文件已存在，跳过下载")
                return True
            
            print("开始下载...")
            start_time = time.time()
            status, rows = download_etf_tencent(test_etf['code'])
            elapsed = time.time() - start_time
            
            print(f"下载完成: {status}, {rows} 行数据, 耗时 {elapsed:.1f}秒")
            
            if status == 'ok':
                print("✅ ETF下载测试成功")
                return True
            else:
                print(f"❌ ETF下载测试失败: {status}")
                return False
                
    except Exception as e:
        print(f"❌ ETF下载测试异常: {e}")
        return False

def test_data_quality():
    """测试数据质量"""
    print("\n=== 测试数据质量 ===")
    try:
        from batch_download_all import STOCK_DIR, ETF_DIR
        
        # 检查股票数据
        stocks = load_universe('stock')
        if stocks:
            test_stock = stocks[0]
            test_file = os.path.join(STOCK_DIR, f"{test_stock['code']}_daily.csv")
            
            if os.path.exists(test_file):
                import pandas as pd
                df = pd.read_csv(test_file)
                print(f"股票数据: {len(df)} 行")
                if len(df) > 0:
                    print(f"起始日期: {df.iloc[0]['date']}")
                    print(f"结束日期: {df.iloc[-1]['date']}")
                    print(f"数据列: {list(df.columns)}")
                    
                    # 检查数据完整性
                    if 'date' in df.columns and 'close' in df.columns:
                        print("✅ 股票数据结构正确")
                    else:
                        print("❌ 股票数据结构不正确")
        
        # 检查ETF数据
        etfs = load_universe('etf')
        if etfs:
            test_etf = etfs[0]
            test_file = os.path.join(ETF_DIR, f"{test_etf['code']}.csv")
            
            if os.path.exists(test_file):
                import pandas as pd
                df = pd.read_csv(test_file)
                print(f"ETF数据: {len(df)} 行")
                if len(df) > 0:
                    print(f"起始日期: {df.iloc[0]['date']}")
                    print(f"结束日期: {df.iloc[-1]['date']}")
                    print(f"数据列: {list(df.columns)}")
                    
                    # 检查数据完整性
                    if 'date' in df.columns and 'close' in df.columns:
                        print("✅ ETF数据结构正确")
                    else:
                        print("❌ ETF数据结构不正确")
                        
    except Exception as e:
        print(f"❌ 数据质量测试异常: {e}")

def main():
    """主函数"""
    print("开始快速测试下载功能")
    print("=" * 50)
    
    # 测试股票下载
    stock_success = test_stock_download()
    
    # 测试ETF下载
    etf_success = test_etf_download()
    
    # 测试数据质量
    test_data_quality()
    
    # 总结
    print("\n" + "=" * 50)
    print("测试总结:")
    print(f"股票下载: {'✅ 成功' if stock_success else '❌ 失败'}")
    print(f"ETF下载: {'✅ 成功' if etf_success else '❌ 失败'}")
    
    if stock_success and etf_success:
        print("\n🎉 所有测试通过！可以开始正式下载")
        print("\n推荐使用以下命令进行正式下载:")
        print("python batch_download_all.py --type stock --shard 0/4")
        print("python batch_download_all.py --type stock --shard 1/4")
        print("python batch_download_all.py --type stock --shard 2/4")
        print("python batch_download_all.py --type stock --shard 3/4")
        print("python batch_download_all.py --type etf --shard 0/4")
        print("python batch_download_all.py --type etf --shard 1/4")
        print("python batch_download_all.py --type etf --shard 2/4")
        print("python batch_download_all.py --type etf --shard 3/4")
    else:
        print("\n⚠️ 部分测试失败，请检查网络连接和代理设置")

if __name__ == '__main__':
    main()