# 微信定时扫库 · Windows 计划任务
# 用法：
#   powershell -ExecutionPolicy Bypass -File scripts/wechat_schedule.ps1 `
#     -Register -Frequency Weekly -Time "09:00" -Stack personal `
#     -Out "<客户库>\私人来源\微信扫描" -Consent "<客户库>\私人来源清单.md"
#   powershell -ExecutionPolicy Bypass -File scripts/wechat_schedule.ps1 -Remove
#   powershell -ExecutionPolicy Bypass -File scripts/wechat_schedule.ps1 -RunNow ...
#
# 前提：微信栈的 API 已启动（start-stack.ps1）；本脚本只负责定时调用扫库。

param(
    [switch]$Register,
    [switch]$Remove,
    [switch]$RunNow,
    [ValidateSet("Daily", "Weekly")] [string]$Frequency = "Weekly",
    [string]$Time = "09:00",
    [ValidateSet("personal", "ico")] [string]$Stack = "personal",
    [string]$Out = "",
    [string]$Consent = "",
    [string]$TaskName = "WeChatScan",
    [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
$Skill = Split-Path -Parent $PSScriptRoot
$Scan = Join-Path $PSScriptRoot "wechat_scan.py"

if (-not (Test-Path $Scan)) { throw "找不到扫库脚本：$Scan" }
if (-not $Out) { throw "必须给 -Out（客户库里的私人来源目录），例如 <客户库>\私人来源\微信扫描" }
if (-not $Consent) { throw "必须给 -Consent（私人来源清单.md 的路径）" }
if (-not (Test-Path $Consent)) { throw "找不到同意记录：$Consent（先写私人来源清单.md）" }

$consentText = Get-Content -Raw -Encoding UTF8 $Consent
if ($consentText -notmatch "微信" -or $consentText -notmatch "同意") {
    throw "同意记录里没有『微信』和『同意』，拒绝安排扫库。"
}

$scanArgs = @($Scan, "--stack", $Stack, "--out", $Out, "--consent", $Consent, "--apply")
$quoted = $scanArgs | ForEach-Object { '"' + $_ + '"' }
$argLine = $quoted -join " "

if ($RunNow) {
    & $Python $scanArgs
    exit $LASTEXITCODE
}

if ($Remove) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "已删除计划任务：$TaskName"
    exit 0
}

if (-not $Register) {
    Write-Host "预览：将注册计划任务 $TaskName"
    Write-Host "  频率：$Frequency $Time"
    Write-Host "  命令：$Python $argLine"
    Write-Host "执行需加 -Register；删除用 -Remove；立即跑一次用 -RunNow。"
    exit 0
}

$action = New-ScheduledTaskAction -Execute $Python -Argument $argLine -WorkingDirectory $Skill
if ($Frequency -eq "Daily") {
    $trigger = New-ScheduledTaskTrigger -Daily -At $Time
} else {
    $trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday -At $Time
}
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings `
    -Description "按需/定时扫微信客户候选（只建索引，不搬原文）" -Force | Out-Null
Write-Host "已注册计划任务：$TaskName（$Frequency $Time）"
Write-Host "提醒：到点前确保微信栈 API 已启动；否则扫库会明确报错，不会静默扫错。"
