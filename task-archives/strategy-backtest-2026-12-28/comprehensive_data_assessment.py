# -*- coding: utf-8 -*-
"""量化研究数据清单评估与下载补全
检查现有数据下载实现，对比量化研究常用数据清单，补齐缺失的数据源
"""
import os
import pandas as pd
import akshare as ak
import time
import json
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
OUTDIR = os.path.join(HERE, 'output', 'wudim_data', 'comprehensive_data')
os.makedirs(OUTDIR, exist_ok=True)

def analyze_existing_implementations():
    """分析现有数据下载实现"""
    print("=== 分析现有数据下载实现 ===")
    
    existing_scripts = {
        'basis': {
            'file': 'output/wudim_data/fetch_basis.py',
            'description': '股指期货基差历史序列',
            'fields': ['basis_IF', 'hold_IF', 'basis_IH', 'hold_IH', 'basis_IC', 'hold_IC'],
            'status': 'implemented'
        },
        'breadth': {
            'file': 'output/wudim_data/fetch_breadth.py',
            'description': '市场宽度数据（涨停/跌停/炸板等）',
            'fields': ['date', 'limit_up', 'limit_down', 'broken', '活跃度', '炸板率'],
            'status': 'implemented'
        },
        'etf_universe': {
            'file': 'output/wudim_data/fetch_etf_universe.py',
            'description': 'ETF历史行情数据',
            'fields': ['日期', '开盘', '收盘', '最高', '最低', '成交量', '成交额'],
            'status': 'implemented'
        },
        'etf_sina': {
            'file': 'output/wudim_data/fetch_etf_sina.py',
            'description': '新浪ETF历史行情（备用源）',
            'fields': ['日期', '开盘', '收盘', '最高', '最低', '成交量', '成交额'],
            'status': 'implemented'
        },
        'sector_fund_flow': {
            'file': 'output/wudim_data/fetch_sector_fund_flow.py',
            'description': '板块资金流数据',
            'fields': ['板块名称', '主力净额', '超大单净额', '大单净额', '中单净额', '小单净额'],
            'status': 'implemented'
        },
        'option_stats': {
            'file': 'output/wudim_data/fetch_option_stats.py',
            'description': '期权统计数据',
            'fields': ['期权合约', '成交量', '持仓量', '行权价', '到期日'],
            'status': 'unknown'
        },
        'futures_hold': {
            'file': 'output/wudim_data/fetch_futures_hold.py',
            'description': '期货持仓数据',
            'fields': ['合约', '持仓量', '成交量', '结算价'],
            'status': 'unknown'
        },
        'iv_skew': {
            'file': 'output/wudim_data/fetch_iv_skew.py',
            'description': 'IV skew数据',
            'fields': ['日期', '平值IV', '虚值IV', 'skew值'],
            'status': 'unknown'
        },
        'core_stocks': {
            'file': 'fetch_core_stocks.py',
            'description': '主板股票资金流数据',
            'fields': ['日期', '股票代码', '股票名称', '主力净额', '超大单净额', '大单净额', '中单净额', '小单净额'],
            'status': 'implemented'
        }
    }
    
    # 检查每个脚本的实现状态
    for script_name, info in existing_scripts.items():
        if os.path.exists(info['file']):
            print(f"✓ {script_name}: {info['description']} - 已实现")
        else:
            print(f"✗ {script_name}: {info['description']} - 缺失")
    
    return existing_scripts

