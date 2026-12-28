#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
改进版数据获取器 - 基于GitHub最佳实践
使用Baostock替代AkShare，解决接口频繁变更问题
支持多种数据源：Baostock（主）、Tushare Pro（备）、pytdx（实时）
"""

import os
import sys
import time
import json
import pandas as pd
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Union
import logging

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('improved_data_fetch.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class ImprovedDataFetcher:
    """改进版数据获取器"""
    
    def __init__(self):
        self.data_dir = os.path.join(os.path.dirname(__file__), 'output', 'wudim_data', 'improved_data')
        os.makedirs(self.data_dir, exist_ok=True)
        
        # 数据源配置
        self.sources = {
            'baostock': {
                'enabled': True,
                'priority': 1,
                'description': '免费、稳定、无需注册，适合历史数据'
            },
            'tushare': {
                'enabled': False,  # 需要积分，暂时关闭
                'priority': 2,
                'description': '数据规范，需要积分'
            },
            'pytdx': {
                'enabled': True,
                'priority': 3,
                'description': '通达信接口，支持实时行情'
            }
        }
        
        # 服务器配置
        self.tdx_servers = [
            ('119.147.212.81', 7709),
            ('218.108.98.244', 7709),
            ('123.125.108.14', 7709),
            ('180.153.18.176', 7721)
        ]
        
        logger.info("改进版数据获取器初始化完成")
    
    def get_stock_list(self) -> pd.DataFrame:
        """获取A股股票列表"""
        logger.info("正在获取A股股票列表...")
        
        try:
            # 使用Baostock获取股票列表
            import baostock as bs
            
            bs.login()
            logger.info("Baostock登录成功")
            
            # 尝试获取今天的股票列表
            today = pd.Timestamp.now().strftime('%Y-%m-%d')
            stock_list = bs.query_all_stock(day=today).get_data()
            
            # 如果今天没有数据，尝试昨天
            if len(stock_list) == 0:
                yesterday = (pd.Timestamp.now() - pd.Timedelta(days=1)).strftime('%Y-%m-%d')
                logger.info(f"今天无数据，尝试获取昨天({yesterday})的股票列表")
                stock_list = bs.query_all_stock(day=yesterday).get_data()
            
            logger.info(f"查询结果: {len(stock_list)} 行")
            
            if stock_list is not None and len(stock_list) > 0:
                logger.info(f"成功获取 {len(stock_list)} 只股票")
                bs.logout()
                return stock_list
            else:
                logger.warning("股票列表为空")
                bs.logout()
                return pd.DataFrame()
            
        except Exception as e:
            logger.error(f"获取股票列表失败: {e}")
            return pd.DataFrame()
    
    def fetch_stock_daily_data(self, 
                             stock_code: str, 
                             start_date: str = "2010-01-01", 
                             end_date: str = None,
                             source: str = 'baostock') -> Optional[pd.DataFrame]:
        """
        获取股票日线数据
        
        Args:
            stock_code: 股票代码（如：600000）
            start_date: 开始日期（格式：YYYY-MM-DD）
            end_date: 结束日期（格式：YYYY-MM-DD）
            source: 数据源（baostock/tushare/pytdx）
        
        Returns:
            DataFrame包含股票日线数据
        """
        if end_date is None:
            end_date = datetime.now().strftime('%Y-%m-%d')
        
        logger.info(f"正在获取 {stock_code} 日线数据 ({start_date} 至 {end_date})")
        
        try:
            if source == 'baostock':
                return self._fetch_with_baostock(stock_code, start_date, end_date)
            elif source == 'tushare':
                return self._fetch_with_tushare(stock_code, start_date, end_date)
            elif source == 'pytdx':
                return self._fetch_with_pytdx(stock_code, start_date, end_date)
            else:
                logger.error(f"不支持的数据源: {source}")
                return None
                
        except Exception as e:
            logger.error(f"获取 {stock_code} 数据失败: {e}")
            return None
    
    def _fetch_with_baostock(self, stock_code: str, start_date: str, end_date: str) -> Optional[pd.DataFrame]:
        """使用Baostock获取数据"""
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
            
            # 数据类型转换
            numeric_cols = ['open', 'high', 'low', 'close', 'volume', 'amount', 'turn', 'pctChg']
            for col in numeric_cols:
                if col in df.columns:
                    df[col] = pd.to_numeric(df[col], errors='coerce')
            
            # 日期处理
            if 'date' in df.columns:
                df['date'] = pd.to_datetime(df['date'])
            
            logger.info(f"Baostock成功获取 {len(df)} 行数据")
            return df
            
        except Exception as e:
            logger.error(f"Baostock获取数据失败: {e}")
            return None
    
    def _fetch_with_tushare(self, stock_code: str, start_date: str, end_date: str) -> Optional[pd.DataFrame]:
        """使用Tushare获取数据"""
        try:
            import tushare as ts
            
            # 需要设置token
            token = os.environ.get('TUSHARE_TOKEN')
            if not token:
                logger.error("Tushare token未设置")
                return None
            
            pro = ts.pro_api(token)
            
            # 转换股票代码格式
            tushare_code = f"{stock_code}.SH" if stock_code.startswith('6') else f"{stock_code}.SZ"
            
            df = pro.daily(
                ts_code=tushare_code,
                start_date=start_date.replace('-', ''),
                end_date=end_date.replace('-', '')
            )
            
            logger.info(f"Tushare成功获取 {len(df)} 行数据")
            return df
            
        except Exception as e:
            logger.error(f"Tushare获取数据失败: {e}")
            return None
    
    def _fetch_with_pytdx(self, stock_code: str, start_date: str, end_date: str) -> Optional[pd.DataFrame]:
        """使用pytdx获取数据"""
        try:
            from pytdx.hq import TdxHq_API
            
            # 确定市场代码
            market_code = 1 if stock_code.startswith('6') else 0
            
            # 连接服务器
            api = TdxHq_API(auto_retry=True, raise_exception=False)
            connected = False
            
            for ip, port in self.tdx_servers:
                if api.connect(ip, port):
                    connected = True
                    logger.info(f"成功连接到 {ip}:{port}")
                    break
            
            if not connected:
                logger.error("无法连接到任何通达信服务器")
                return None
            
            # 计算需要获取的数据条数
            start_date_obj = datetime.strptime(start_date, '%Y-%m-%d')
            end_date_obj = datetime.strptime(end_date, '%Y-%m-%d')
            days = (end_date_obj - start_date_obj).days + 1
            
            # 获取数据
            data = api.get_security_bars(9, market_code, stock_code, 0, min(days, 1000))
            
            api.disconnect()
            
            if data:
                # 转换为DataFrame
                df = pd.DataFrame(data, columns=[
                    'date', 'open', 'high', 'low', 'close', 'volume', 'amount', 'unknown'
                ])
                
                # 日期处理
                df['date'] = pd.to_datetime(df['date'], format='%Y%m%d')
                
                # 过滤日期范围
                df = df[(df['date'] >= start_date) & (df['date'] <= end_date)]
                
                logger.info(f"pytdx成功获取 {len(df)} 行数据")
                return df
            else:
                logger.warning("pytdx未获取到数据")
                return None
                
        except Exception as e:
            logger.error(f"pytdx获取数据失败: {e}")
            return None
    
    def fetch_financial_data(self, stock_code: str, year: int, quarter: int) -> Optional[pd.DataFrame]:
        """获取财务数据"""
        logger.info(f"正在获取 {stock_code} {year}年{quarter}季度财务数据")
        
        try:
            import baostock as bs
            
            bs.login()
            
            # 获取利润表数据
            rs = bs.query_profit_data(code=stock_code, year=year, quarter=quarter)
            profit_df = rs.get_data()
            
            # 获取资产负债表数据
            rs = bs.query_balance_data(code=stock_code, year=year, quarter=quarter)
            balance_df = rs.get_data()
            
            # 获取现金流量表数据
            rs = bs.query_cash_flow_data(code=stock_code, year=year, quarter=quarter)
            cash_df = rs.get_data()
            
            bs.logout()
            
            logger.info(f"成功获取财务数据: 利润表{len(profit_df)}行, 资产负债表{len(balance_df)}行, 现金流量表{len(cash_df)}行")
            return {
                'profit': profit_df,
                'balance': balance_df,
                'cash_flow': cash_df
            }
            
        except Exception as e:
            logger.error(f"获取财务数据失败: {e}")
            return None
    
    def fetch_index_data(self, index_code: str, start_date: str = "2010-01-01", end_date: str = None) -> Optional[pd.DataFrame]:
        """获取指数数据"""
        if end_date is None:
            end_date = datetime.now().strftime('%Y-%m-%d')
        
        logger.info(f"正在获取指数 {index_code} 数据 ({start_date} 至 {end_date})")
        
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
            
            # 数据类型转换
            numeric_cols = ['open', 'high', 'low', 'close', 'volume', 'amount', 'turn', 'pctChg']
            for col in numeric_cols:
                if col in df.columns:
                    df[col] = pd.to_numeric(df[col], errors='coerce')
            
            # 日期处理
            if 'date' in df.columns:
                df['date'] = pd.to_datetime(df['date'])
            
            logger.info(f"成功获取指数 {index_code} {len(df)} 行数据")
            return df
            
        except Exception as e:
            logger.error(f"获取指数数据失败: {e}")
            return None
    
    def batch_fetch_stocks(self, 
                          stock_codes: List[str], 
                          start_date: str = "2020-01-01",
                          end_date: str = None,
                          batch_size: int = 50,
                          delay: float = 0.5) -> Dict[str, pd.DataFrame]:
        """
        批量获取股票数据
        
        Args:
            stock_codes: 股票代码列表
            start_date: 开始日期
            end_date: 结束日期
            batch_size: 批次大小
            delay: 请求间隔（秒）
        
        Returns:
            字典：{股票代码: DataFrame}
        """
        if end_date is None:
            end_date = datetime.now().strftime('%Y-%m-%d')
        
        results = {}
        failed_stocks = []
        
        logger.info(f"开始批量获取 {len(stock_codes)} 只股票数据")
        
        # 分批处理
        for i in range(0, len(stock_codes), batch_size):
            batch = stock_codes[i:i + batch_size]
            logger.info(f"处理批次 {i//batch_size + 1}: {batch}")
            
            for stock_code in batch:
                try:
                    df = self.fetch_stock_daily_data(stock_code, start_date, end_date)
                    if df is not None and len(df) > 0:
                        results[stock_code] = df
                        logger.info(f"✓ {stock_code}: {len(df)} 行")
                    else:
                        failed_stocks.append(stock_code)
                        logger.warning(f"⚠ {stock_code}: 数据为空")
                except Exception as e:
                    failed_stocks.append(stock_code)
                    logger.error(f"✗ {stock_code}: {e}")
                
                # 请求间隔
                time.sleep(delay)
        
        logger.info(f"批量获取完成: 成功 {len(results)} 只, 失败 {len(failed_stocks)} 只")
        
        return {
            'results': results,
            'failed': failed_stocks,
            'summary': {
                'total': len(stock_codes),
                'success': len(results),
                'failed': len(failed_stocks)
            }
        }
    
    def save_data(self, df: pd.DataFrame, filename: str) -> str:
        """保存数据到文件"""
        filepath = os.path.join(self.data_dir, filename)
        df.to_csv(filepath, index=False, encoding='utf-8-sig')
        logger.info(f"数据已保存到: {filepath}")
        return filepath
    
    def test_connection(self) -> Dict[str, bool]:
        """测试各数据源连接"""
        results = {}
        
        # 测试Baostock
        try:
            import baostock as bs
            bs.login()
            bs.logout()
            results['baostock'] = True
            logger.info("✓ Baostock连接成功")
        except Exception as e:
            results['baostock'] = False
            logger.error(f"✗ Baostock连接失败: {e}")
        
        # 测试pytdx
        try:
            from pytdx.hq import TdxHq_API
            api = TdxHq_API(auto_retry=True, raise_exception=False)
            connected = False
            for ip, port in self.tdx_servers[:2]:  # 只测试前两个服务器
                if api.connect(ip, port):
                    connected = True
                    break
            api.disconnect()
            results['pytdx'] = connected
            logger.info(f"{'✓' if connected else '✗'} pytdx连接{'成功' if connected else '失败'}")
        except Exception as e:
            results['pytdx'] = False
            logger.error(f"✗ pytdx连接失败: {e}")
        
        return results

def main():
    """主函数"""
    fetcher = ImprovedDataFetcher()
    
    # 测试连接
    logger.info("测试数据源连接...")
    connections = fetcher.test_connection()
    logger.info(f"连接状态: {connections}")
    
    # �试获取股票列表
    logger.info("获取股票列表...")
    stock_list = fetcher.get_stock_list()
    if len(stock_list) > 0:
        logger.info(f"股票列表获取成功，共 {len(stock_list)} 只股票")
        
        # 保存股票列表
        fetcher.save_data(stock_list, 'stock_list.csv')
        
        # 示例：获取几只股票的数据
        test_stocks = ['600000', '000002', '600519']  # 浦发银行、万科A、贵州茅台
        
        # 批量获取
        batch_results = fetcher.batch_fetch_stocks(
            test_stocks,
            start_date="2024-01-01",
            batch_size=3,
            delay=1.0
        )
        
        # 保存结果
        for stock_code, df in batch_results['results'].items():
            fetcher.save_data(df, f'{stock_code}_daily.csv')
        
        # 保存批量结果报告
        report = {
            'timestamp': datetime.now().isoformat(),
            'connections': connections,
            'batch_results': batch_results,
            'test_stocks': test_stocks
        }
        
        with open(os.path.join(fetcher.data_dir, 'batch_fetch_report.json'), 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2, default=str)
        
        logger.info("批量获取完成，报告已保存")
    
    else:
        logger.error("股票列表获取失败")

if __name__ == "__main__":
    main()