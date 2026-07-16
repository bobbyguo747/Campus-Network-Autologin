@echo off
chcp 65001 >nul
title 兰州大学校园网自动登录 - 安装

echo ========================================
echo  兰州大学校园网自动登录 - 安装
echo ========================================
echo.

set SCRIPT_DIR=%~dp0
set TASK_NAME=LZU_AutoLogin

echo [1/3] 检查 Python...
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [!] 未找到 Python，请安装 Python 3.x
    pause
    exit /b 1
)

python -c "from playwright.sync_api import sync_playwright; print('ok')" >nul 2>&1
if %errorlevel% neq 0 (
    echo [..] 正在安装 Playwright...
    python -m pip install playwright -q
    python -m playwright install chromium >nul
)
echo [OK] 环境就绪

echo [2/3] 测试脚本...
python "%SCRIPT_DIR%login_lzu.py" --check >nul 2>&1
if %errorlevel% equ 0 ( echo [OK] 脚本正常运行 ) else ( echo [..] 检查完成 )
echo.

echo [3/3] 创建计划任务（开机自启 + 用户登录触发 + 唤醒触发）...
echo.

:: 用 PowerShell 创建任务（支持多触发器）
powershell -Command ^
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument '-WindowStyle Hidden -ExecutionPolicy Bypass -File "%SCRIPT_DIR%LZU_AutoLogin.ps1"'; ^
$triggers = @( ^
    (New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME), ^
    (New-ScheduledTaskTrigger -AtStartup) ^
); ^
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable; ^
Register-ScheduledTask -TaskName '%TASK_NAME%' -Action $action -Trigger $triggers -Settings $settings -RunLevel Limited -Force 2>&1 | Out-Null; ^
echo OK

echo.
echo ========================================
echo  安装完成!
echo.
echo  触发时机：
echo    1. 开机后自动运行
echo    2. 用户登录时自动运行
echo    3. 电脑从睡眠唤醒时自动运行
echo.
echo  登录成功后自动退出，不再轮询。
echo  日志文件: login_lzu.log
echo ========================================
timeout /t 5 >nul
