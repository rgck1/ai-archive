#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
调试下载功能
"""
import sys
sys.path.append('.')

from batch_download_all import load_universe, download_stock_tencent, STOCK_DIR
import os

# 重新加载股票池
stocks = load_universe('stock')

# 找到605507
target_stock = None
for stock in stocks:
    if stock['code'] == '605507':
        target_stock = stock
        break

print(f"调试信息:")
print(f"股票: {target_stock}")
print(f"股票代码: {target_stock['code']}")

# 检查文件
file_path = os.path.join(STOCK_DIR, f'{target_stock["code"]}_daily.csv')
print(f"文件路径: {file_path}")
print(f"文件存在: {os.path.exists(file_path)}")
print(f"文件大小: {os.path.getsize(file_path) if os.path.exists(file_path) else 'N/A'}")

# 模拟批量下载的逻辑
print(f"\n模拟批量下载逻辑:")
if os.path.exists(file_path) and os.path.getsize(file_path) > 1000:
    print("会跳过：文件存在且大小>1000字节")
    status = 'skip'
else:
    print("不会跳过，会尝试下载")
    # 手动调用下载函数
    print("开始下载...")
    status, rows = download_stock_tencent(target_stock['code'])
    print(f"下载结果: {status}, {rows} 行")

print(f"\n最终状态: {status}")

# 检查下载后的文件状态
if os.path.exists(file_path):
    print(f"下载后文件大小: {os.path.getsize(file_path)} 字节")
    print(f"下载后文件存在: {os.path.exists(file_path)}")
else:
    print("下载后文件不存在")