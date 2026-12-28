# -*- coding: utf-8 -*-
"""股票数据下载补全评估方案（离线版）
基于现有文件和已知信息进行评估
"""
import os
import pandas as pd
import json

HERE = os.path.dirname(os.path.abspath(__file__))
OUTDIR = os.path.join(HERE, 'output', 'wudim_data', 'data_assessment')
os.makedirs(OUTDIR, exist_ok=True)

def analyze_existing_data():
    """分析现有数据情况"""
    print("分析现有数据情况...")
    
    assessment = {
        'current_status': {},
        'recommendations': [],
        'completion_plan': {}
    }
    
    # 1. ETF数据评估
    etf_dir = os.path.join(HERE, 'output', 'wudim_data', 'etf_universe')
    if os.path.exists(etf_dir):
        etf_files = [f.replace('.csv', '') for f in os.listdir(etf_dir) if f.endswith('.csv')]
        assessment['current_status']['etf'] = {
            'total_downloaded': len(etf_files),
            'downloaded_codes': etf_files,
            'known_universe': [
                '510300', '510500', '512100', '510050', '588000', 
                '159915', '510880', '512890', '159949', '512480', 
                '512690', '515030'
            ],
            'completion_rate': len(etf_files) / 12 * 100  # 基于已知12只目标ETF
        }
        print(f"ETF数据: 已下载 {len(etf_files)}/12 只 (覆盖率: {assessment['current_status']['etf']['completion_rate']:.1f}%)")
    else:
        assessment['current_status']['etf'] = {'total_downloaded': 0, 'completion_rate': 0}
    
    # 2. 股票数据评估
    stock_data_file = os.path.join(HERE, 'output', 'wudim_data', 'representative_stock_daily_fund.csv')
    if os.path.exists(stock_data_file):
        df = pd.read_csv(stock_data_file)
        # 修复正则表达式警告
        existing_stocks = df['name'].str.extract(r'(\d{6})')[0].unique().tolist()
        assessment['current_status']['stocks'] = {
            'total_downloaded': len(existing_stocks),
            'downloaded_codes': existing_stocks,
            'completion_rate': len(existing_stocks) / 3193 * 100  # 基于已知主板3193只
        }
        print(f"股票数据: 已下载 {len(existing_stocks)}/3193 只主板股票 (覆盖率: {assessment['current_status']['stocks']['completion_rate']:.2f}%)")
    else:
        assessment['current_status']['stocks'] = {'total_downloaded': 0, 'completion_rate': 0}
    
    # 3. 资金流数据评估
    market_flow_file = os.path.join(HERE, 'output', 'wudim_data', 'market_fund_flow_120d.csv')
    if os.path.exists(market_flow_file):
        assessment['current_status']['market_flow'] = {
            'available': True,
            'days': 120,
            'source': '东财大盘资金流'
        }
        print("市场资金流: 120日数据可用")
    else:
        assessment['current_status']['market_flow'] = {'available': False}
    
    return assessment

