@echo off
chcp 65001 >nul
title 兰州大学校园网自动登录 - 卸载

echo ========================================
echo  兰州大学校园网自动登录 - 卸载
echo ========================================
echo.

set TASK_NAME=LZU_AutoLogin

echo [1/2] 删除计划任务...
schtasks /delete /tn "%TASK_NAME%" /f >nul 2>&1
if %errorlevel% equ 0 (
    echo [OK] 计划任务已删除
) else (
    echo [..] 任务不存在或已删除
)

echo.
echo [2/2] 清理文件...
echo  删除以下文件即可手动完成清理：
echo     %~dp0login_lzu.py
echo     %~dp0LZU_AutoLogin.ps1
echo     %~dp0install.bat
echo     %~dp0uninstall.bat  （就是这个文件）
echo.
echo  直接删除整个文件夹最简单：
echo     rmdir /s "%~dp0"
echo.

echo ========================================
echo  卸载完成！计划任务已删除。
echo  脚本文件保留在文件夹中，如需彻底移除请手动删除。
echo ========================================
timeout /t 5 >nul
