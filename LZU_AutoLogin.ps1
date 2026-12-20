# 登录后运行一次。只有尚未连上 Wi-Fi 时才短暂等待。
param([switch]$Install)

$ErrorActionPreference = 'Stop'
$PythonScript = Join-Path $PSScriptRoot 'login_lzu.py'

function Resolve-LoginPython {
    # 优先使用已安装的解释器，跳过 Windows 商店占位程序。
    $preferred = Join-Path $env:LOCALAPPDATA 'Python\pythoncore-3.14-64\python.exe'
    if (Test-Path -LiteralPath $preferred -PathType Leaf) { return $preferred }

    $launcher = Get-Command py.exe -CommandType Application -ErrorAction SilentlyContinue
    if ($launcher) {
        $exe = & $launcher.Source -3 -c 'import sys; print(sys.executable)'
        if ($LASTEXITCODE -eq 0 -and $exe -and (Test-Path -LiteralPath $exe -PathType Leaf)) {
            return $exe
        }
    }
    foreach ($app in Get-Command python.exe -All -CommandType Application -ErrorAction SilentlyContinue) {
        if ($app.Source -notlike '*\Microsoft\WindowsApps\*') { return $app.Source }
    }
    throw 'No usable Python 3 installation found.'
}

function Install-LoginTask {
    Write-Host "Python: $python"
    & $python $PythonScript --check-config
    if ($LASTEXITCODE -ne 0) {
        throw '请将 config.example.json 复制为 config.json，填写账号、密码和登录域后重试。'
    }

    & $python -c 'import playwright.sync_api'
    if ($LASTEXITCODE -ne 0) {
        & $python -m pip install playwright
        if ($LASTEXITCODE -ne 0) { throw 'Installing Python dependencies failed.' }
    }
    $testBrowser = 'from playwright.sync_api import sync_playwright; p=sync_playwright().start(); b=p.chromium.launch(headless=True); b.close(); p.stop()'
    & $python -c $testBrowser
    if ($LASTEXITCODE -ne 0) {
        & $python -m playwright install chromium
        if ($LASTEXITCODE -ne 0) { throw 'Installing Chromium failed.' }
        & $python -c $testBrowser
        if ($LASTEXITCODE -ne 0) { throw 'Chromium launch failed.' }
    }

    $user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
    $arguments = '"{0}" --silent' -f $PythonScript
    # 已配置正确的任务无需重复注册。
    $old = Get-ScheduledTask -TaskPath '\' -TaskName 'LZU_AutoLogin' -ErrorAction SilentlyContinue
    if ($old -and $old.Settings.Enabled -and $old.Actions.Count -eq 1 -and
        $old.Actions[0].Execute -eq $pythonw -and
        $old.Actions[0].Arguments -eq $arguments -and
        $old.Principal.UserId -in $user, $env:USERNAME -and
        $old.Triggers.Count -eq 1 -and $old.Triggers[0].Enabled -and
        $old.Triggers[0].CimClass.CimClassName -eq 'MSFT_TaskLogonTrigger' -and
        $old.Triggers[0].UserId -in $null, '', $user, $env:USERNAME -and
        $old.Triggers[0].Delay -eq 'PT15S' -and $old.Settings.StartWhenAvailable -and
        -not $old.Settings.DisallowStartIfOnBatteries -and -not $old.Settings.StopIfGoingOnBatteries) {
        Write-Host '环境检查通过，现有登录任务已启用，无需重复安装。'
        return
    }
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
    $trigger.Delay = 'PT15S'
    $action = New-ScheduledTaskAction -Execute $pythonw -Argument $arguments
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 5)
    $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName 'LZU_AutoLogin' -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null
    Write-Host '已安装。当前用户登录 Windows 15 秒后运行一次，使用电池时也可启动。'
}

if (-not (Test-Path -LiteralPath $PythonScript -PathType Leaf)) { throw 'Missing login_lzu.py' }
$python = Resolve-LoginPython
$pythonw = Join-Path (Split-Path -Parent $python) 'pythonw.exe'
if (-not (Test-Path -LiteralPath $pythonw -PathType Leaf)) { throw 'Missing pythonw.exe' }
if ($Install) {
    Install-LoginTask
    exit 0
}

# 兼容手动运行此脚本的用法。计划任务本身直接启动 pythonw.exe。
$proc = Start-Process -FilePath $pythonw -ArgumentList ('"{0}" --silent' -f $PythonScript) -Wait -PassThru -WindowStyle Hidden
exit $proc.ExitCode