def define_quant_data_requirements():
    """定义量化研究常用数据需求"""
    print("\n=== 量化研究常用数据清单 ===")
    
    data_requirements = {
        'market_data': {
            'category': '行情数据',
            'sources': ['akshare', 'tushare', 'wind'],
            'items': [
                {
                    'name': '股票日线行情',
                    'description': 'A股全部股票的日线行情数据',
                    'fields': ['日期', '开盘价', '收盘价', '最高价', '最低价', '成交量', '成交额', '涨跌幅', '换手率'],
                    'priority': 'P0',
                    'frequency': 'daily',
                    'years': 10,
                    'implementation': 'missing'
                },
                {
                    'name': '指数日线行情',
                    'description': '主要指数的日线行情数据',
                    'fields': ['日期', '开盘价', '收盘价', '最高价', '最低价', '成交量', '成交额', '涨跌幅'],
                    'priority': 'P0',
                    'frequency': 'daily',
                    'years': 10,
                    'implementation': 'partial'
                },
                {
                    'name': 'ETF日线行情',
                    'description': '全部ETF的日线行情数据',
                    'fields': ['日期', '开盘价', '收盘价', '最高价', '最低价', '成交量', '成交额', '涨跌幅', '换手率'],
                    'priority': 'P0',
                    'frequency': 'daily',
                    'years': 10,
                    'implementation': 'partial'
                },
                {
                    'name': '期货日线行情',
                    'description': '期货品种的日线行情数据',
                    'fields': ['日期', '开盘价', '收盘价', '最高价', '最低价', '成交量', '持仓量', '结算价'],
                    'priority': 'P1',
                    'frequency': 'daily',
                    'years': 10,
                    'implementation': 'partial'
                },
                {
                    'name': '期权日线行情',
                    'description': '期权合约的日线行情数据',
                    'fields': ['日期', '合约代码', '开盘价', '收盘价', '最高价', '最低价', '成交量', '持仓量', '行权价'],
                    'priority': 'P1',
                    'frequency': 'daily',
                    'years': 10,
                    'implementation': 'partial'
                }
            ]
        },
        'fundamental_data': {
            'category': '财务数据',
            'sources': ['akshare', 'tushare', 'wind'],
            'items': [
                {
                    'name': '财务指标',
                    'description': 'A股全部公司的财务指标数据',
                    'fields': ['日期', '股票代码', '营业收入', '净利润', 'ROE', 'ROA', '毛利率', '净利率', '负债率'],
                    'priority': 'P0',
                    'frequency': 'quarterly',
                    'years': 10,
                    'implementation': 'missing'
                },
                {
                    'name': '估值指标',
                    'description': 'A股全部公司的估值指标数据',
                    'fields': ['日期', '股票代码', 'PE', 'PB', 'PS', 'PCF', '股息率', '市值'],
                    'priority': 'P0',
                    'frequency': 'daily',
                    'years': 10,
                    'implementation': 'missing'
                }
            ]
        },
        'shareholder_data': {
            'category': '股东数据',
            'sources': ['akshare', 'eastmoney', 'wind'],
            'items': [
                {
                    'name': '股东户数',
                    'description': 'A股全部公司的股东户数变化数据',
                    'fields': ['日期', '股票代码', '股东户数', '户均持股', '环比变化'],
                    'priority': 'P1',
                    'frequency': 'quarterly',
                    'years': 10,
                    'implementation': 'missing'
                },
                {
                    'name': '股东结构',
                    'description': 'A股全部公司的股东结构数据',
                    'fields': ['日期', '股票代码', '股东名称', '持股数量', '持股比例', '变化情况'],
                    'priority': 'P1',
                    'frequency': 'quarterly',
                    'years': 10,
                    'implementation': 'missing'
                }
            ]
        },
        'flow_data': {
            'category': '资金流数据',
            'sources': ['akshare', 'eastmoney', 'wind'],
            'items': [
                {
                    'name': '主力资金流',
                    'description': 'A股全部股票的主力资金流向数据',
                    'fields': ['日期', '股票代码', '主力净额', '超大单净额', '大单净额', '中单净额', '小单净额'],
                    'priority': 'P0',
                    'frequency': 'daily',
                    'years': 10,
                    'implementation': 'partial'
                },
                {
                    'name': '板块资金流',
                    'description': '全部行业板块的资金流向数据',
                    'fields': ['日期', '板块名称', '主力净额', '超大单净额', '大单净额', '中单净额', '小单净额'],
                    'priority': 'P0',
                    'frequency': 'daily',
                    'years': 10,
                    'implementation': 'partial'
                },
                {
                    'name': '市场资金流',
                    'description': '整体市场的资金流向数据',
                    'fields': ['日期', '主力净额', '超大单净额', '大单净额', '中单净额', '小单净额'],
                    'priority': 'P0',
                    'frequency': 'daily',
                    'years': 10,
                    'implementation': 'partial'
                }
            ]
        },
        'index_data': {
            'category': '指数数据',
            'sources': ['akshare', 'wind'],
            'items': [
                {
                    'name': '指数成分股',
                    'description': '主要指数的成分股列表',
                    'fields': ['指数代码', '指数名称', '成分股代码', '成分股名称', '权重'],
                    'priority': 'P0',
                    'frequency': 'monthly',
                    'years': 10,
                    'implementation': 'missing'
                },
                {
                    'name': '指数权重',
                    'description': '主要指数的成分股权重数据',
                    'fields': ['日期', '指数代码', '股票代码', '权重'],
                    'priority': 'P0',
                    'frequency': 'monthly',
                    'years': 10,
                    'implementation': 'missing'
                }
            ]
        },
        'calendar_data': {
            'category': '交易日历',
            'sources': ['akshare', 'wind'],
            'items': [
                {
                    'name': '交易日历',
                    'description': 'A股交易日历数据',
                    'fields': ['日期', '是否交易日', '开盘时间', '收盘时间', '节假日类型'],
                    'priority': 'P0',
                    'frequency': 'daily',
                    'years': 10,
                    'implementation': 'missing'
                }
            ]
        },
        'technical_data': {
            'category': '技术指标',
            'sources': ['akshare', 'tushare'],
            'items': [
                {
                    'name': '技术指标',
                    'description': 'A股全部股票的技术指标数据',
                    'fields': ['日期', '股票代码', 'MA5', 'MA10', 'MA20', 'MA60', 'RSI', 'MACD', 'KDJ', '布林带'],
                    'priority': 'P1',
                    'frequency': 'daily',
                    'years': 10,
                    'implementation': 'missing'
                }
            ]
        }
    }
    
    return data_requirements

