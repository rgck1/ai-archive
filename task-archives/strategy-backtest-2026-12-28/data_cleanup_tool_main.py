#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据清理与维护工具 - 主程序
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from data_cleanup_tool import DataCleanupTool

def main():
    """主函数"""
    project_root = "D:/新建文件夹/2026-12-18-21-58-36"
    
    # 创建清理工具
    cleanup_tool = DataCleanupTool(project_root)
    
    # 运行清理分析
    try:
        print("开始数据清理分析...")
        analysis = cleanup_tool.run_cleanup_analysis()
        print(f"分析完成：发现 {analysis['total_candidates']} 个清理候选")
        print(f"建议：{analysis['recommendation']}")
        
        # 显示清理历史
        history = cleanup_tool.get_cleanup_history()
        print(f"\n清理历史：")
        for record in history:
            print(f"- {record['session_id']}: {record['files_cleaned']} 个文件，释放 {record['space_freed_mb']} MB")
        
    except Exception as e:
        print(f"清理分析失败: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()