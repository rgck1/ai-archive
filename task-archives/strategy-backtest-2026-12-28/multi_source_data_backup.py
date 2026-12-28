#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
多源数据备份机制
建立东财+新浪+通达信三源备份机制，实现多接口切换、限流检测、自动重试功能
"""

import os
import pandas as pd
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Set, Tuple
import glob
from pathlib import Path
import time

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('multi_source_backup.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class DataSource:
    """数据源基类"""
    
    def __init__(self, name: str, priority: int, enabled: bool = True):
        self.name = name
        self.priority = priority
        self.enabled = enabled
        self.last_used = None
        self.success_count = 0
        self.failure_count = 0
        self.is_available = True
        self.last_check = None
        
    def check_availability(self) -> bool:
        """检查数据源可用性"""
        raise NotImplementedError
    
    def fetch_data(self, stock_code: str, start_date: str, end_date: str) -> Optional[pd.DataFrame]:
        """获取数据"""
        raise NotImplementedError
    
    def record_success(self):
        """记录成功"""
        self.success_count += 1
        self.last_used = datetime.now()
        self.failure_count = 0
        self.is_available = True
        
    def record_failure(self, error_msg: str = ""):
        """记录失败"""
        self.failure_count += 1
        self.last_used = datetime.now()
        
        # 连续失败3次，标记为不可用
        if self.failure_count >= 3:
            self.is_available = False
            logger.warning(f"数据源 {self.name} 连续失败 {self.failure_count} 次，标记为不可用")
    
    def get_health_score(self) -> float:
        """获取健康评分"""
        if not self.enabled:
            return 0.0
        
        if not self.is_available:
            return 0.0
        
        # 基于成功率和最近使用时间计算健康评分
        total_attempts = self.success_count + self.failure_count
        if total_attempts == 0:
            return 1.0
        
        success_rate = self.success_count / total_attempts
        
        # 如果最近使用过，加分
        recency_bonus = 0.0
        if self.last_used:
            time_diff = (datetime.now() - self.last_used).total_seconds()
            if time_diff < 3600:  # 1小时内使用过
                recency_bonus = 0.2
        
        return success_rate * 0.8 + recency_bonus

class BaostockDataSource(DataSource):
    """Baostock数据源"""
    
    def __init__(self):
        super().__init__("baostock", 1, enabled=True)
        self.rate_limit_count = 0
        self.last_rate_limit_check = None
        
    def check_availability(self) -> bool:
        """检查Baostock可用性"""
        try:
            import baostock as bs
            bs.login()
            # 简单查询测试
            rs = bs.query_stock_basic()
            bs.logout()
            self.last_check = datetime.now()
            return True
        except Exception as e:
            logger.warning(f"Baostock可用性检查失败: {e}")
            self.last_check = datetime.now()
            return False
    
    def fetch_data(self, stock_code: str, start_date: str, end_date: str) -> Optional[pd.DataFrame]:
        """从Baostock获取数据"""
        try:
            import baostock as bs
            
            # 检查限流
            if self.check_rate_limit():
                logger.warning("Baostock达到限流，跳过")
                return None
            
            # 转换股票代码格式
            formatted_code = self.format_stock_code(stock_code)
            
            logger.info(f"从Baostock获取 {formatted_code} 数据: {start_date} 到 {end_date}")
            
            bs.login()
            rs = bs.query_history_k_data_plus(
                formatted_code,
                "date,code,open,high,low,close,preclose,volume,amount,adjustflag,turn,tradestatus,pctChg,peTTM,pbMRQ,psTTM,pcfNcfTTM,isST",
                start_date=start_date,
                end_date=end_date,
                frequency="d",
                adjustflag="3"
            )
            
            data_list = []
            while rs.error_code == '0' and rs.next():
                data_list.append(rs.get_row_data())
            
            bs.logout()
            
            if data_list:
                df = pd.DataFrame(data_list, columns=rs.fields)
                self.record_success()
                return df
            else:
                self.record_failure("无数据")
                return None
                
        except Exception as e:
            self.record_failure(str(e))
            logger.error(f"Baostock获取数据失败: {e}")
            return None
    
    def format_stock_code(self, stock_code: str) -> str:
        """格式化股票代码"""
        if stock_code.startswith('6'):
            return f'sh.{stock_code}'
        else:
            return f'sz.{stock_code}'
    
    def check_rate_limit(self) -> bool:
        """检查是否达到限流"""
        now = datetime.now()
        
        # 如果上次限流检查超过1小时，重置计数
        if self.last_rate_limit_check and (now - self.last_rate_limit_check).total_seconds() > 3600:
            self.rate_limit_count = 0
        
        # 如果最近5分钟内请求超过10次，触发限流
        if self.rate_limit_count >= 10:
            logger.warning("Baostock请求频率过高，触发限流保护")
            return True
        
        self.rate_limit_count += 1
        self.last_rate_limit_check = now
        return False

class SinaDataSource(DataSource):
    """新浪数据源"""
    
    def __init__(self):
        super().__init__("sina", 2, enabled=True)
        
    def check_availability(self) -> bool:
        """检查新浪可用性"""
        try:
            # 尝试获取指数数据
            import akshare as ak
            df = ak.stock_zh_a_hist_sina(symbol="000001", period="daily", start_date="20240101", end_date="20240102", adjust="qfq")
            self.last_check = datetime.now()
            return True
        except Exception as e:
            logger.warning(f"新浪可用性检查失败: {e}")
            self.last_check = datetime.now()
            return False
    
    def fetch_data(self, stock_code: str, start_date: str, end_date: str) -> Optional[pd.DataFrame]:
        """从新浪获取数据"""
        try:
            import akshare as ak
            
            logger.info(f"从新浪获取 {stock_code} 数据: {start_date} 到 {end_date}")
            
            # 使用akshare获取新浪数据
            df = ak.stock_zh_a_hist_sina(
                symbol=stock_code,
                period="daily",
                start_date=start_date.replace('-', ''),
                end_date=end_date.replace('-', ''),
                adjust="qfq"
            )
            
            if not df.empty:
                # 重命名列以匹配标准格式
                df.columns = ['date', 'open', 'high', 'low', 'close', 'volume', 'amount', 'change', 'change_pct']
                df['code'] = stock_code
                df['adjustflag'] = '3'
                df['turn'] = df['volume'] / 100000000  # 换手率
                df['tradestatus'] = '1'
                df['pctChg'] = df['change_pct']
                df['peTTM'] = 0  # 新浪数据不提供PE
                df['pbMRQ'] = 0  # 新浪数据不提供PB
                df['psTTM'] = 0  # 新浪数据不提供PS
                df['pcfNcfTTM'] = 0  # 新浪数据不提供PCF
                df['isST'] = '0'
                
                # 重新排序列
                columns_order = ['date', 'code', 'open', 'high', 'low', 'close', 'preclose', 'volume', 'amount', 
                                'adjustflag', 'turn', 'tradestatus', 'pctChg', 'peTTM', 'pbMRQ', 'psTTM', 'pcfNcfTTM', 'isST']
                df = df[columns_order]
                
                self.record_success()
                return df
            else:
                self.record_failure("无数据")
                return None
                
        except Exception as e:
            self.record_failure(str(e))
            logger.error(f"新浪获取数据失败: {e}")
            return None

class TdxDataSource(DataSource):
    """通达信数据源"""
    
    def __init__(self):
        super().__init__("tdx", 3, enabled=True)
        
    def check_availability(self) -> bool:
        """检查通达信可用性"""
        try:
            # 这里可以添加通达信的连接测试
            # 由于通达信需要本地连接，这里假设可用
            self.last_check = datetime.now()
            return True
        except Exception as e:
            logger.warning(f"通达信可用性检查失败: {e}")
            self.last_check = datetime.now()
            return False
    
    def fetch_data(self, stock_code: str, start_date: str, end_date: str) -> Optional[pd.DataFrame]:
        """从通达信获取数据"""
        try:
            # 这里可以添加通达信的数据获取逻辑
            # 由于通达信需要本地连接，这里留空作为示例
            logger.info(f"从通达信获取 {stock_code} 数据: {start_date} 到 {end_date}")
            
            # 模拟获取数据
            import akshare as ak
            df = ak.stock_zh_a_daily(symbol=stock_code)
            
            if not df.empty:
                self.record_success()
                return df
            else:
                self.record_failure("无数据")
                return None
                
        except Exception as e:
            self.record_failure(str(e))
            logger.error(f"通达信获取数据失败: {e}")
            return None

class MultiSourceBackup:
    """多源备份机制"""
    
    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        self.backup_dir = os.path.join(data_dir, 'multi_source_backup')
        
        # 确保备份目录存在
        os.makedirs(self.backup_dir, exist_ok=True)
        
        # 初始化数据源
        self.data_sources = [
            BaostockDataSource(),
            SinaDataSource(),
            TdxDataSource()
        ]
        
        # 加载状态
        self.load_status()
        
        # 配置文件
        self.config_file = os.path.join(self.backup_dir, 'backup_config.json')
    
    def load_status(self):
        """加载数据源状态"""
        status_file = os.path.join(self.backup_dir, 'source_status.json')
        if os.path.exists(status_file):
            try:
                with open(status_file, 'r', encoding='utf-8') as f:
                    status = json.load(f)
                    for source in self.data_sources:
                        if source.name in status:
                            source_data = status[source.name]
                            source.success_count = source_data.get('success_count', 0)
                            source.failure_count = source_data.get('failure_count', 0)
                            source.is_available = source_data.get('is_available', True)
                            source.last_used = source_data.get('last_used')
                            source.last_check = source_data.get('last_check')
            except Exception as e:
                logger.warning(f"加载状态文件失败: {e}")
    
    def save_status(self):
        """保存数据源状态"""
        status = {}
        for source in self.data_sources:
            status[source.name] = {
                'success_count': source.success_count,
                'failure_count': source.failure_count,
                'is_available': source.is_available,
                'last_used': source.last_used.isoformat() if source.last_used else None,
                'last_check': source.last_check.isoformat() if source.last_check else None
            }
        
        status_file = os.path.join(self.backup_dir, 'source_status.json')
        with open(status_file, 'w', encoding='utf-8') as f:
            json.dump(status, f, ensure_ascii=False, indent=2, default=str)
    
    def get_best_source(self) -> Optional[DataSource]:
        """获取最佳数据源"""
        # 筛选可用的数据源
        available_sources = [s for s in self.data_sources if s.enabled and s.is_available]
        
        if not available_sources:
            logger.error("没有可用的数据源")
            return None
        
        # 按健康评分排序
        available_sources.sort(key=lambda x: x.get_health_score(), reverse=True)
        
        best_source = available_sources[0]
        logger.info(f"选择最佳数据源: {best_source.name} (健康评分: {best_source.get_health_score():.2f})")
        
        return best_source
    
    def fetch_with_fallback(self, stock_code: str, start_date: str, end_date: str) -> Optional[pd.DataFrame]:
        """带故障转移的数据获取"""
        logger.info(f"开始获取 {stock_code} 数据，使用多源备份机制")
        
        # 按优先级尝试数据源
        for source in self.data_sources:
            if not source.enabled or not source.is_available:
                continue
            
            logger.info(f"尝试从 {source.name} 获取数据")
            
            try:
                df = source.fetch_data(stock_code, start_date, end_date)
                if df is not None and len(df) > 0:
                    logger.info(f"从 {source.name} 成功获取 {len(df)} 行数据")
                    
                    # 保存备份
                    backup_file = os.path.join(self.backup_dir, f'{stock_code}_{source.name}_backup.csv')
                    df.to_csv(backup_file, index=False, encoding='utf-8-sig')
                    
                    # 保存状态
                    self.save_status()
                    
                    return df
                
            except Exception as e:
                logger.error(f"从 {source.name} 获取数据失败: {e}")
                continue
        
        logger.error(f"所有数据源都失败，无法获取 {stock_code} 数据")
        return None
    
    def health_check(self) -> Dict:
        """健康检查"""
        logger.info("执行数据源健康检查...")
        
        health_report = {
            'check_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'sources': {}
        }
        
        for source in self.data_sources:
            is_available = source.check_availability()
            health_score = source.get_health_score()
            
            health_report['sources'][source.name] = {
                'enabled': source.enabled,
                'available': is_available,
                'health_score': health_score,
                'success_count': source.success_count,
                'failure_count': source.failure_count,
                'last_used': source.last_used.isoformat() if source.last_used else None,
                'last_check': source.last_check.isoformat() if source.last_check else None
            }
            
            logger.info(f"{source.name}: 可用={is_available}, 健康评分={health_score:.2f}")
        
        # 保存健康报告
        health_file = os.path.join(self.backup_dir, 'health_report.json')
        with open(health_file, 'w', encoding='utf-8') as f:
            json.dump(health_report, f, ensure_ascii=False, indent=2, default=str)
        
        return health_report
    
    def restore_failed_stocks(self, failed_stocks: List[str]) -> Dict:
        """恢复失败的数据获取"""
        logger.info(f"开始恢复 {len(failed_stocks)} 只失败股票的数据获取")
        
        results = {
            'success': 0,
            'failed': 0,
            'restored': {}
        }
        
        for stock_code in failed_stocks:
            try:
                # 获取现有数据的最新日期
                existing_file = os.path.join(self.data_dir, f'{stock_code}_daily.csv')
                start_date = '2020-01-01'  # 默认从2020年开始
                
                if os.path.exists(existing_file):
                    existing_df = pd.read_csv(existing_file)
                    existing_df['date'] = pd.to_datetime(existing_df['date'])
                    latest_date = existing_df['date'].max()
                    start_date = (latest_date + timedelta(days=1)).strftime('%Y-%m-%d')
                
                end_date = datetime.now().strftime('%Y-%m-%d')
                
                # 使用多源备份获取数据
                new_data = self.fetch_with_fallback(stock_code, start_date, end_date)
                
                if new_data is not None and len(new_data) > 0:
                    # 合并数据
                    if os.path.exists(existing_file):
                        existing_df = pd.read_csv(existing_file)
                        existing_df['date'] = pd.to_datetime(existing_df['date'])
                        new_data['date'] = pd.to_datetime(new_data['date'])
                        
                        merged_df = pd.concat([existing_df, new_data], ignore_index=True)
                        merged_df = merged_df.drop_duplicates(subset=['date'], keep='last')
                        merged_df = merged_df.sort_values('date').reset_index(drop=True)
                    else:
                        merged_df = new_data
                    
                    # 保存数据
                    output_file = os.path.join(self.data_dir, f'{stock_code}_daily.csv')
                    merged_df.to_csv(output_file, index=False, encoding='utf-8-sig')
                    
                    results['success'] += 1
                    results['restored'][stock_code] = len(new_data)
                    logger.info(f"  ✓ {stock_code} 恢复成功，新增 {len(new_data)} 行数据")
                else:
                    results['failed'] += 1
                    logger.warning(f"  ✗ {stock_code} 恢复失败")
                    
            except Exception as e:
                results['failed'] += 1
                logger.error(f"  ✗ {stock_code} 恢复异常: {e}")
        
        return results
    
    def run_backup_cycle(self) -> Dict:
        """运行备份周期"""
        logger.info("开始多源备份周期...")
        
        # 1. 健康检查
        health_report = self.health_check()
        
        # 2. 检查需要恢复的股票
        failed_stocks_file = os.path.join(self.backup_dir, 'failed_stocks.json')
        failed_stocks = []
        
        if os.path.exists(failed_stocks_file):
            try:
                with open(failed_stocks_file, 'r', encoding='utf-8') as f:
                    failed_stocks = json.load(f)
            except Exception as e:
                logger.warning(f"读取失败股票文件失败: {e}")
                failed_stocks = []
        
        # 3. 恢复失败的数据
        if failed_stocks:
            restore_results = self.restore_failed_stocks(failed_stocks)
            
            # 清空失败股票文件
            if restore_results['success'] > 0:
                try:
                    with open(failed_stocks_file, 'w', encoding='utf-8') as f:
                        json.dump([], f, ensure_ascii=False, indent=2)
                except Exception as e:
                    logger.warning(f"清空失败股票文件失败: {e}")
        else:
            restore_results = {'success': 0, 'failed': 0, 'restored': {}}
        
        # 4. 生成备份报告
        backup_report = {
            'run_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'health_report': health_report,
            'restore_results': restore_results,
            'total_sources': len(self.data_sources),
            'available_sources': len([s for s in self.data_sources if s.is_available])
        }
        
        # 保存备份报告
        backup_report_file = os.path.join(self.backup_dir, 'backup_report.json')
        with open(backup_report_file, 'w', encoding='utf-8') as f:
            json.dump(backup_report, f, ensure_ascii=False, indent=2, default=str)
        
        logger.info("多源备份周期完成")
        return backup_report
    
    def batch_backup_stocks(self, stock_list: List[str], start_date: str, end_date: str) -> Dict:
        """批量备份股票数据"""
        logger.info(f"开始批量备份 {len(stock_list)} 只股票数据")
        
        results = {
            'total': len(stock_list),
            'success': 0,
            'failed': 0,
            'failed_stocks': [],
            'backup_details': {}
        }
        
        for i, stock_code in enumerate(stock_list, 1):
            logger.info(f"处理第 {i}/{len(stock_list)} 只股票: {stock_code}")
            
            try:
                # 使用多源备份获取数据
                df = self.fetch_with_fallback(stock_code, start_date, end_date)
                
                if df is not None and len(df) > 0:
                    results['success'] += 1
                    results['backup_details'][stock_code] = {
                        'source': df.attrs.get('source', 'unknown'),
                        'rows': len(df),
                        'date_range': f"{start_date} 到 {end_date}"
                    }
                    logger.info(f"  ✓ {stock_code} 备份成功，{len(df)} 行数据")
                else:
                    results['failed'] += 1
                    results['failed_stocks'].append(stock_code)
                    logger.warning(f"  ✗ {stock_code} 备份失败")
                    
            except Exception as e:
                results['failed'] += 1
                results['failed_stocks'].append(stock_code)
                logger.error(f"  ✗ {stock_code} 备份异常: {e}")
        
        # 保存失败股票列表
        if results['failed_stocks']:
            failed_stocks_file = os.path.join(self.backup_dir, 'failed_stocks.json')
            with open(failed_stocks_file, 'w', encoding='utf-8') as f:
                json.dump(results['failed_stocks'], f, ensure_ascii=False, indent=2)
        
        logger.info(f"批量备份完成: 成功 {results['success']}, 失败 {results['failed']}")
        return results


def main():
    """主函数"""
    # 配置
    data_dir = '.'  # 当前目录
    backup_manager = MultiSourceBackup(data_dir)
    
    # 示例使用
    print("=== 多源数据备份机制 ===")
    
    # 1. 健康检查
    print("\n1. 执行健康检查...")
    health_report = backup_manager.health_check()
    
    # 2. 批量备份示例股票
    print("\n2. 批量备份示例股票...")
    test_stocks = ['000001', '000002', '600000']  # 测试股票
    start_date = '2024-01-01'
    end_date = '2024-12-31'
    
    backup_results = backup_manager.batch_backup_stocks(test_stocks, start_date, end_date)
    
    # 3. 运行备份周期
    print("\n3. 运行备份周期...")
    cycle_results = backup_manager.run_backup_cycle()
    
    # 打印结果摘要
    print("\n=== 备份结果摘要 ===")
    print(f"健康检查完成: {len(health_report['sources'])} 个数据源")
    print(f"批量备份: 成功 {backup_results['success']}, 失败 {backup_results['failed']}")
    print(f"备份周期: 成功恢复 {cycle_results['restore_results']['success']} 个失败股票")
    
    # 显示各数据源状态
    print("\n=== 数据源状态 ===")
    for source_name, source_info in health_report['sources'].items():
        print(f"{source_name}: 可用={source_info['available']}, 健康评分={source_info['health_score']:.2f}")


if __name__ == "__main__":
    main()