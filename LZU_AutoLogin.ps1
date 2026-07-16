<#
.SYNOPSIS
兰州大学校园网自动登录 — 一次性检测 + 触发认证

.DESCRIPTION
检测当前 WiFi 是否为 LZU / iLZU，是则调用 login_lzu.py 完成认证。
成功后即退出，不循环轮询。由 Windows 计划任务在开机和 WiFi 连接事件时触发。

用法:
  PowerShell .\LZU_AutoLogin.ps1          # 单次运行，登录成功即退出
#>

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$LogFile = Join-Path $ScriptDir "login_lzu.log"
$PythonScript = Join-Path $ScriptDir "login_lzu.py"

function Write-Log {
    param([string]$Message)
    $time = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    "$time $Message" | Out-File -FilePath $LogFile -Append -Encoding utf8
    Write-Host "$time $Message"
}

function Get-CurrentSSID {
    try {
        $wlans = netsh wlan show interfaces
        foreach ($line in $wlans) {
            if ($line -match "^\s*SSID\s*:\s*(.+)") {
                return $matches[1].Trim()
            }
        }
    } catch {
        return $null
    }
    return $null
}

function Invoke-Login {
    Write-Log "starting login..."
    try {
        $proc = Start-Process -FilePath "python" -ArgumentList "`"$PythonScript`" --force" `
            -NoNewWindow -Wait -PassThru -RedirectStandardOutput "$env:TEMP\lzu_out.txt" -RedirectStandardError "$env:TEMP\lzu_err.txt"
        $output = Get-Content "$env:TEMP\lzu_out.txt" -Raw
        $errors = Get-Content "$env:TEMP\lzu_err.txt" -Raw
        if ($output) { Write-Log $output.Trim() }
        if ($errors) { Write-Log "stderr: $($errors.Trim())" }
        if ($proc.ExitCode -eq 0) {
            Write-Log "login OK"
            return $true
        } else {
            Write-Log "login failed (exit $($proc.ExitCode))"
            return $false
        }
    } catch {
        Write-Log "failed to run login script: $_"
        return $false
    }
}

# ── 主逻辑：一次检测，运行完毕即退出 ──

Write-Log "=== LZU AutoLogin ==="

$ssid = Get-CurrentSSID
Write-Log "SSID: '$ssid'"

if ($ssid -ne "LZU" -and $ssid -ne "iLZU") {
    Write-Log "not campus network, exit"
    exit 0
}

# 检测是否能联网
try {
    $req = [System.Net.WebRequest]::Create("http://www.baidu.com")
    $req.Timeout = 5000
    $req.AllowAutoRedirect = $false
    $resp = $req.GetResponse()
    $redirected = $resp.ResponseUri.Host -match "10\.10\.0\.166"
    $resp.Close()
    if (-not $redirected -and $resp.StatusCode -eq 200) {
        Write-Log "already online, exit"
        exit 0
    }
    Write-Log "redirected to auth portal, logging in..."
} catch {
    Write-Log "network unreachable, attempting login..."
}
Invoke-Login
exit 0
