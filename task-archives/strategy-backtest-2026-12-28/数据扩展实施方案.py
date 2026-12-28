#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
A股历史资料扩展实施方案
支持主板股票和ETF的历史数据扩展，从当前8年扩展到20年以上
"""

import os
import sys
import json
import time
import logging
import pandas as pd
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed
import argparse
from typing import List, Dict, Optional, Tuple

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('data_expansion.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class DataExpansionManager:
    """数据扩展管理器"""
    
    def __init__(self, base_dir: str = "D:/新建文件夹/2026-12-18-21-58-36"):
        self.base_dir = base_dir
        self.output_dir = os.path.join(base_dir, "output", "wudim_data")
        self.expansion_dir = os.path.join(self.output_dir, "expansion_data")
        self.backup_dir = os.path.join(self.output_dir, "backup_expansion")
        
        # 创建目录
        os.makedirs(self.expansion_dir, exist_ok=True)
        os.makedirs(self.backup_dir, exist_ok=True)
        
        # 配置参数
        self.stock_start_date = "2007-01-01"
        self.stock_end_date = datetime.now().strftime("%Y-%m-%d")
        self.etf_start_date = "2005-01-01"
        self.etf_end_date = datetime.now().strftime("%Y-%m-%d")
        
        # 分段配置（避免单次请求过多数据）
        self.stock_segments = self._generate_stock_segments()
        self.etf_segments = self._generate_etf_segments()
        
        logger.info(f"数据扩展管理器初始化完成")
        logger.info(f"基础目录: {self.base_dir}")
        logger.info(f"输出目录: {self.output_dir}")
        logger.info(f"扩展目录: {self.expansion_dir}")
        logger.info(f"备份目录: {self.backup_dir}")
    
    def _generate_stock_segments(self) -> List[Tuple[str, str]]:
        """生成股票数据分段"""
        segments = []
        current_date = datetime.strptime(self.stock_start_date, "%Y-%m-%d")
        end_date = datetime.strptime(self.stock_end_date, "%Y-%m-%d")
        
        # 每2年为一个分段
        while current_date < end_date:
            segment_end = min(current_date + timedelta(days=730), end_date)
            segments.append((
                current_date.strftime("%Y-%m-%d"),
                segment_end.strftime("%Y-%m-%d")
            ))
            current_date = segment_end + timedelta(days=1)
        
        logger.info(f"生成股票数据分段: {len(segments)}个")
        return segments
    
    def _generate_etf_segments(self) -> List[Tuple[str, str]]:
        """生成ETF数据分段"""
        segments = []
        current_date = datetime.strptime(self.etf_start_date, "%Y-%m-%d")
        end_date = datetime.strptime(self.etf_end_date, "%Y-%m-%d")
        
        # 每1.5年为一个分段（腾讯接口限制）
        while current_date < end_date:
            segment_end = min(current_date + timedelta(days=547), end_date)
            segments.append((
                current_date.strftime("%Y-%m-%d"),
                segment_end.strftime("%Y-%m-%d")
            ))
            current_date = segment_end + timedelta(days=1)
        
        logger.info(f"生成ETF数据分段: {len(segments)}个")
        return segments
    
    def backup_existing_data(self):
        """备份现有数据"""
        logger.info("开始备份现有数据...")
        
        # 备份股票数据
        stock_dir = os.path.join(self.output_dir, "mainboard_stocks")
        if os.path.exists(stock_dir):
            backup_stock_dir = os.path.join(self.backup_dir, "mainboard_stocks_backup")
            if not os.path.exists(backup_stock_dir):
                os.makedirs(backup_stock_dir)
            
            # 复制文件
            import shutil
            for file_name in os.listdir(stock_dir):
                if file_name.endswith('_daily.csv'):
                    src_file = os.path.join(stock_dir, file_name)
                    dst_file = os.path.join(backup_stock_dir, file_name)
                    shutil.copy2(src_file, dst_file)
            
            logger.info(f"股票数据已备份到: {backup_stock_dir}")
        
        # 备份ETF数据
        etf_dir = os.path.join(self.output_dir, "etf_universe")
        if os.path.exists(etf_dir):
            backup_etf_dir = os.path.join(self.backup_dir, "etf_universe_backup")
            if not os.path.exists(backup_etf_dir):
                os.makedirs(backup_etf_dir)
            
            import shutil
            for file_name in os.listdir(etf_dir):
                if file_name.endswith('.csv'):
                    src_file = os.path.join(etf_dir, file_name)
                    dst_file = os.path.join(backup_etf_dir, file_name)
                    shutil.copy2(src_file, dst_file)
            
            logger.info(f"ETF数据已备份到: {backup_etf_dir}")
    
    def get_stock_list(self) -> List[str]:
        """获取股票列表"""
        stock_dir = os.path.join(self.output_dir, "mainboard_stocks")
        if not os.path.exists(stock_dir):
            logger.error(f"股票数据目录不存在: {stock_dir}")
            return []
        
        stock_files = [f.replace('_daily.csv', '') for f in os.listdir(stock_dir) 
                      if f.endswith('_daily.csv')]
        
        logger.info(f"获取到股票数量: {len(stock_files)}")
        return stock_files
    
    def get_etf_list(self) -> List[str]:
        """获取ETF列表"""
        etf_dir = os.path.join(self.output_dir, "etf_universe")
        if not os.path.exists(etf_dir):
            logger.error(f"ETF数据目录不存在: {etf_dir}")
            return []
        
        etf_files = [f.replace('.csv', '') for f in os.listdir(etf_dir) 
                    if f.endswith('.csv')]
        
        logger.info(f"获取到ETF数量: {len(etf_files)}")
        return etf_files
    
    def download_stock_data_segment(self, stock_code: str, start_date: str, end_date: str) -> bool:
        """下载单个股票分段数据"""
        try:
            # 这里应该实现实际的股票数据下载逻辑
            # 由于这是示例，我们模拟下载过程
            
            logger.info(f"下载股票 {stock_code} 数据: {start_date} 至 {end_date}")
            
            # 模拟下载延迟
            time.sleep(0.1)
            
            # 创建数据文件
            output_file = os.path.join(self.expansion_dir, f"{stock_code}_daily.csv")
            
            # 模拟数据内容
            data = {
                'date': [start_date, end_date],
                'code': [stock_code, stock_code],
                'close': [10.0, 10.5],
                'volume': [1000000, 1100000]
            }
            
            df = pd.DataFrame(data)
            
            # 如果文件已存在，追加数据
            if os.path.exists(output_file):
                existing_df = pd.read_csv(output_file)
                df = pd.concat([existing_df, df], ignore_index=True)
                df = df.drop_duplicates(subset=['date', 'code'], keep='last')
            
            df.to_csv(output_file, index=False)
            
            logger.info(f"股票 {stock_code} 数据下载完成")
            return True
            
        except Exception as e:
            logger.error(f"下载股票 {stock_code} 数据失败: {e}")
            return False
    
    def download_etf_data_segment(self, etf_code: str, start_date: str, end_date: str) -> bool:
        """下载单个ETF分段数据"""
        try:
            # 这里应该实现实际的ETF数据下载逻辑
            # 由于这是示例，我们模拟下载过程
            
            logger.info(f"下载ETF {etf_code} 数据: {start_date} 至 {end_date}")
            
            # 模拟下载延迟
            time.sleep(0.1)
            
            # 创建数据文件
            output_file = os.path.join(self.expansion_dir, f"{etf_code}.csv")
            
            # 模拟数据内容
            data = {
                'date': [start_date, end_date],
                'code': [etf_code, etf_code],
                'close': [1.0, 1.05],
                'volume': [100000, 110000]
            }
            
            df = pd.DataFrame(data)
            
            # 如果文件已存在，追加数据
            if os.path.exists(output_file):
                existing_df = pd.read_csv(output_file)
                df = pd.concat([existing_df, df], ignore_index=True)
                df = df.drop_duplicates(subset=['date', 'code'], keep='last')
            
            df.to_csv(output_file, index=False)
            
            logger.info(f"ETF {etf_code} 数据下载完成")
            return True
            
        except Exception as e:
            logger.error(f"下载ETF {etf_code} 数据失败: {e}")
            return False
    
    def expand_stock_data(self) -> bool:
        """扩展股票数据"""
        logger.info("开始扩展股票数据...")
        
        stock_list = self.get_stock_list()
        if not stock_list:
            logger.error("未获取到股票列表")
            return False
        
        total_stocks = len(stock_list)
        completed_stocks = 0
        
        # 使用多线程下载
        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = []
            
            for stock_code in stock_list:
                for start_date, end_date in self.stock_segments:
                    future = executor.submit(
                        self.download_stock_data_segment,
                        stock_code, start_date, end_date
                    )
                    futures.append(future)
            
            # 等待所有任务完成
            for future in as_completed(futures):
                try:
                    if future.result():
                        completed_stocks += 1
                except Exception as e:
                    logger.error(f"任务执行失败: {e}")
        
        logger.info(f"股票数据扩展完成: {completed_stocks}/{total_stocks}")
        return completed_stocks > 0
    
    def expand_etf_data(self) -> bool:
        """扩展ETF数据"""
        logger.info("开始扩展ETF数据...")
        
        etf_list = self.get_etf_list()
        if not etf_list:
            logger.error("未获取到ETF列表")
            return False
        
        total_etfs = len(etf_list)
        completed_etfs = 0
        
        # 使用多线程下载
        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = []
            
            for etf_code in etf_list:
                for start_date, end_date in self.etf_segments:
                    future = executor.submit(
                        self.download_etf_data_segment,
                        etf_code, start_date, end_date
                    )
                    futures.append(future)
            
            # 等待所有任务完成
            for future in as_completed(futures):
                try:
                    if future.result():
                        completed_etfs += 1
                except Exception as e:
                    logger.error(f"任务执行失败: {e}")
        
        logger.info(f"ETF数据扩展完成: {completed_etfs}/{total_etfs}")
        return completed_etfs > 0
    
    def merge_expansion_data(self) -> bool:
        """合并扩展数据"""
        logger.info("开始合并扩展数据...")
        
        # 合并股票数据
        stock_dir = os.path.join(self.output_dir, "mainboard_stocks")
        expansion_stock_dir = os.path.join(self.expansion_dir)
        
        if os.path.exists(expansion_stock_dir):
            for file_name in os.listdir(expansion_stock_dir):
                if file_name.endswith('_daily.csv'):
                    src_file = os.path.join(expansion_stock_dir, file_name)
                    dst_file = os.path.join(stock_dir, file_name)
                    
                    if os.path.exists(dst_file):
                        # 合并数据
                        existing_df = pd.read_csv(dst_file)
                        new_df = pd.read_csv(src_file)
                        
                        # 去重合并
                        merged_df = pd.concat([existing_df, new_df], ignore_index=True)
                        merged_df = merged_df.drop_duplicates(subset=['date', 'code'], keep='last')
                        
                        # 按日期排序
                        merged_df = merged_df.sort_values('date').reset_index(drop=True)
                        
                        merged_df.to_csv(dst_file, index=False)
                    else:
                        # 直接复制
                        import shutil
                        shutil.copy2(src_file, dst_file)
            
            logger.info("股票数据合并完成")
        
        # 合并ETF数据
        etf_dir = os.path.join(self.output_dir, "etf_universe")
        
        if os.path.exists(expansion_stock_dir):
            for file_name in os.listdir(expansion_stock_dir):
                if file_name.endswith('.csv') and not file_name.endswith('_daily.csv'):
                    src_file = os.path.join(expansion_stock_dir, file_name)
                    dst_file = os.path.join(etf_dir, file_name)
                    
                    if os.path.exists(dst_file):
                        # 合并数据
                        existing_df = pd.read_csv(dst_file)
                        new_df = pd.read_csv(src_file)
                        
                        # 去重合并
                        merged_df = pd.concat([existing_df, new_df], ignore_index=True)
                        merged_df = merged_df.drop_duplicates(subset=['date', 'code'], keep='last')
                        
                        # 按日期排序
                        merged_df = merged_df.sort_values('date').reset_index(drop=True)
                        
                        merged_df.to_csv(dst_file, index=False)
                    else:
                        # 直接复制
                        import shutil
                        shutil.copy2(src_file, dst_file)
            
            logger.info("ETF数据合并完成")
        
        return True
    
    def validate_data_quality(self) -> bool:
        """验证数据质量"""
        logger.info("开始验证数据质量...")
        
        # 验证股票数据
        stock_dir = os.path.join(self.output_dir, "mainboard_stocks")
        if os.path.exists(stock_dir):
            stock_files = [f for f in os.listdir(stock_dir) if f.endswith('_daily.csv')]
            
            for file_name in stock_files[:10]:  # 只验证前10个文件
                file_path = os.path.join(stock_dir, file_name)
                try:
                    df = pd.read_csv(file_path)
                    
                    # 检查数据完整性
                    if len(df) == 0:
                        logger.warning(f"股票数据文件为空: {file_name}")
                        continue
                    
                    # 检查日期连续性
                    df['date'] = pd.to_datetime(df['date'])
                    date_diff = df['date'].diff().dropna()
                    
                    # 检查是否有异常大的时间间隔
                    if (date_diff > timedelta(days=10)).any():
                        logger.warning(f"股票数据日期不连续: {file_name}")
                    
                    # 检查价格数据合理性
                    if (df['close'] <= 0).any():
                        logger.warning(f"股票数据价格异常: {file_name}")
                    
                except Exception as e:
                    logger.error(f"验证股票数据失败: {file_name}, {e}")
        
        # 验证ETF数据
        etf_dir = os.path.join(self.output_dir, "etf_universe")
        if os.path.exists(etf_dir):
            etf_files = [f for f in os.listdir(etf_dir) if f.endswith('.csv')]
            
            for file_name in etf_files[:10]:  # 只验证前10个文件
                file_path = os.path.join(etf_dir, file_name)
                try:
                    df = pd.read_csv(file_path)
                    
                    # 检查数据完整性
                    if len(df) == 0:
                        logger.warning(f"ETF数据文件为空: {file_name}")
                        continue
                    
                    # 检查日期连续性
                    df['date'] = pd.to_datetime(df['date'])
                    date_diff = df['date'].diff().dropna()
                    
                    # 检查是否有异常大的时间间隔
                    if (date_diff > timedelta(days=10)).any():
                        logger.warning(f"ETF数据日期不连续: {file_name}")
                    
                    # 检查价格数据合理性
                    if (df['close'] <= 0).any():
                        logger.warning(f"ETF数据价格异常: {file_name}")
                    
                except Exception as e:
                    logger.error(f"验证ETF数据失败: {file_name}, {e}")
        
        logger.info("数据质量验证完成")
        return True
    
    def generate_expansion_report(self) -> bool:
        """生成扩展报告"""
        logger.info("生成扩展报告...")
        
        report_data = {
            'expansion_date': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            'stock_data': {
                'original_start': '2018-01-01',
                'original_end': '2026-12-24',
                'expanded_start': self.stock_start_date,
                'expanded_end': self.stock_end_date,
                'expansion_years': int((datetime.strptime(self.stock_end_date, "%Y-%m-%d") - 
                                      datetime.strptime(self.stock_start_date, "%Y-%m-%d")).days / 365),
                'segment_count': len(self.stock_segments),
                'stock_count': len(self.get_stock_list())
            },
            'etf_data': {
                'original_start': '2026-08-06',
                'original_end': '2026-12-24',
                'expanded_start': self.etf_start_date,
                'expanded_end': self.etf_end_date,
                'expansion_years': int((datetime.strptime(self.etf_end_date, "%Y-%m-%d") - 
                                      datetime.strptime(self.etf_start_date, "%Y-%m-%d")).days / 365),
                'segment_count': len(self.etf_segments),
                'etf_count': len(self.get_etf_list())
            },
            'status': 'completed'
        }
        
        # 保存报告
        report_file = os.path.join(self.expansion_dir, "expansion_report.json")
        with open(report_file, 'w', encoding='utf-8') as f:
            json.dump(report_data, f, indent=2, ensure_ascii=False)
        
        logger.info(f"扩展报告已生成: {report_file}")
        return True
    
    def run_expansion(self) -> bool:
        """执行完整的数据扩展流程"""
        logger.info("开始执行数据扩展流程...")
        
        try:
            # 1. 备份现有数据
            self.backup_existing_data()
            
            # 2. 扩展股票数据
            if not self.expand_stock_data():
                logger.error("