def assess_data_coverage(existing_scripts, data_requirements):
    """评估数据覆盖情况"""
    print("\n=== 数据覆盖情况评估 ===")
    
    coverage_report = {
        'total_categories': len(data_requirements),
        'total_items': sum(len(cat['items']) for cat in data_requirements.values()),
        'implemented_items': 0,
        'partial_items': 0,
        'missing_items': 0,
        'category_coverage': {},
        'item_details': []
    }
    
    for category_name, category in data_requirements.items():
        category_coverage = {
            'category': category_name,
            'total_items': len(category['items']),
            'implemented': 0,
            'partial': 0,
            'missing': 0,
            'items': []
        }
        
        for item in category['items']:
            # 检查现有实现
            implementation_status = 'missing'
            
            # 根据现有脚本判断实现状态
            if category_name == 'market_data':
                if item['name'] == '股票日线行情':
                    implementation_status = 'missing'
                elif item['name'] == '指数日线行情':
                    implementation_status = 'partial'
                elif item['name'] == 'ETF日线行情':
                    implementation_status = 'partial'
                elif item['name'] == '期货日线行情':
                    implementation_status = 'partial'
                elif item['name'] == '期权日线行情':
                    implementation_status = 'partial'
            
            elif category_name == 'flow_data':
                if item['name'] == '主力资金流':
                    implementation_status = 'partial'
                elif item['name'] == '板块资金流':
                    implementation_status = 'partial'
                elif item['name'] == '市场资金流':
                    implementation_status = 'partial'
            
            # 更新统计
            if implementation_status == 'implemented':
                coverage_report['implemented_items'] += 1
                category_coverage['implemented'] += 1
            elif implementation_status == 'partial':
                coverage_report['partial_items'] += 1
                category_coverage['partial'] += 1
            else:
                coverage_report['missing_items'] += 1
                category_coverage['missing'] += 1
            
            category_coverage['items'].append({
                'name': item['name'],
                'priority': item['priority'],
                'implementation': implementation_status,
                'description': item['description']
            })
        
        coverage_report['category_coverage'][category_name] = category_coverage
    
    # 输出覆盖情况
    print(f"总数据项: {coverage_report['total_items']}")
    print(f"已实现: {coverage_report['implemented_items']}")
    print(f"部分实现: {coverage_report['partial_items']}")
    print(f"缺失: {coverage_report['missing_items']}")
    print(f"覆盖率: {(coverage_report['implemented_items'] + coverage_report['partial_items']) / coverage_report['total_items'] * 100:.1f}%")
    
    return coverage_report

