# -*- coding: utf-8 -*-
"""股票数据下载补全评估方案
获取A股和ETF全量列表，评估现有数据覆盖情况
"""
import os
import pandas as pd
import akshare as ak
import time

HERE = os.path.dirname(os.path.abspath(__file__))
OUTDIR = os.path.join(HERE, 'output', 'wudim_data', 'data_assessment')
os.makedirs(OUTDIR, exist_ok=True)

def get_a_stock_list():
    """获取A股全量列表并分析主板分布"""
    print("正在获取A股全量列表...")
    try:
        stock_list = ak.stock_info_a_code_name()
        print(f"A股总数: {len(stock_list)}")
        
        # 分析主板分布
        stock_list['code_prefix'] = stock_list['code'].str[:3]
        main_board = stock_list[stock_list['code_prefix'].isin(['600', '601', '603', '605', '000', '001', '002', '003'])]
        
        distribution = main_board['code_prefix'].value_counts().sort_index()
        print("\n主板股票分布:")
        for prefix, count in distribution.items():
            market = "沪市" if prefix.startswith(('6', '9')) else "深市"
            print(f"  {prefix}开头{market}: {count}只")
        
        total_main = len(main_board)
        print(f"\n主板总数: {total_main}只")
        print(f"创业板/科创板等其他: {len(stock_list) - total_main}只")
        
        # 保存到D盘
        stock_list.to_csv(os.path.join(OUTDIR, 'a_stock_list.csv'), index=False, encoding='utf-8-sig')
        print(f"A股列表已保存到: {OUTDIR}/a_stock_list.csv")
        
        return stock_list, main_board
        
    except Exception as e:
        print(f"A股列表获取失败: {e}")
        return None, None

def get_etf_list():
    """获取ETF全量列表"""
    print("\n正在获取ETF全量列表...")
    try:
        etf_list = ak.fund_etf_category_sina()
        print(f"ETF总数: {len(etf_list)}")
        
        # 分析ETF类型分布
        etf_type_dist = etf_list['type'].value_counts()
        print("\nETF类型分布:")
        for etf_type, count in etf_type_dist.items():
            print(f"  {etf_type}: {count}只")
        
        # 筛选宽基ETF
        broad_etf = etf_list[etf_list['type'].str.contains('沪深|中证|上证|创业板|科创50', na=False)]
        print(f"\n宽基ETF数量: {len(broad_etf)}只")
        
        # 保存到D盘
        etf_list.to_csv(os.path.join(OUTDIR, 'etf_list.csv'), index=False, encoding='utf-8-sig')
        print(f"ETF列表已保存到: {OUTDIR}/etf_list.csv")
        
        return etf_list, broad_etf
        
    except Exception as e:
        print(f"ETF列表获取失败: {e}")
        return None, None

def assess_current_data():
    """评估现有数据覆盖情况"""
    print("\n评估现有数据覆盖情况...")
    
    # 检查现有ETF数据
    etf_dir = os.path.join(HERE, 'output', 'wudim_data', 'etf_universe')
    existing_etf_files = []
    if os.path.exists(etf_dir):
        existing_etf_files = [f.replace('.csv', '') for f in os.listdir(etf_dir) if f.endswith('.csv')]
    
    print(f"已下载ETF数量: {len(existing_etf_files)}")
    print(f"已下载ETF代码: {', '.join(existing_etf_files[:10])}{'...' if len(existing_etf_files) > 10 else ''}")
    
    # 检查现有股票数据
    stock_data_file = os.path.join(HERE, 'output', 'wudim_data', 'representative_stock_daily_fund.csv')
    existing_stocks = []
    if os.path.exists(stock_data_file):
        df = pd.read_csv(stock_data_file)
        existing_stocks = df['name'].str.extract('(\d{6})')[0].unique().tolist()
    
    print(f"已下载股票数量: {len(existing_stocks)}")
    print(f"已下载股票代码: {', '.join(existing_stocks)}")
    
    return existing_etf_files, existing_stocks

def generate_completion_plan(stock_list, main_board, etf_list, broad_etf, existing_etf_files, existing_stocks):
    """生成补全方案"""
    print("\n生成数据补全方案...")
    
    plan = {
        'stock_assessment': {
            'total_a_stocks': len(stock_list) if stock_list is not None else 0,
            'main_board_stocks': len(main_board) if main_board is not None else 0,
            'existing_stocks': len(existing_stocks),
            'completion_rate': len(existing_stocks) / len(main_board) * 100 if main_board is not None else 0,
            'missing_stocks': len(main_board) - len(existing_stocks) if main_board is not None else 0
        },
        'etf_assessment': {
            'total_etfs': len(etf_list) if etf_list is not None else 0,
            'broad_etfs': len(broad_etf) if broad_etf is not None else 0,
            'existing_etfs': len(existing_etf_files),
            'completion_rate': len(existing_etf_files) / len(broad_etf) * 100 if broad_etf is not None else 0,
            'missing_etfs': len(broad_etf) - len(existing_etf_files) if broad_etf is not None else 0
        },
        'recommendations': []
    }
    
    # 生成建议
    if plan['stock_assessment']['completion_rate'] < 50:
        plan['recommendations'].append("主板股票数据覆盖率低，建议优先补充核心板块龙头股")
    
    if plan['etf_assessment']['completion_rate'] < 80:
        plan['recommendations'].append("ETF数据覆盖率不足，建议补充所有宽基ETF")
    
    plan['recommendations'].append("建议补充60日历史数据以满足CSCV/PBO审计要求")
    plan['recommendations'].append("建议建立多接口备份机制应对限流问题")
    
    # 保存评估报告
    import json
    with open(os.path.join(OUTDIR, 'data_assessment_report.json'), 'w', encoding='utf-8') as f:
        json.dump(plan, f, ensure_ascii=False, indent=2)
    
    print(f"评估报告已保存到: {OUTDIR}/data_assessment_report.json")
    
    return plan

if __name__ == '__main__':
    print("开始股票数据下载补全评估...")
    
    # 获取数据列表
    stock_list, main_board = get_a_stock_list()
    etf_list, broad_etf = get_etf_list()
    
    # 评估现有数据
    existing_etf_files, existing_stocks = assess_current_data()
    
    # 生成补全方案
    if stock_list is not None and etf_list is not None:
        plan = generate_completion_plan(stock_list, main_board, etf_list, broad_etf, existing_etf_files, existing_stocks)
        
        print("\n=== 补全方案摘要 ===")
        print(f"A股总数: {plan['stock_assessment']['total_a_stocks']}只")
        print(f"主板股票: {plan['stock_assessment']['main_board_stocks']}只")
        print(f"已下载股票: {plan['stock_assessment']['existing_stocks']}只 (覆盖率: {plan['stock_assessment']['completion_rate']:.1f}%)")
        print(f"ETF总数: {plan['etf_assessment']['total_etfs']}只")
        print(f"宽基ETF: {plan['etf_assessment']['broad_etfs']}只")
        print(f"已下载ETF: {plan['etf_assessment']['existing_etfs']}只 (覆盖率: {plan['etf_assessment']['completion_rate']:.1f}%)")
        print(f"\n建议:")
        for i, rec in enumerate(plan['recommendations'], 1):
            print(f"  {i}. {rec}")
    else:
        print("数据获取失败，请检查网络连接")