def generate_completion_plan(assessment):
    """生成补全方案"""
    print("\n生成数据补全方案...")
    
    # 基于现有覆盖率生成建议
    etf_completion = assessment['current_status']['etf']['completion_rate']
    stock_completion = assessment['current_status']['stocks']['completion_rate']
    
    recommendations = []
    
    # ETF补全建议
    if etf_completion < 100:
        recommendations.append({
            'priority': 'P0',
            'category': 'ETF数据补全',
            'current': f"{assessment['current_status']['etf']['total_downloaded']}只",
            'target': '12只宽基ETF',
            'gap': f"{12 - assessment['current_status']['etf']['total_downloaded']}只",
            'method': '使用东财fund_etf_hist_em接口，备选新浪fund_etf_hist_sina',
            'estimated_time': '2-3小时',
            'risk': '东财可能限流，需分批下载'
        })
    
    # 股票数据补全建议
    if stock_completion < 10:
        recommendations.append({
            'priority': 'P1',
            'category': '主板股票数据补全',
            'current': f"{assessment['current_status']['stocks']['total_downloaded']}只",
            'target': '优先300只核心股票',
            'scope': '各行业龙头+成分股',
            'method': '通达信F10 tdxf10_gg_jy逐日资金流',
            'estimated_time': '4-6小时',
            'risk': '逐只下载效率低，需优化批量策略'
        })
    
    # 历史数据补全建议
    recommendations.append({
        'priority': 'P1',
        'category': '历史数据时间扩展',
        'current': '20日',
        'target': '60日',
        'reason': '满足CSCV/PBO审计要求',
        'method': '回溯60日数据，三源交叉验证',
        'estimated_time': '3-4小时',
        'risk': '早期数据可能缺失'
    })
    
    # 接口备份建议
    recommendations.append({
        'priority': 'P2',
        'category': '接口备份机制',
        'current': '单接口依赖',
        'target': '多接口冗余',
        'method': '东财+新浪+通达信三源备份',
        'estimated_time': '1-2小时',
        'risk': '接口变更维护成本'
    })
    
    assessment['recommendations'] = recommendations
    
    # 生成实施步骤
    assessment['completion_plan'] = {
        'phase_1': {
            'name': 'ETF数据补全',
            'tasks': ['补全剩余ETF', '统一格式', '验证数据完整性'],
            'estimated_duration': '3小时'
        },
        'phase_2': {
            'name': '核心股票数据补全',
            'tasks': ['选择300只核心股票', '批量下载资金流', '数据清洗'],
            'estimated_duration': '6小时'
        },
        'phase_3': {
            'name': '历史数据扩展',
            'tasks': ['回溯60日数据', '三源交叉验证', '数据对齐'],
            'estimated_duration': '4小时'
        },
        'phase_4': {
            'name': '接口备份建设',
            'tasks': ['实现多接口切换', '限流检测', '自动重试'],
            'estimated_duration': '2小时'
        }
    }
    
    return assessment

def save_assessment_report(assessment):
    """保存评估报告"""
    report_file = os.path.join(OUTDIR, 'data_assessment_report_offline.json')
    with open(report_file, 'w', encoding='utf-8') as f:
        json.dump(assessment, f, ensure_ascii=False, indent=2)
    
    print(f"\n评估报告已保存到: {report_file}")
    return report_file

