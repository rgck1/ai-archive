#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
扩展核心股票数据下载
基于GitHub最佳实践，下载更多核心股票的完整历史数据
"""

import os
import pandas as pd
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Set
import glob
from pathlib import Path

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('expand_core_stocks.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class CoreStockExpander:
    """核心股票扩展器"""
    
    def __init__(self, data_dir: str, output_dir: str):
        self.data_dir = data_dir
        self.output_dir = output_dir
        self.config_file = os.path.join(output_dir, 'core_stocks_config.json')
        
        # 确保输出目录存在
        os.makedirs(output_dir, exist_ok=True)
        
        # 加载配置
        self.config = self.load_config()
        
        # 已下载的股票
        self.downloaded_stocks = self.get_downloaded_stocks()
        
        # 核心股票列表
        self.core_stocks = self.get_core_stock_list()
        
        # 数据源配置
        self.data_sources = ['baostock', 'pytdx']
    
    def load_config(self) -> Dict:
        """加载配置"""
        default_config = {
            'target_count': 200,  # 目标股票数量
            'start_date': '2020-01-01',  # 起始日期
            'end_date': datetime.now().strftime('%Y-%m-%d'),  # 结束日期
            'batch_size': 10,  # 批量下载大小
            'retry_count': 3,  # 重试次数
            'timeout': 30,  # 超时时间
            'prioritize_existing': True  # 优先更新现有股票
        }
        
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                    # 合并默认配置
                    for key, value in default_config.items():
                        if key not in config:
                            config[key] = value
                    return config
            except Exception as e:
                logger.warning(f"加载配置文件失败: {e}，使用默认配置")
        
        return default_config
    
    def save_config(self):
        """保存配置"""
        with open(self.config_file, 'w', encoding='utf-8') as f:
            json.dump(self.config, f, ensure_ascii=False, indent=2)
    
    def get_downloaded_stocks(self) -> Set[str]:
        """获取已下载的股票代码"""
        downloaded = set()
        
        # 检查现有文件
        existing_files = glob.glob(os.path.join(self.data_dir, '*_daily.csv'))
        for file_path in existing_files:
            filename = os.path.basename(file_path)
            stock_code = filename.replace('_daily.csv', '')
            downloaded.add(stock_code)
        
        logger.info(f"已下载股票数量: {len(downloaded)}")
        return downloaded
    
    def get_core_stock_list(self) -> List[Dict]:
        """获取核心股票列表"""
        logger.info("构建核心股票列表...")
        
        core_stocks = []
        
        # 1. 主要指数成分股
        index_components = {
            '000300': '沪深300',  # 沪深300成分股
            '000905': '中证500',  # 中证500成分股
            '000852': '中证1000', # 中证1000成分股
            '000016': '上证50',   # 上证50成分股
            '000688': '科创50'    # 科创50成分股
        }
        
        # 2. 行业龙头股（各行业龙头）
        industry_leaders = [
            # 金融板块
            '600036', '600016', '600028', '600030', '600039',  # 银行
            '600000', '600019', '600050', '600104',           # 保险
            '600011', '600029', '600031',                     # 券商
            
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
        ]
        
        # 3. 市值前100名股票（基于已知的大市值股票）
        large_cap_stocks = [
            '600519', '600036', '000858', '600030', '600028',
            '600016', '600000', '600019', '600050', '600887',
            '600958', '002352', '000002', '600011', '600039',
            '000895', '002230', '002456', '002475', '300750',
            '002460', '002371', '002007', '002399', '002821',
            '002841', '002847', '002236', '002274', '002714',
            '600029', '600031', '600025', '600027', '600015',
            '600018', '600020', '600022', '600023', '600024',
            '600026', '600035', '600040', '600048', '600051',
            '600052', '600053', '600054', '600055', '600056',
            '600058', '600059', '600060', '600061', '600062',
            '600063', '600064', '600066', '600068', '600069',
            '600070', '600071', '600072', '600073', '600074',
            '600075', '600076', '600077', '600078', '600079',
            '600080', '600081', '600082', '600083', '600084',
            '600085', '600086', '600087', '600088', '600089',
            '600090', '600091', '600092', '600093', '600094',
            '600095', '600096', '600097', '600098', '600099',
            '600100', '600101', '600102', '600103', '600104',
            '600105', '600106', '600107', '600108', '600109',
        ]
        
        # 4. 去重并合并
        all_codes = list(set(industry_leaders + large_cap_stocks))
        
        # 限制在目标数量以内
        target_codes = all_codes[:self.config['target_count']]
        
        # 获取股票名称
        for code in target_codes:
            # 转换为正确的格式
            if code.startswith('6'):
                formatted_code = f'sh.{code}'
            else:
                formatted_code = f'sz.{code}'
            
            # 获取股票名称（这里使用默认名称，实际可以从接口获取）
            stock_name = f'股票{code}'
            
            core_stocks.append({
                'code': code,
                'formatted_code': formatted_code,
                'name': stock_name,
                'priority': self.get_stock_priority(code)
            })
        
        logger.info(f"核心股票列表构建完成，共 {len(core_stocks)} 只")
        return core_stocks
    
    def get_stock_priority(self, code: str) -> int:
        """获取股票优先级"""
        # 根据股票代码和特征确定优先级
        if code in ['600519', '600036', '000858']:  # 茅台、招行、五粮液
            return 1
        elif code.startswith('6'):  # 沪市
            return 2
        else:  # 深市
            return 3
    
    def get_stocks_to_download(self) -> List[Dict]:
        """获取需要下载的股票列表"""
        # 筛选未下载的股票
        to_download = []
        
        for stock in self.core_stocks:
            if stock['code'] not in self.downloaded_stocks:
                to_download.append(stock)
        
        # 如果优先更新现有股票，则将已下载的股票放在前面
        if self.config['prioritize_existing']:
            existing_stocks = []
            new_stocks = []
            
            for stock in self.core_stocks:
                if stock['code'] in self.downloaded_stocks:
                    existing_stocks.append(stock)
                else:
                    new_stocks.append(stock)
            
            # 按优先级排序
            existing_stocks.sort(key=lambda x: x['priority'])
            new_stocks.sort(key=lambda x: x['priority'])
            
            to_download = existing_stocks + new_stocks
        
        logger.info(f"需要下载的股票数量: {len(to_download)}")
        return to_download
    
    def download_stock_data(self, stock_info: Dict) -> bool:
        """下载单个股票数据"""
        code = stock_info['code']
        formatted_code = stock_info['formatted_code']
        name = stock_info['name']
        
        logger.info(f"正在下载: {code} ({name})")
        
        try:
            # 尝试不同的数据源
            for source in self.data_sources:
                if source == 'baostock':
                    success = self.download_from_baostock(formatted_code, code)
                    if success:
                        return True
                elif source == 'pytdx':
                    success = self.download_from_pytdx(formatted_code, code)
                    if success:
                        return True
            
            logger.warning(f"所有数据源都失败: {code}")
            return False
            
        except Exception as e:
            logger.error(f"下载失败 {code}: {e}")
            return False
    
    def download_from_baostock(self, formatted_code: str, code: str) -> bool:
        """从Baostock下载股票数据"""
        import baostock as bs
        
        try:
            # 获取数据
            bs.login()
            
            # 使用完整的日期范围
            start_date = self.config['start_date']
            end_date = self.config['end_date']
            
            logger.info(f"从Baostock获取 {formatted_code} 数据: {start_date} 到 {end_date}")
            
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
                
                # 保存数据
                output_file = os.path.join(self.output_dir, f'{code}_daily.csv')
                df.to_csv(output_file, index=False, encoding='utf-8-sig')
                
                logger.info(f"成功下载 {len(data_list)} 行数据到 {output_file}")
                return True
            else:
                logger.warning(f"未获取到数据: {formatted_code}")
                return False
                
        except Exception as e:
            logger.warning(f"Baostock下载失败 {formatted_code}: {e}")
            return False
    
    def download_from_pytdx(self, formatted_code: str, code: str) -> bool:
        """从pytdx下载股票数据（实时行情备份）"""
        # 这里可以添加pytdx的实时行情获取逻辑
        # 由于pytdx主要用于实时行情，这里留空
        return False
    
    def batch_download(self, stocks: List[Dict]) -> Dict:
        """批量下载股票数据"""
        logger.info(f"开始批量下载 {len(stocks)} 只股票...")
        
        results = {
            'success': 0,
            'failed': 0,
            'errors': [],
            'start_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }
        
        # 分批下载
        for i in range(0, len(stocks), self.config['batch_size']):
            batch = stocks[i:i + self.config['batch_size']]
            logger.info(f"处理批次 {i//self.config['batch_size'] + 1}/{(len(stocks)-1)//self.config['batch_size'] + 1}")
            
            for stock in batch:
                try:
                    success = self.download_stock_data(stock)
                    if success:
                        results['success'] += 1
                        logger.info(f"  ✓ {stock['code']} 下载成功")
                    else:
                        results['failed'] += 1
                        error_msg = f"  ✗ {stock['code']} 下载失败"
                        logger.error(error_msg)
                        results['errors'].append(error_msg)
                        
                except Exception as e:
                    results['failed'] += 1
                    error_msg = f"  ✗ {stock['code']} 异常: {str(e)}"
                    logger.error(error_msg)
                    results['errors'].append(error_msg)
                
                # 控制请求频率
                import time
                time.sleep(0.5)
        
        results['end_time'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        results['total_time'] = (datetime.now() - datetime.strptime(results['start_time'], '%Y-%m-%d %H:%M:%S')).total_seconds()
        
        return results
    
    def run_expansion(self) -> Dict:
        """运行股票扩展"""
        logger.info("开始核心股票扩展...")
        
        # 获取需要下载的股票
        stocks_to_download = self.get_stocks_to_download()
        
        if not stocks_to_download:
            logger.info("所有股票都已下载，无需扩展")
            return {'status': 'all_downloaded'}
        
        # 批量下载
        results = self.batch_download(stocks_to_download)
        
        # 更新配置
        self.config['last_update'] = datetime.now().isoformat()
        self.save_config()
        
        # 生成扩展报告
        expansion_report = {
            'expansion_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'target_count': self.config['target_count'],
            'stocks_to_download': len(stocks_to_download),
            'results': results,
            'summary': {
                'total_stocks': len(stocks_to_download),
                'successful_downloads': results['success'],
                'failed_downloads': results['failed'],
                'success_rate': results['success'] / len(stocks_to_download) if stocks_to_download else 0
            }
        }
        
        # 保存扩展报告
        report_file = os.path.join(self.output_dir, 'expansion_report.json')
        with open(report_file, 'w', encoding='utf-8') as f:
            json.dump(expansion_report, f, ensure_ascii=False, indent=2, default=str)
        
        logger.info("股票扩展完成")
        return expansion_report
    
    def print_summary(self, expansion_report: Dict):
        """打印扩展摘要"""
        print("\n" + "="*60)
        print("核心股票扩展摘要")
        print("="*60)
        
        if isinstance(expansion_report, dict) and 'status' in expansion_report:
            if expansion_report['status'] == 'all_downloaded':
                print("状态: 所有股票都已下载")
                return
        
        print(f"扩展时间: {expansion_report['expansion_time']}")
        print(f"目标股票数: {expansion_report['target_count']}")
        print(f"待下载股票数: {expansion_report['stocks_to_download']}")
        
        if 'summary' in expansion_report:
            summary = expansion_report['summary']
            print(f"\n下载结果:")
            print(f"  总股票数: {summary['total_stocks']}")
            print(f"  成功下载: {summary['successful_downloads']}")
            print(f"  下载失败: {summary['failed_downloads']}")
            print(f"  成功率: {summary['success_rate']:.1%}")
        
        if 'results' in expansion_report and expansion_report['results']['errors']:
            print(f"\n下载失败的股票:")
            for error in expansion_report['results']['errors'][:10]:
                print(f"  {error}")
        
        if 'results' in expansion_report:
            results = expansion_report['results']
            print(f"\n时间统计:")
            print(f"  开始时间: {results['start_time']}")
            print(f"  结束时间: {results['end_time']}")
            print(f"  总耗时: {results['total_time']:.1f} 秒")
        
        print("="*60)

def main():
    """主函数"""
    data_dir = "D:/新建文件夹/2026-12-18-21-58-36/output/wudim_data/practical_data"
    output_dir = "D:/新建文件夹/2026-12-18-21-58-36/output/wudim_data/core_stocks_expanded"