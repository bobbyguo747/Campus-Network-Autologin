@echo off
setlocal
chcp 65001 >nul
title 兰州大学校园网自动登录 - 安装
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "%~dp0LZU_AutoLogin.ps1" -Install
if errorlevel 1 (
    echo [错误] 安装失败，请查看上方信息。
    pause
    exit /b 1
)
echo 仅在 LZU 或 iLZU 下尝试登录，已联网则退出。日志为 login_lzu.log。
timeout /t 5 >nul 2>&1
exit /b 0
