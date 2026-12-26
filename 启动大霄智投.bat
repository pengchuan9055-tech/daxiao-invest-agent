@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 大霄智投 · 价值投资实时智能体

echo ========================================================
echo    大霄智投 · 学习李大霄投资战略 + 实时联网智能体
echo ========================================================

if "%1"=="--web" (
    echo [模式] Web 浏览器模式启动中...
    python "%~dp0daxiao_agent\run_web.py"
) else (
    echo [模式] 桌面窗口模式启动中（也可加 --web 参数使用浏览器）...
    python "%~dp0daxiao_agent\run_desktop.py"
)

pause
