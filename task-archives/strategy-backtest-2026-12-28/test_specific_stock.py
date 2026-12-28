#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试特定股票的下载
"""
import sys
sys.path.append('.')

from batch_download_all import load_universe, STOCK_DIR, run
import os

# 重新加载股票池
stocks = load_universe('stock')

# 找到605599
target_stock = None
for stock in stocks:
    if stock['code'] == '605599':
        target_stock = stock
        break

print(f"测试股票: {target_stock['code']} - {target_stock['name']}")

# 删除文件
file_path = os.path.join(STOCK_DIR, f'{target_stock["code"]}_daily.csv')
if os.path.exists(file_path):
    os.remove(file_path)
    print(f"已删除文件: {file_path}")

# 检查文件状态
print(f"文件存在: {os.path.exists(file_path)}")
print(f"文件大小: {os.path.getsize(file_path) if os.path.exists(file_path) else 'N/A'}")

# 手动调用下载函数
from batch_download_all import download_stock_tencent
print("开始下载...")
status, rows = download_stock_tencent(target_stock['code'])
print(f"下载结果: {status}, {rows} 行")

# 检查下载后的文件状态
print(f"下载后文件存在: {os.path.exists(file_path)}")
if os.path.exists(file_path):
    print(f"下载后文件大小: {os.path.getsize(file_path)} 字节")

# 模拟批量下载的逻辑
print("\n模拟批量下载逻辑:")
if os.path.exists(file_path) and os.path.getsize(file_path) > 1000:
    print("会跳过：文件存在且大小>1000字节")
else:
    print("不会跳过")

# 现在使用我们自己的run函数来测试
print("\n使用自定义run函数测试:")
# 创建一个只包含605599的列表
custom_items = [target_stock]
print(f"自定义股票列表: {[item['code'] for item in custom_items]}")

# 模拟run函数的逻辑
stats = {'ok': 0, 'skip': 0, 'empty': 0, 'fail': 0}
total_rows = 0
fail_codes = []

for i, item in enumerate(custom_items, 1):
    code = item['code']
    print(f"处理股票 {i}/{len(custom_items)}: {code}")
    
    # 调用下载函数
    status, rows = download_stock_tencent(code)
    print(f"  下载结果: {status}, {rows} 行")
    
    stats[status] = stats.get(status, 0) + 1
    total_rows += rows
    if status == 'fail':
        fail_codes.append(code)

print(f"\n最终统计: {stats}")
print(f"总行数: {total_rows}")
print(f"失败代码: {fail_codes}")