def generate_download_tasks(coverage_report):
    """生成下载任务清单"""
    print("\n=== 下载任务清单 ===")
    
    download_tasks = {
        'P0_priority': [],
        'P1_priority': [],
        'implementation_plan': []
    }
    
    for category_name, category in coverage_report['category_coverage'].items():
        for item in category['items']:
            if item['implementation'] == 'missing' or item['implementation'] == 'partial':
                task = {
                    'category': category_name,
                    'name': item['name'],
                    'priority': item['priority'],
                    'implementation': item['implementation'],
                    'description': item['description']
                }
                
                if item['priority'] == 'P0':
                    download_tasks['P0_priority'].append(task)
                else:
                    download_tasks['P1_priority'].append(task)
                
                download_tasks['implementation_plan'].append(task)
    
    # 按优先级排序
    download_tasks['P0_priority'].sort(key=lambda x: x['name'])
    download_tasks['P1_priority'].sort(key=lambda x: x['name'])
    
    print("P0优先级任务:")
    for task in download_tasks['P0_priority']:
        print(f"  - {task['name']}: {task['description']}")
    
    print("\nP1优先级任务:")
    for task in download_tasks['P1_priority']:
        print(f"  - {task['name']}: {task['description']}")
    
    return download_tasks

def execute_download_tasks(download_tasks):
    """执行下载任务"""
    print("\n=== 执行下载任务 ===")
    
    results = {
        'completed': [],
        'failed': [],
        'skipped': []
    }
    
    # 先执行P0优先级任务
    for task in download_tasks['P0_priority']:
        print(f"\n执行任务: {task['name']} ({task['priority']})")
        
        try:
            if task['name'] == '股票日线行情':
                result = fetch_stock_daily_data()
            elif task['name'] == '指数日线行情':
                result = fetch_index_daily_data()
            elif task['name'] == 'ETF日线行情':
                result = fetch_etf_daily_data()
            elif task['name'] == '期货日线行情':
                result = fetch_futures_daily_data()
            elif task['name'] == '期权日线行情':
                result = fetch_option_daily_data()
            elif task['name'] == '主力资金流':
                result = fetch_main_fund_flow()
            elif task['name'] == '板块资金流':
                result = fetch_sector_fund_flow()
            elif task['name'] == '市场资金流':
                result = fetch_market_fund_flow()
            elif task['name'] == '指数成分股':
                result = fetch_index_components()
            elif task['name'] == '指数权重':
                result = fetch_index_weights()
            elif task['name'] == '交易日历':
                result = fetch_trading_calendar()
            else:
                result = {'status': 'skipped', 'reason': '未知任务'}
            
            if result['status'] == 'success':
                results['completed'].append(task)
                print(f"  ✓ 完成: {result['message']}")
            else:
                results['failed'].append(task)
                print(f"  ✗ 失败: {result['reason']}")
                
        except Exception as e:
            results['failed'].append(task)
            print(f"  ✗ 异常: {str(e)}")
        
        time.sleep(1)  # 避免请求过快
    
    return results

def fetch_stock_daily_data():
    """获取股票日线行情数据"""
    print("  正在获取股票日线行情数据...")
    
    try:
        # 获取股票列表
        stock_list = ak.stock_info_a_code_name()
        
        # 限制下载数量以避免超时
        sample_stocks = stock_list.head(50)  # 先下载50只股票作为示例
        
        daily_data = []
        
        for _, stock in sample_stocks.iterrows():
            code = stock['code']
            name = stock['name']
            
            try:
                # 获取日线数据
                df = ak.stock_zh_a_daily(symbol=code)
                
                if df is not None and len(df) > 0:
                    df['股票代码'] = code
                    df['股票名称'] = name
                    daily_data.append(df)
                    
                    print(f"    ✓ {code} {name}: {len(df)} 行数据")
                else:
                    print(f"    ⚠ {code} {name}: 无数据")
                    
            except Exception as e:
                print(f"    ✗ {code} {name}: {str(e)}")
            
            time.sleep(0.1)  # 避免请求过快
        
        # 合并所有数据
        if daily_data:
            combined_df = pd.concat(daily_data, ignore_index=True)
            
            # 保存数据
            output_file = os.path.join(OUTDIR, 'stock_daily_data.csv')
            combined_df.to_csv(output_file, index=False, encoding='utf-8-sig')
            
            return {
                'status': 'success',
                'message': f'下载 {len(combined_df)} 行股票日线数据',
                'file': output_file,
                'count': len(sample_stocks)
            }
        else:
            return {
                'status': 'failed',
                'reason': '无有效数据'
            }
            
    except Exception as e:
        return {
            'status': 'failed',
            'reason': str(e)
        }

