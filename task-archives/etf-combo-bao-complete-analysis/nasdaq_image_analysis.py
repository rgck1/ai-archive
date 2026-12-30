#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
纳指ETF择时策略新图片调仓记录转录与分析
基于27张新图片重新转录调仓数据
"""

import os
import re
from datetime import datetime, timedelta
from PIL import Image
import pytesseract
import json

def extract_text_from_image(image_path):
    """从图片中提取文本"""
    try:
        # 打开图片
        img = Image.open(image_path)
        
        # 转换为RGB模式
        if img.mode != 'RGB':
            img = img.convert('RGB')
        
        # 使用pytesseract提取文本
        text = pytesseract.image_to_string(img, lang='chi_sim+eng')
        return text
    except Exception as e:
        print(f"处理图片 {image_path} 时出错: {e}")
        return ""

def parse_rebalance_data(text, image_name):
    """从文本中解析调仓数据"""
    events = []
    
    # 提取日期
    date_pattern = r'(\d{4}-\d{2}-\d{2})'
    dates = re.findall(date_pattern, text)
    
    # 查找调仓相关的关键词和模式
    lines = text.split('\n')
    
    for i, line in enumerate(lines):
        # 查找包含买卖信息的行
        if '卖出' in line or '买入' in line or '调仓' in line:
            # 尝试提取ETF代码和价格
            etf_pattern = r'(\d{6})'
            price_pattern = r'(\d+\.\d{3})'
            
            etfs = re.findall(etf_pattern, line)
            prices = re.findall(price_pattern, line)
            
            if etfs and len(etfs) >= 2:  # 至少有买入和卖出两个ETF
                # 假设第一个是卖出，第二个是买入
                sell_code = etfs[0]
                buy_code = etfs[1] if len(etfs) > 1 else etfs[0]
                
                # 对应价格
                sell_price = prices[0] if prices else None
                buy_price = prices[1] if len(prices) > 1 else prices[0] if prices else None
                
                # 根据图片名推断日期
                if image_name.startswith('2024') or image_name.startswith('2025') or image_name.startswith('2026'):
                    try:
                        img_date = re.search(r'(\d{4}-\d{2}-\d{2})', image_name)
                        if img_date:
                            event_date = img_date.group(1)
                        else:
                            # 如果图片名中没有日期，使用找到的第一个日期
                            event_date = dates[0] if dates else "2024-01-01"
                    except:
                        event_date = dates[0] if dates else "2024-01-01"
                else:
                    event_date = dates[0] if dates else "2024-01-01"
                
                events.append((
                    event_date,
                    sell_code,
                    f"ETF{sell_code}",
                    float(sell_price) if sell_price else 0,
                    buy_code,
                    f"ETF{buy_code}",
                    float(buy_price) if buy_price else 0
                ))
    
    return events

def analyze_new_images():
    """分析新图片文件夹"""
    image_folder = r"D:\Documents\xwechat_files\wxid_ay7e5ao1osod22_61e6\temp\RWTemp\2026-12\5cb264f8b2de8ba406802234cbd8889c"
    
    if not os.path.exists(image_folder):
        print(f"图片文件夹不存在: {image_folder}")
        return []
    
    # 获取所有图片文件
    image_files = []
    for filename in os.listdir(image_folder):
        if filename.lower().endswith(('.png', '.jpg', '.jpeg', '.bmp')):
            image_files.append(os.path.join(image_folder, filename))
    
    print(f"找到 {len(image_files)} 张图片")
    
    all_events = []
    
    for image_path in sorted(image_files):
        print(f"处理图片: {os.path.basename(image_path)}")
        
        # 提取文本
        text = extract_text_from_image(image_path)
        
        # 解析调仓数据
        events = parse_rebalance_data(text, os.path.basename(image_path))
        
        if events:
            all_events.extend(events)
            print(f"  从 {os.path.basename(image_path)} 提取到 {len(events)} 条调仓记录")
        else:
            print(f"  {os.path.basename(image_path)} 未提取到有效调仓记录")
    
    return all_events

def main():
    print("=== 纳指ETF择时策略新图片调仓分析 ===")
    
    # 分析新图片
    new_events = analyze_new_images()
    
    if not new_events:
        print("未从新图片中提取到调仓记录")
        return
    
    print(f"\n总共提取到 {len(new_events)} 条调仓记录")
    
    # 去重和排序
    unique_events = []
    seen_dates = set()
    
    for event in sorted(new_events, key=lambda x: x[0]):  # 按日期排序
        if event[0] not in seen_dates:
            unique_events.append(event)
            seen_dates.add(event[0])
    
    print(f"去重后调仓记录: {len(unique_events)} 条")
    
    # 分析调仓逻辑
    actual_swaps = 0
    same_etf_holds = 0
    
    for i in range(1, len(unique_events)):
        sell_code = unique_events[i-1][4]  # 前一次的买入代码
        buy_code = unique_events[i][3]    # 当前次的卖出代码
        
        if sell_code != buy_code:
            actual_swaps += 1
        else:
            same_etf_holds += 1
    
    print(f"实际调仓次数: {actual_swaps}")
    print(f"同一ETF持有: {same_etf_holds}")
    
    # 检查是否有股债切换
    has_bond_etf = any('511' in str(event[3]) or '513' in str(event[3]) for event in unique_events)
    has_stock_etf = any('159' in str(event[3]) or '161' in str(event[3]) for event in unique_events)
    
    print(f"包含债券ETF: {has_bond_etf}")
    print(f"包含股票ETF: {has_stock_etf}")
    
    # 输出结果
    print("\n=== 调仓记录详情 ===")
    for i, event in enumerate(unique_events[:10]):  # 只显示前10条
        print(f"{i+1}. {event[0]}: 卖出{event[1]} ({event[3]}) -> 买入{event[4]} ({event[6]})")
    
    if len(unique_events) > 10:
        print(f"... 还有 {len(unique_events)-10} 条记录")
    
    # 保存结果
    with open("nasdaq_new_events.csv", "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["日期", "卖出代码", "卖出名称", "卖出成交价", "买入代码", "买入名称", "买入成交价"])
        writer.writerows(unique_events)
    
    print(f"\n调仓记录已保存至 nasdaq_new_events.csv")

if __name__ == "__main__":
    import csv
    main()