def generate_html_report(assessment):
    """生成HTML格式的评估报告"""
    html_content = f"""
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>股票数据下载补全评估报告</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 40px; line-height: 1.6; }}
        .header {{ background: #f5f5f5; padding: 20px; border-radius: 8px; margin-bottom: 30px; }}
        .section {{ margin-bottom: 30px; }}
        .status {{ background: #e8f5e8; padding: 15px; border-radius: 5px; margin-bottom: 20px; }}
        .recommendation {{ background: #fff3cd; padding: 15px; border-radius: 5px; margin-bottom: 15px; border-left: 4px solid #ffc107; }}
        .priority-P0 {{ border-left-color: #dc3545; }}
        .priority-P1 {{ border-left-color: #fd7e14; }}
        .priority-P2 {{ border-left-color: #28a745; }}
        .phase {{ background: #f8f9fa; padding: 15px; border-radius: 5px; margin-bottom: 15px; }}
        table {{ width: 100%; border-collapse: collapse; margin-bottom: 20px; }}
        th, td {{ padding: 10px; text-align: left; border-bottom: 1px solid #ddd; }}
        th {{ background: #f8f9fa; }}
    </style>
</head>
<body>
    <div class="header">
        <h1>股票数据下载补全评估报告</h1>
        <p>生成时间: {pd.Timestamp.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
        <p>工作空间: D:/新建文件夹/2026-12-18-21-58-36</p>
    </div>
    
    <div class="section">
        <h2>当前数据状态</h2>
        <div class="status">
            <h3>ETF数据</h3>
            <p>已下载: {assessment['current_status']['etf']['total_downloaded']}/12 只 (覆盖率: {assessment['current_status']['etf']['completion_rate']:.1f}%)</p>
            <p>已下载代码: {', '.join(assessment['current_status']['etf']['downloaded_codes'])}</p>
        </div>
        
        <div class="status">
            <h3>股票数据</h3>
            <p>已下载: {assessment['current_status']['stocks']['total_downloaded']}/3193 只主板股票 (覆盖率: {assessment['current_status']['stocks']['completion_rate']:.2f}%)</p>
            <p>已下载代码: {', '.join(assessment['current_status']['stocks']['downloaded_codes'])}</p>
        </div>
        
        <div class="status">
            <h3>市场资金流</h3>
            <p>状态: {'可用' if assessment['current_status']['market_flow']['available'] else '不可用'}</p>
            <p>数据量: {assessment['current_status']['market_flow'].get('days', 0)}日</p>
        </div>
    </div>
    
    <div class="section">
        <h2>补全建议</h2>
    """
    
    for i, rec in enumerate(assessment['recommendations'], 1):
        html_content += f"""
        <div class="recommendation priority-{rec['priority']}">
            <h3>{i}. {rec['category']} (优先级: {rec['priority']})</h3>
            <p><strong>当前状态:</strong> {rec['current']}</p>
            <p><strong>目标:</strong> {rec.get('target', 'N/A')}</p>
            <p><strong>差距:</strong> {rec.get('gap', 'N/A')}</p>
            <p><strong>实施方案:</strong> {rec['method']}</p>
            <p><strong>预计时间:</strong> {rec['estimated_time']}</p>
            <p><strong>风险提示:</strong> {rec['risk']}</p>
        </div>
        """
    
    html_content += """
    </div>
    
    <div class="section">
        <h2>实施步骤</h2>
    """
    
    for phase_name, phase_info in assessment['completion_plan'].items():
        html_content += f"""
        <div class="phase">
            <h3>{phase_info['name']}</h3>
            <p><strong>预计时长:</strong> {phase_info['estimated_duration']}</p>
            <p><strong>任务清单:</strong></p>
            <ul>
                {''.join([f'<li>{task}</li>' for task in phase_info['tasks']])}
            </ul>
        </div>
        """
    
    html_content += """
    </div>
    
    <div class="section">
        <h2>注意事项</h2>
        <ul>
            <li>所有数据下载统一保存到D盘，避免使用C盘</li>
            <li>建立多接口备份机制应对限流问题</li>
            <li>60日历史数据是CSCV/PBO审计的最低要求</li>
            <li>主板股票建议优先补充各行业龙头股</li>
            <li>ETF数据需统一格式和字段结构</li>
        </ul>
    </div>
</body>
</html>
    """
    
    html_file = os.path.join(OUTDIR, 'data_assessment_report.html')
    with open(html_file, 'w', encoding='utf-8') as f:
        f.write(html_content)
    
    print(f"HTML报告已保存到: {html_file}")
    return html_file

if __name__ == '__main__':
    print("开始股票数据下载补全评估（离线版）...")
    
    # 分析现有数据
    assessment = analyze_existing_data()
    
    # 生成补全方案
    assessment = generate_completion_plan(assessment)
    
    # 保存报告
    json_file = save_assessment_report(assessment)
    html_file = generate_html_report(assessment)
    
    print("\n=== 评估摘要 ===")
    print(f"ETF覆盖率: {assessment['current_status']['etf']['completion_rate']:.1f}%")
    print(f"股票覆盖率: {assessment['current_status']['stocks']['completion_rate']:.2f}%")
    print(f"建议优先级: {assessment['recommendations'][0]['priority']} - {assessment['recommendations'][0]['category']}")
    print(f"预计总时长: {sum([int(r['estimated_time'].split('-')[0]) for r in assessment['recommendations']])}小时")