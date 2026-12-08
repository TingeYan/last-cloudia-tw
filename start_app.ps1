param(
    [int]$Port = 8080,
    [switch]$SyncFirst
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

if ($SyncFirst) {
    Write-Host "正在執行資料同步腳本..." -ForegroundColor Cyan
    python "$Root\scripts\sync_data.py"
}

Write-Host "正在啟動《最後的克勞迪亞》攻略 PWA 本機伺服器：http://localhost:$Port" -ForegroundColor Green
Write-Host "按 Ctrl+C 可停止伺服器。" -ForegroundColor Gray
python -m http.server $Port --bind 127.0.0.1
