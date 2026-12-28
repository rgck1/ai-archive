#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
实用数据获取脚本 - 基于GitHub最佳实践
使用Baostock替代AkShare，解决接口频繁变更问题
"""

import os
import sys
import time
import json
import pandas as pd
from datetime import datetime, timedelta
from typing import List, Dict, Optional
import logging

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('practical_data_fetch.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class PracticalDataFetcher:
    """实用数据获取器"""
    
    def __init__(self):
        self.data_dir = os.path.join(os.path.dirname(__file__), 'output', 'wudim_data', 'practical_data')
        os.makedirs(self.data_dir, exist_ok=True)
        
        # 核心股票列表（手动选择，避免依赖可能失效的接口）
        self.core_stocks = [
            # 金融板块
            '600000', '600036', '600016', '600028', '600030',  # 银行
            '600011', '600029', '600031',                     # 券商
            '600019', '600050',                               # 保险
            
            # 消费板块
            '600519', '000858', '000568',                     # 白酒
            '000895', '002304', '002714',                     # 家电
            '600887', '600958', '002352',                     # 食品
            
            # 科技板块
            '000002', '002415', '002594',                     # 房地产
            '002230', '002456', '002475',                     # 电气设备
            '300750', '002460', '002371',                     # 电子
            
            # 医药板块
            '000858', '002007', '002399',                     # 医药
            '002821', '002841', '002847',                     # 生物医药
            
            # 能源板块
            '600028', '600011', '600039',                     # 石油
            '000895', '002236', '002714',                     # 电力
            
            # 制造业
            '000001', '002594', '002415',                     # 汽车
            '002594', '002460', '002371',                     # 新能源
            
            # 其他重要股票
            '600036', '600016', '600028', '600030', '600019',
            '600050', '600011', '600029', '600031', '600000'
        ]
        
        # 去重
        self.core_stocks = list(set(self.core_stocks))
        
        # 主要指数
        self.main_indices = {
            '000001': '上证指数',
            '000300': '沪深300',
            '000905': '中证500',
            '000852': '中证1000',
            '399006': '创业板指'
        }
        
        logger.info(f"实用数据获取器初始化完成，核心股票 {len(self.core_stocks)} 只，指数 {len(self.main_indices)} 个")
    
    def fetch_stock_data(self, stock_code: str, start_date: str = "2020-01-01", end_date: str = None) -> Optional[pd.DataFrame]:
        """获取单只股票数据"""
        if end_date is None:
            end_date = datetime.now().strftime('%Y-%m-%d')
        
        logger.info(f"正在获取 {stock_code} 数据 ({start_date} 至 {end_date})")
        
        try:
            import baostock as bs
            
            bs.login()
            
            # 转换股票代码格式
            if stock_code.startswith('6'):
                tdx_code = f"sh.{stock_code}"
            else:
                tdx_code = f"sz.{stock_code}"
            
            # 获取前复权数据
            rs = bs.query_history_k_data_plus(
                tdx_code,
                "date,code,open,high,low,close,volume,amount,turn,pctChg,peTTM,pbMRQ,psTTM,pcfNcfTTM",
                start_date=start_date,
                end_date=end_date,
                frequency="d",
                adjustflag="2"  # 2=前复权
            )
            
            data_list = []
            while rs.error_code == '0' and rs.next():
                data_list.append(rs.get_row_data())
            
            df = pd.DataFrame(data_list, columns=rs.fields)
            bs.logout()
            
            if len(df) == 0:
                logger.warning(f"{stock_code} 无数据")
                return None
            
            # 数据类型转换
            numeric_cols = ['open', 'high', 'low', 'close', 'volume', 'amount', 'turn', 'pctChg']
            for col in numeric_cols:
                if col in df.columns:
                    df[col] = pd.to_numeric(df[col], errors='coerce')
            
            # 日期处理
            if 'date' in df.columns:
                df['date'] = pd.to_datetime(df['date'])
            
            # 排序
            df = df.sort_values('date').reset_index(drop=True)
            
            logger.info(f"✓ {stock_code}: {len(df)} 行数据")
            return df
            
        except Exception as e:
            logger.error(f"✗ {stock_code}: {e}")
            return None
    
    def fetch_index_data(self, index_code: str, start_date: str = "2020-01-01", end_date: str = None) -> Optional[pd.DataFrame]:
        """获取指数数据"""
        if end_date is None:
            end_date = datetime.now().strftime('%Y-%m-%d')
        
        logger.info(f"正在获取指数 {index_code} ({start_date} 至 {end_date})")
        
        try:
            import baostock as bs
            
            bs.login()
            
            # 转换指数代码格式
            if index_code in ['000001', '000300', '000905', '000852']:
                tdx_code = f"sh.{index_code}"
            else:
                tdx_code = f"sz.{index_code}"
            
            rs = bs.query_history_k_data_plus(
                tdx_code,
                "date,code,open,high,low,close,volume,amount,turn,pctChg",
                start_date=start_date,
                end_date=end_date,
                frequency="d",
                adjustflag="3"  # 3=不复权
            )
            
            data_list = []
            while rs.error_code == '0' and rs.next():
                data_list.append(rs.get_row_data())
            
            df = pd.DataFrame(data_list, columns=rs.fields)
            bs.logout()
            
            if len(df) == 0:
                logger.warning(f"指数 {index_code} 无数据")
                return None
            
            # 数据类型转换
            numeric_cols = ['open', 'high', 'low', 'close', 'volume', 'amount', 'turn', 'pctChg']
            for col in numeric_cols:
                if col in df.columns:
                    df[col] = pd.to_numeric(df[col], errors='coerce')
            
            # 日期处理
            if 'date' in df.columns:
                df['date'] = pd.to_datetime(df['date'])
            
            # 排序
            df = df.sort_values('date').reset_index(drop=True)
            
            logger.info(f"✓ 指数 {index_code}: {len(df)} 行数据")
            return df
            
        except Exception as e:
            logger.error(f"✗ 指数 {index_code}: {e}")
            return None
    
    def batch_fetch_core_stocks(self, start_date: str = "2020-01-01", delay: float = 0.5) -> Dict:
        """批量获取核心股票数据"""
        logger.info(f"开始批量获取 {len(self.core_stocks)} 只核心股票数据")
        
        results = {}
        failed_stocks = []
        
        for i, stock_code in enumerate(self.core_stocks):
            try:
                df = self.fetch_stock_data(stock_code, start_date)
                if df is not None and len(df) > 0:
                    results[stock_code] = df
                    # 保存单只股票数据
                    filename = f'{stock_code}_daily.csv'
                    filepath = os.path.join(self.data_dir, filename)
                    df.to_csv(filepath, index=False, encoding='utf-8-sig')
                else:
                    failed_stocks.append(stock_code)
            except Exception as e:
                failed_stocks.append(stock_code)
                logger.error(f"✗ {stock_code}: {e}")
            
            # 请求间隔
            if i < len(self.core_stocks) - 1:  # 最后一个不需要等待
                time.sleep(delay)
        
        logger.info(f"批量获取完成: 成功 {len(results)} 只, 失败 {len(failed_stocks)} 只")
        
        return {
            'results': results,
            'failed': failed_stocks,
            'summary': {
                'total': len(self.core_stocks),
                'success': len(results),
                'failed': len(failed_stocks)
            }
        }
    
    def fetch_all_indices(self, start_date: str = "2020-01-01") -> Dict:
        """获取所有主要指数数据"""
        logger.info(f"开始获取 {len(self.main_indices)} 个主要指数数据")
        
        results = {}
        
        for index_code, index_name in self.main_indices.items():
            try:
                df = self.fetch_index_data(index_code, start_date)
                if df is not None and len(df) > 0:
                    results[index_code] = df
                    # 保存指数数据
                    filename = f'{index_code}_index.csv'
                    filepath = os.path.join(self.data_dir, filename)
                    df.to_csv(filepath, index=False, encoding='utf-8-sig')
                    logger.info(f"✓ {index_name} ({index_code}): {len(df)} 行")
                else:
                    logger.warning(f"⚠ {index_name} ({index_code}): 无数据")
            except Exception as e:
                logger.error(f"✗ {index_name} ({index_code}): {e}")
        
        return results
    
    def generate_summary_report(self, stock_results: Dict, index_results: Dict) -> str:
        """生成汇总报告"""
        report = {
            'timestamp': datetime.now().isoformat(),
            'core_stocks': {
                'total': len(self.core_stocks),
                'success': len(stock_results['results']),
                'failed': len(stock_results['failed']),
                'failed_codes': stock_results['failed']
            },
            'indices': {
                'total': len(self.main_indices),
                'success': len(index_results),
                'failed': len(self.main_indices) - len(index_results),
                'failed_codes': [code for code in self.main_indices.keys() if code not in index_results]
            },
            'data_coverage': {
                'start_date': '2020-01-01',
                'end_date': datetime.now().strftime('%Y-%m-%d'),
                'total_files': len(stock_results['results']) + len(index_results)
            }
        }
        
        # 保存报告
        report_path = os.path.join(self.data_dir, 'data_summary_report.json')
        with open(report_path, 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2, default=str)
        
        logger.info(f"汇总报告已保存到: {report_path}")
        return report_path
    
    def create_data_manifest(self) -> str:
        """创建数据清单文件"""
        manifest = {
            'created_at': datetime.now().isoformat(),
            'data_sources': ['Baostock'],
            'core_stocks_count': len(self.core_stocks),
            'indices_count': len(self.main_indices),
            'file_structure': {
                'data_dir': self.data_dir,
                'stock_files': '格式: {代码}_daily.csv',
                'index_files': '格式: {代码}_index.csv'
            },
            'data_fields': {
                'stock_daily': ['date', 'code', 'open', 'high', 'low', 'close', 'volume', 'amount', 'turn', 'pctChg', 'peTTM', 'pbMRQ', 'psTTM', 'pcfNcfTTM'],
                'index_daily': ['date', 'code', 'open', 'high', 'low', 'close', 'volume', 'amount', 'turn', 'pctChg']
            },
            'notes': [
                '数据来源：Baostock（稳定免费，替代AkShare）',
                '复权方式：前复权（adjustflag=2）',
                '时间范围：2020-01-01 至当前日期',
                '更新频率：可定期运行脚本更新',
                'GitHub备份：不上传具体数据文件，仅备份脚本和报告'
            ]
        }
        
        manifest_path = os.path.join(self.data_dir, 'data_manifest.json')
        with open(manifest_path, 'w', encoding='utf-8') as f:
            json.dump(manifest, f, ensure_ascii=False, indent=2, default=str)
        
        logger.info(f"数据清单已保存到: {manifest_path}")
        return manifest_path

def main():
    """主函数"""
    fetcher = PracticalDataFetcher()
    
    # 获取所有指数数据
    logger.info("=== 获取主要指数数据 ===")
    index_results = fetcher.fetch_all_indices()
    
    # 批量获取核心股票数据
    logger.info("=== 批量获取核心股票数据 ===")
    stock_results = fetcher.batch_fetch_core_stocks()
    
    # 生成汇总报告
    logger.info("=== 生成汇总报告 ===")
    report_path = fetcher.generate_summary_report(stock_results, index_results)
    
    # 创建数据清单
    logger.info("=== 创建数据清单 ===")
    manifest_path = fetcher.create_data_manifest()
    
    # 输出结果摘要
    print("\n" + "="*50)
    print("数据获取完成！")
    print("="*50)
    print(f"核心股票: {stock_results['summary']['success']}/{stock_results['summary']['total']} 成功")
    print(f"主要指数: {len(index_results)}/{len(fetcher.main_indices)} 成功")
    print(f"数据文件: {stock_results['summary']['success'] + len(index_results)} 个")
    print(f"汇总报告: {report_path}")
    print(f"数据清单: {manifest_path}")
    print("="*50)

if __name__ == "__main__":
    main()