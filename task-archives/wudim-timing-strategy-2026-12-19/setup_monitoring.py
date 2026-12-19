#!/usr/bin/env python3
"""
五维择时策略参数监控设置脚本
设置自动化监控和提醒
"""

import os
import json
import subprocess
from datetime import datetime

def setup_monitoring():
    """设置监控"""
    print("=== 五维择时策略参数监控系统设置 ===")
    
    # 创建监控目录
    monitor_dir = "output/wudim_data/monitoring"
    os.makedirs(monitor_dir, exist_ok=True)
    
    # 创建配置文件
    config = {
        "monitoring_schedule": {
            "daily_check": "16:30",
            "weekly_review": "09:00",
            "monthly_deep_dive": "01:00"
        },
        "alert_settings": {
            "email_notifications": False,
            "critical_alerts_only": True,
            "alert_threshold": 0.8
        },
        "performance_targets": {
            "sharpe_ratio": {"target": 0.7, "warning": 0.5, "critical": 0.3},
            "annual_return": {"target": 0.1, "warning": 0.05, "critical": 0.0},
            "max_drawdown": {"target": -0.2, "warning": -0.25, "critical": -0.3},
            "win_rate": {"target": 0.5, "warning": 0.45, "critical": 0.4},
            "trades_per_year": {"target": 20, "warning": 10, "critical": 5}
        },
        "risk_management": {
            "max_consecutive_losses": 3,
            "max_drawdown_limit": -0.25,
            "position_adjustment": True
        }
    }
    
    with open(f"{monitor_dir}/monitoring_config.json", "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)
    
    print(f"✅ 监控配置文件已创建: {monitor_dir}/monitoring_config.json")
    
    # 创建启动脚本
    create_startup_scripts()
    
    # 创建示例监控报告
    create_sample_report()
    
    print("\n=== 监控系统设置完成 ===")
    print("📋 每日监控: python parameter_monitor.py")
    print("📋 周度监控: python weekly_parameter_monitor.py")
    print("📋 配置文件: monitoring/monitoring_config.json")
    print("📋 示例报告: monitoring/sample_report.json")

def create_startup_scripts():
    """创建启动脚本"""
    
    # Windows批处理脚本
    batch_script = """@echo off
echo 启动五维择时策略参数监控...
cd /d "%~dp0"

echo [%date% %time%] 开始每日参数监控 >> monitoring.log
python parameter_monitor.py
echo [%date% %time%] 每日参数监控完成 >> monitoring.log

echo [%date% %time%] 开始周度参数监控 >> monitoring.log
python weekly_parameter_monitor.py
echo [%date% %time%] 周度参数监控完成 >> monitoring.log

echo 监控完成！
pause
"""
    
    with open("start_monitoring.bat", "w", encoding="utf-8") as f:
        f.write(batch_script)
    
    # PowerShell脚本
    ps_script = """# 五维择时策略参数监控启动脚本
Write-Host "启动五维择时策略参数监控..." -ForegroundColor Green

# 设置路径
$scriptPath = Split-Path -Parent $MyInvocation.MyCommand.Definition
Set-Location $scriptPath

# 记录日志
function Log-Message {
    param($message)
    $timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    "[$timestamp] $message" | Out-File -Append -FilePath "monitoring.log"
}

# 执行监控
Log-Message "开始每日参数监控"
python parameter_monitor.py
Log-Message "每日参数监控完成"

Log-Message "开始周度参数监控"
python weekly_parameter_monitor.py
Log-Message "周度参数监控完成"

Write-Host "监控完成！" -ForegroundColor Green
"""
    
    with open("start_monitoring.ps1", "w", encoding="utf-8") as f:
        f.write(ps_script)
    
    print("✅ 启动脚本已创建:")
    print("   - start_monitoring.bat (Windows批处理)")
    print("   - start_monitoring.ps1 (PowerShell)")

def create_sample_report():
    """创建示例监控报告"""
    
    sample_report = {
        "report_type": "daily_parameter_monitor",
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "summary": {
            "overall_status": "good",
            "performance_alerts": 1,
            "parameter_sensitivity": "low",
            "sample_stability": "stable",
            "recommendations": ["继续保持当前参数配置"]
        },
        "performance_metrics": {
            "sharpe_ratio": 0.738,
            "annual_return": 0.1295,
            "max_drawdown": -0.2073,
            "win_rate": 0.5328,
            "trades": 21
        },
        "alerts": [
            {
                "type": "info",
                "metric": "sharpe_ratio",
                "value": 0.738,
                "threshold": 0.7,
                "message": "夏普比率正常，表现良好"
            }
        ],
        "recommendations": [
            "策略表现良好，继续保持当前参数配置",
            "建议定期检查市场环境变化",
            "关注样本外表现稳定性"
        ],
        "next_steps": [
            "继续监控策略运行状态",
            "准备下周参数评估",
            "关注市场风格变化"
        ]
    }
    
    monitor_dir = "output/wudim_data/monitoring"
    with open(f"{monitor_dir}/sample_report.json", "w", encoding="utf-8") as f:
        json.dump(sample_report, f, indent=2, ensure_ascii=False)
    
    print(f"✅ 示例报告已创建: {monitor_dir}/sample_report.json")

def main():
    """主函数"""
    print("五维择时策略参数监控系统")
    print("=" * 40)
    
    setup_monitoring()
    
    print("\n🎉 监控系统设置完成！")
    print("\n📖 使用说明:")
    print("1. 每日监控: 运行 parameter_monitor.py")
    print("2. 周度监控: 运行 weekly_parameter_monitor.py")
    print("3. 双击 start_monitoring.bat 启动完整监控")
    print("4. 查看监控报告: monitoring/ 目录下的 JSON 文件")

if __name__ == "__main__":
    main()