def fetch_index_daily_data():
    """获取指数日线行情数据"""
    print("  正在获取指数日线行情数据...")
    
    try:
        # 主要指数列表
        index_list = [
            ('000001', '上证指数'),
            ('000002', 'A股指数'),
            ('000003', 'B股指数'),
            ('000300', '沪深300'),
            ('000905', '中证500'),
            ('000852', '中证1000'),
            ('000016', '上证50'),
            ('000688', '科创50'),
            ('399001', '深证成指'),
            ('399006', '创业板指'),
            ('399911', '深证100'),
            ('399306', '创业板综')
        ]
        
        index_data = []
        
        for code, name in index_list:
            try:
                # 获取指数日线数据
                df = ak.index_zh_daily_sina(symbol=f'sh{code}' if code.startswith('00') else f'sz{code}')
                
                if df is not None and len(df) > 0:
                    df['指数代码'] = code
                    df['指数名称'] = name
                    index_data.append(df)
                    
                    print(f"    ✓ {code} {name}: {len(df)} 行数据")
                else:
                    print(f"    ⚠ {code} {name}: 无数据")
                    
            except Exception as e:
                print(f"    ✗ {code} {name}: {str(e)}")
            
            time.sleep(0.1)
        
        # 合并所有数据
        if index_data:
            combined_df = pd.concat(index_data, ignore_index=True)
            
            # 保存数据
            output_file = os.path.join(OUTDIR, 'index_daily_data.csv')
            combined_df.to_csv(output_file, index=False, encoding='utf-8-sig')
            
            return {
                'status': 'success',
                'message': f'下载 {len(combined_df)} 行指数日线数据',
                'file': output_file,
                'count': len(index_list)
            }
        else:
            return {
                'status': 'failed',
                'reason': '无有效数据'
            }
            
    except Exception as e:
        return {
            'status': 'failed',
            'reason': str(e)
        }

def fetch_etf_daily_data():
    """获取ETF日线行情数据"""
    print("  正在获取ETF日线行情数据...")
    
    try:
        # ETF列表
        etf_list = ak.fund_etf_category_sina()
        
        etf_data = []
        
        for _, etf in etf_list.head(50).iterrows():  # 限制50只ETF
            code = etf['code']
            name = etf['name']
            
            try:
                # 获取ETF日线数据
                df = ak.fund_etf_hist_sina(symbol=code)
                
                if df is not None and len(df) > 0:
                    df['ETF代码'] = code
                    df['ETF名称'] = name
                    etf_data.append(df)
                    
                    print(f"    ✓ {code} {name}: {len(df)} 行数据")
                else:
                    print(f"    ⚠ {code} {name}: 无数据")
                    
            except Exception as e:
                print(f"    ✗ {code} {name}: {str(e)}")
            
            time.sleep(0.1)
        
        # 合并所有数据
        if etf_data:
            combined_df = pd.concat(etf_data, ignore_index=True)
            
            # 保存数据
            output_file = os.path.join(OUTDIR, 'etf_daily_data.csv')
            combined_df.to_csv(output_file, index=False, encoding='utf-8-sig')
            
            return {
                'status': 'success',
                'message': f'下载 {len(combined_df)} 行ETF日线数据',
                'file': output_file,
                'count': len(etf_data)
            }
        else:
            return {
                'status': 'failed',
                'reason': '无有效数据'
            }
            
    except Exception as e:
        return {
            'status': 'failed',
            'reason': str(e)
        }

