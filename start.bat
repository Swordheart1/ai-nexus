@echo off
chcp 65001 >nul
title AI Nexus - 跨平台 AI 协作中枢

echo ========================================================
echo          🌐 AI Nexus - 跨平台 AI 协作中枢
echo ========================================================
echo.
echo 正在检查环境并启动服务...
echo.

cd /d "%~dp0"

python run.py %*

if errorlevel 1 (
    echo.
    echo [错误] 启动失败，请检查 Python 环境及依赖是否已安装：
    echo pip install -r requirements.txt
    echo.
    pause
)
