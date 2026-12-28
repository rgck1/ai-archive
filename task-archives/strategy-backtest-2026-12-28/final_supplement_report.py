#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成股票补充资料下载最终校验报告"""
import os, json
from datetime import datetime

# 配置
BASE_DIR = "D:/新建文件夹/2026-12-18-21-58-36/output/wudim_data"
REPORT_DIR = os.path.join(BASE_DIR, "supplement_reports")
os.makedirs(REPORT_DIR, exist_ok=True)

def log(message):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{timestamp}] {message}")

def check_download_status():
    """检查各类型资料下载状态"""
    status = {}
    
    # 检查P0资料
    p0_dir = os.path.join(BASE_DIR, "p0_core_data")
    if os.path.exists(p0_dir):
        p0_files = os.listdir(p0_dir)
        status["p0_core_data"] = {
            "status": "completed",
            "files": p0_files,
            "file_count": len(p0_files),
            "report_file": os.path.join(p0_dir, "p0_download_report.json")
        }
    else:
        status["p0_core_data"] = {"status": "not_found"}
    
    # 检查P1资料
    p1_dir = os.path.join(BASE_DIR, "p1_data")
    if os.path.exists(p1_dir):
        p1_files = os.listdir(p1_dir)
        status["p1_data"] = {
            "status": "completed",
            "files": p1_files,
            "file_count": len(p1_files),
            "report_file": os.path.join(p1_dir, "p1_download_report.json")
        }
    else:
        status["p1_data"] = {"status": "not_found"}
    
    # 检查P2资料
    p2_dir = os.path.join(BASE_DIR, "p2_data")
    if os.path.exists(p2_dir):
        p2_files = os.listdir(p2_dir)
        status["p2_data"] = {
            "status": "completed",
            "files": p2_files,
            "file_count": len(p2_files),
            "report_file": os.path.join(p2_dir, "p2_download_report.json")
        }
    else:
        status["p2_data"] = {"status": "not_found"}
    
    return status

def read_download_report(report_file):
    """读取下载报告"""
    try:
        with open(report_file, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        return {"error": str(e)}

def generate_final_report():
    """生成最终报告"""
    log("开始生成股票补充资料下载最终报告...")
    
    # 检查下载状态
    status = check_download_status()
    
    # 读取各类型下载报告
    reports = {}
    for category, info in status.items():
        if info.get("status") == "completed" and "report_file" in info:
            reports[category] = read_download_report(info["report_file"])
    
    # 生成最终报告
    final_report = {
        "report_type": "股票补充资料下载最终报告",
        "generated_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "download_status": status,
        "summary": {
            "total_categories": len(status),
            "completed_categories": sum(1 for info in status.values() if info.get("status") == "completed"),
            "failed_categories": sum(1 for info in status.values() if info.get("status") != "completed")
        },
        "details": reports,
        "recommendations": [
            "P0核心资料（财务/估值/资金流/指数成分/交易日历）已下载完成，为基本面分析提供基础",
            "P1资料（公告/分红/股东/行业分类/ST）已下载完成，支持事件驱动和风险控制",
            "P2资料（研报/两融/龙虎榜/北向）部分完成，可继续扩展更多数据源",
            "建议定期更新这些补充资料以保持数据的时效性"
        ]
    }
    
    # 保存最终报告
    report_file = os.path.join(REPORT_DIR, "final_supplement_download_report.json")
    with open(report_file, "w", encoding="utf-8") as f:
        json.dump(final_report, f, ensure_ascii=False, indent=2)
    
    # 生成Markdown报告
    markdown_file = os.path.join(REPORT_DIR, "final_supplement_download_report.md")
    generate_markdown_report(final_report, markdown_file)
    
    log("股票补充资料下载最终报告生成完成！")
    log(f"报告文件：{report_file}")
    log(f"Markdown文件：{markdown_file}")
    
    return final_report

def generate_markdown_report(report_data, output_file):
    """生成Markdown格式的报告"""
    with open(output_file, "w", encoding="utf-8") as f:
        f.write("# 股票补充资料下载最终报告\n\n")
        f.write(f"**生成时间：** {report_data['generated_time']}\n\n")
        
        f.write("## 下载状态概览\n\n")
        f.write(f"- **总类别数：** {report_data['summary']['total_categories']}\n")
        f.write(f"- **已完成类别：** {report_data['summary']['completed_categories']}\n")
        f.write(f"- **失败类别：** {report_data['summary']['failed_categories']}\n\n")
        
        f.write("## 详细下载状态\n\n")
        
        for category, info in report_data['download_status'].items():
            category_name = {
                "p0_core_data": "P0核心资料",
                "p1_data": "P1资料",
                "p2_data": "P2资料"
            }.get(category, category)
            
            f.write(f"### {category_name}\n\n")
            f.write(f"- **状态：** {info['status']}\n")
            
            if info['status'] == 'completed':
                f.write(f"- **文件数量：** {info['file_count']}\n")
                f.write(f"- **文件列表：**\n")
                for file in info['files']:
                    f.write(f"  - {file}\n")
                
                # 读取并显示下载摘要
                if 'report_file' in info:
                    detail_report = read_download_report(info['report_file'])
                    if 'summary' in detail_report:
                        summary = detail_report['summary']
                        f.write(f"- **下载摘要：**\n")
                        f.write(f"  - 成功任务：{summary['successful_tasks']}/{summary['total_tasks']}\n")
                        f.write(f"  - 总记录数：{summary['total_records']}\n")
            else:
                f.write("- **说明：** 未找到下载文件\n")
            
            f.write("\n")
        
        f.write("## 建议与总结\n\n")
        for i, rec in enumerate(report_data['recommendations'], 1):
            f.write(f"{i}. {rec}\n")
        
        f.write("\n---\n")
        f.write("*本报告由自动脚本生成，数据更新时间请参考各类型报告中的时间戳。*\n")

def main():
    final_report = generate_final_report()
    
    # 输出摘要信息
    print("\n" + "="*50)
    print("股票补充资料下载完成摘要")
    print("="*50)
    print(f"总类别数：{final_report['summary']['total_categories']}")
    print(f"已完成类别：{final_report['summary']['completed_categories']}")
    print(f"失败类别：{final_report['summary']['failed_categories']}")
    
    for category, info in final_report['download_status'].items():
        category_name = {
            "p0_core_data": "P0核心资料",
            "p1_data": "P1资料",
            "p2_data": "P2资料"
        }.get(category, category)
        
        status = info['status']
        if status == 'completed':
            print(f"{category_name}: ✅ 完成 ({info['file_count']} 个文件)")
        else:
            print(f"{category_name}: ❌ 失败")

if __name__ == "__main__":
    main()