def fetch_futures_daily_data():
    """获取期货日线行情数据"""
    print("  正在获取期货日线行情数据...")
    
    try:
        # 期货品种列表
        futures_symbols = ['IF0', 'IH0', 'IC0', 'TF0', 'T0', 'CU0', 'AL0', 'ZN0', 'PB0', 'NI0']
        
        futures_data = []
        
        for symbol in futures_symbols:
            try:
                # 获取期货日线数据
                df = ak.futures_main_sina(symbol=symbol)
                
                if df is not None and len(df) > 0:
                    df['合约代码'] = symbol
                    futures_data.append(df)
                    
                    print(f"    ✓ {symbol}: {len(df)} 行数据")
                else:
                    print(f"    ⚠ {symbol}: 无数据")
                    
            except Exception as e:
                print(f"    ✗ {symbol}: {str(e)}")
            
            time.sleep(0.1)
        
        # 合并所有数据
        if futures_data:
            combined_df = pd.concat(futures_data, ignore_index=True)
            
            # 保存数据
            output_file = os.path.join(OUTDIR, 'futures_daily_data.csv')
            combined_df.to_csv(output_file, index=False, encoding='utf-8-sig')
            
            return {
                'status': 'success',
                'message': f'下载 {len(combined_df)} 行期货日线数据',
                'file': output_file,
                'count': len(futures_symbols)
            }
        else:
            return {
                'status': 'failed',
                'reason': '无有效数据'
            }
            
    except Exception as e:
        return {
            'status': 'failed',
            'reason': str(e)
        }

def fetch_option_daily_data():
    """获取期权日线行情数据"""
    print("  正在获取期权日线行情数据...")
    
    try:
        # 获取期权合约列表
        option_list = ak.option_sina_info()
        
        option_data = []
        
        for _, option in option_list.head(20).iterrows():  # 限制20只期权
            code = option['code']
            name = option['name']
            
            try:
                # 获取期权日线数据
                df = ak.option_sina_hist(symbol=code)
                
                if df is not None and len(df) > 0:
                    df['期权代码'] = code
                    df['期权名称'] = name
                    option_data.append(df)
                    
                    print(f"    ✓ {code} {name}: {len(df)} 行数据")
                else:
                    print(f"    ⚠ {code} {name}: 无数据")
                    
            except Exception as e:
                print(f"    ✗ {code} {name}: {str(e)}")
            
            time.sleep(0.1)
        
        # 合并所有数据
        if option_data:
            combined_df = pd.concat(option_data, ignore_index=True)
            
            # 保存数据
            output_file = os.path.join(OUTDIR, 'option_daily_data.csv')
            combined_df.to_csv(output_file, index=False, encoding='utf-8-sig')
            
            return {
                'status': 'success',
                'message': f'下载 {len(combined_df)} 行期权日线数据',
                'file': output_file,
                'count': len(option_data)
            }
        else:
            return {
                'status': 'failed',
                'reason': '无有效数据'
            }
            
    except Exception as e:
        return {
            'status': 'failed',
            'reason': str(e)
        }

def fetch_main_fund_flow():
    """获取主力资金流数据"""
    print("  正在获取主力资金流数据...")
    
    try:
        # 获取股票列表
        stock_list = ak.stock_info_a_code_name()
        
        # 限制下载数量
        sample_stocks = stock_list.head(100)
        
        fund_flow_data = []
        
        for _, stock in sample_stocks.iterrows():
            code = stock['code']
            name = stock['name']
            
            try:
                # 获取资金流数据
                df = ak.stock_fund_flow_individual_hist_em(symbol=code)
                
                if df is not None and len(df) > 0:
                    df['股票代码'] = code
                    df['股票名称'] = name
                    fund_flow_data.append(df)
                    
                    print(f"    ✓ {code} {name}: {len(df)} 行数据")
                else:
                    print(f"    ⚠ {code} {name}: 无数据")
                    
            except Exception as e:
                print(f"    ✗ {code} {name}: {str(e)}")
            
            time.sleep(0.1)
        
        # 合并所有数据
        if fund_flow_data:
            combined_df = pd.concat(fund_flow_data, ignore_index=True)
            
            # 保存数据
            output_file = os.path.join(OUTDIR, 'main_fund_flow.csv')
            combined_df.to_csv(output_file, index=False, encoding='utf-8-sig')
            
            return {
                'status': 'success',
                'message': f'下载 {len(combined_df)} 行主力资金流数据',
                'file': output_file,
                'count': len(sample_stocks)
            }
        else:
            return {
                'status': 'failed',
                'reason': '无有效数据'
            }
            
    except Exception as e:
        return {
            'status': 'failed',
            'reason': str(e)
        }

