#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
简单测试下载功能
"""
import sys
sys.path.append('.')

from batch_download_all import load_universe, STOCK_DIR
import os

# 重新加载股票池
stocks = load_universe('stock')

# 找到605507
target_stock = None
for stock in stocks:
    if stock['code'] == '605507':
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
print(f"下载后文件大小: {os.path.getsize(file_path) if os.path.exists(file_path) else 'N/A'}")

# 再次检查
print("再次检查文件状态:")
print(f"文件存在: {os.path.exists(file_path)}")
print(f"文件大小: {os.path.getsize(file_path) if os.path.exists(file_path) else 'N/A'}")

# 模拟批量下载的逻辑
print("\n模拟批量下载逻辑:")
if os.path.exists(file_path) and os.path.getsize(file_path) > 1000:
    print("会跳过：文件存在且大小>1000字节")
    status = 'skip'
else:
    print("不会跳过")
    status = 'download'

print(f"最终状态: {status}")