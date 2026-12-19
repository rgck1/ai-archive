# 五维择时策略参数监控启动脚本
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