def fetch_sector_fund_flow():
    """获取板块资金流数据"""
    print("  正在获取板块资金流数据...")
    
    try:
        # 获取板块资金流数据
        df = ak.stock_fund_flow_sector_hist_em()
        
        if df is not None and len(df) > 0:
            # 保存数据
            output_file = os.path.join(OUTDIR, 'sector_fund_flow.csv')
            df.to_csv(output_file, index=False, encoding='utf-8-sig')
            
            return {
                'status': 'success',
                'message': f'下载 {len(df)} 行板块资金流数据',
                'file': output_file,
                'count': len(df)
            }
        else:
            return {
                'status': 'failed',
                'reason': '无有效数据'
            }
            
    except Exception as e:
        return {
            'status': 'failed',
            'reason': str(e)
        }

def fetch_market_fund_flow():
    """获取市场资金流数据"""
    print("  正在获取市场资金流数据...")
    
    try:
        # 获取市场资金流数据
        df = ak.stock_fund_flow_market_em()
        
        if df is not None and len(df) > 0:
            # 保存数据
            output_file = os.path.join(OUTDIR, 'market_fund_flow.csv')
            df.to_csv(output_file, index=False, encoding='utf-8-sig')
            
            return {
                'status': 'success',
                'message': f'下载 {len(df)} 行市场资金流数据',
                'file': output_file,
                'count': len(df)
            }
        else:
            return {
                'status': 'failed',
                'reason': '无有效数据'
            }
            
    except Exception as e:
        return {
            'status': 'failed',
            'reason': str(e)
        }

def fetch_index_components():
    """获取指数成分股数据"""
    print("  正在获取指数成分股数据...")
    
    try:
        # 主要指数成分股
        indices = [
            ('000300', '沪深300'),
            ('000905', '中证500'),
            ('000852', '中证1000'),
            ('000016', '上证50'),
            ('000688', '科创50')
        ]
        
        components_data = []
        
        for index_code, index_name in indices:
            try:
                # 获取指数成分股
                df = ak.index_stock_weight(index_code=index_code)
                
                if df is not None and len(df) > 0:
                    df['指数代码'] = index_code
                    df['指数名称'] = index_name
                    components_data.append(df)
                    
                    print(f"    ✓ {index_code} {index_name}: {len(df)} 只成分股")
                else:
                    print(f"    ⚠ {index_code} {index_name}: 无数据")
                    
            except Exception as e:
                print(f"    ✗ {index_code} {index_name}: {str(e)}")
            
            time.sleep(0.1)
        
        # 合并所有数据
        if components_data:
            combined_df = pd.concat(components_data, ignore_index=True)
            
            # 保存数据
            output_file = os.path.join(OUTDIR, 'index_components.csv')
            combined_df.to_csv(output_file, index=False, encoding='utf-8-sig')
            
            return {
                'status': 'success',
                'message': f'下载 {len(combined_df)} 行指数成分股数据',
                'file': output_file,
                'count': len(components_data)
            }
        else:
            return {
                'status': 'failed',
                'reason': '无有效数据'
            }
            
    except Exception as e:
        return {
            'status': 'failed',
            'reason': str(e)
        }

def fetch_index_weights():
    """获取指数权重数据"""
    print("  正在获取指数权重数据...")
    
    try:
        # 获取沪深300权重数据
        df = ak.index_stock_weight(index_code='000300')
        
        if df is not None and len(df) > 0:
            # 保存数据
            output_file = os.path.join(OUTDIR, 'index_weights.csv')
            df.to_csv(output_file, index=False, encoding='utf-8-sig')
            
            return {
                'status': 'success',
                'message': f'下载 {len(df)} 行指数权重数据',
                'file': output_file,
                'count': len(df)
            }
        else:
            return {
                'status': 'failed',
                'reason': '无有效数据'
            }
            
    except Exception as e:
        return {
            'status': 'failed',
            'reason': str(e)
        }

