@echo off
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