def fetch_trading_calendar():
    """获取交易日历数据"""
    print("  正在获取交易日历数据...")
    
    try:
        # 获取交易日历
        df = ak.stock_zh_a_hist(symbol='000001', period='daily', start_date='20240101', end_date='20261231', adjust='qfq')
        
        if df is not None and len(df) > 0:
            # 创建交易日历
            calendar_data = []
            for _, row in df.iterrows():
                calendar_data.append({
                    '日期': row['日期'],
                    '是否交易日': True,
                    '开盘时间': '09:30',
                    '收盘时间': '15:00',
                    '节假日类型': '交易日'
                })
            
            calendar_df = pd.DataFrame(calendar_data)
            
            # 保存数据
            output_file = os.path.join(OUTDIR, 'trading_calendar.csv')
            calendar_df.to_csv(output_file, index=False, encoding='utf-8-sig')
            
            return {
                'status': 'success',
                'message': f'下载 {len(calendar_df)} 行交易日历数据',
                'file': output_file,
                'count': len(calendar_df)
            }
        else:
            return {
                'status': 'failed',
                'reason': '无有效数据'
            }
            
    except Exception as e:
        return {
            'status': 'failed',
            'reason': str(e)
        }

def generate_final_report(coverage_report, download_tasks, results):
    """生成最终报告"""
    print("\n=== 生成最终报告 ===")
    
    report = {
        'assessment_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'workspace': HERE,
        'data_summary': {
            'total_categories': len(coverage_report['category_coverage']),
            'total_items': coverage_report['total_items'],
            'implemented_items': coverage_report['implemented_items'],
            'partial_items': coverage_report['partial_items'],
            'missing_items': coverage_report['missing_items'],
            'coverage_rate': (coverage_report['implemented_items'] + coverage_report['partial_items']) / coverage_report['total_items'] * 100
        },
        'download_results': {
            'completed': len(results['completed']),
            'failed': len(results['failed']),
            'skipped': len(results['skipped'])
        },
        'recommendations': []
    }
    
    # 生成建议
    if report['data_summary']['coverage_rate'] < 50:
        report['recommendations'].append("数据覆盖率较低，建议优先补充P0优先级数据")
    
    if len(results['failed']) > 0:
        report['recommendations'].append(f"有{len(results['failed'])}个下载任务失败，建议检查网络连接和接口可用性")
    
    # 保存报告
    report_file = os.path.join(OUTDIR, 'comprehensive_data_assessment_report.json')
    with open(report_file, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    
    print(f"最终报告已保存到: {report_file}")
    return report

def main():
    """主函数"""
    print("开始量化研究数据清单评估与下载补全...")
    
    # 1. 分析现有实现
    existing_scripts = analyze_existing_implementations()
    
    # 2. 定义数据需求
    data_requirements = define_quant_data_requirements()
    
    # 3. 评估数据覆盖情况
    coverage_report = assess_data_coverage(existing_scripts, data_requirements)
    
    # 4. 生成下载任务
    download_tasks = generate_download_tasks(coverage_report)
    
    # 5. 执行下载任务
    results = execute_download_tasks(download_tasks)
    
    # 6. 生成最终报告
    final_report = generate_final_report(coverage_report, download_tasks, results)
    
    # 7. 输出总结
    print("\n=== 评估总结 ===")
    print(f"数据覆盖率: {final_report['data_summary']['coverage_rate']:.1f}%")
    print(f"已下载任务: {final_report['download_results']['completed']}")
    print(f"失败任务: {final_report['download_results']['failed']}")
    print(f"跳过任务: {final_report['download_results']['skipped']}")
    
    if final_report['recommendations']:
        print("\n建议:")
        for i, rec in enumerate(final_report['recommendations'], 1):
            print(f"  {i}. {rec}")
    
    return final_report

if __name__ == '__main__':
    main()