<#
每日补货作业（自然语言→SQL、预测→补货闭环的“每天跑一次”入口）

一次运行做三件事：
  1) 调 week16 的 train_predict.py：读 retail_ml.dbo.feature_dataset → 训练 → 预测次日销量
     → 写 prediction_run（运行记录）+ prediction_result（10 个商品）
  2) 取刚写入的 run_id，调 retail_store.dbo.usp_restock_from_prediction：按实时库存算应补量
     → 写 restock_batch / restock_order / inventory / inventory_adjustment / restock_feedback
  3) 把运行信息追加到 03_结果\每日调度日志.txt（时间、run_id、预测日、批次、入库件数、状态）
失败也写日志（status=失败 + error），不吞错——退出码非 0，计划任务的“上次结果”能看到。

用法：
  pwsh -File daily_job.ps1
  pwsh -File daily_job.ps1 -PythonExe "C:\path\python.exe" -OutDir "D:\tmp\pred"
#>
param(
    [string]$PythonExe = "",
    [string]$OutDir    = ""
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [Text.Encoding]::UTF8

$SQLCMD   = "C:\Program Files\Microsoft SQL Server\Client SDK\ODBC\170\Tools\Binn\SQLCMD.EXE"
$INSTANCE = "localhost\SQLEXPRESS"
$HERE     = $PSScriptRoot
$TRAIN    = Join-Path $HERE "..\..\week16\02_脚本\train_predict.py"
$OUT      = Join-Path $HERE "..\03_结果"
New-Item -ItemType Directory -Force -Path $OUT | Out-Null
$LOG      = Join-Path $OUT "每日调度日志.txt"
if (-not $OutDir) { $OutDir = Join-Path $OUT ("每日_{0}" -f (Get-Date -Format 'yyyyMMdd_HHmmss')) }

function Sql([string]$db, [string]$q) {
    & $SQLCMD -S $INSTANCE -E -d $db -W -s "|" -h "-1" -f 65001 -b -Q "SET NOCOUNT ON; $q"
}
function Find-Python {
    if ($PythonExe) { if (Test-Path $PythonExe) { return $PythonExe } else { throw "指定的 python 不存在：$PythonExe" } }
    $cand = @()
    $cand += Get-ChildItem "$env:LOCALAPPDATA\Doubao\User Data\sandbox_runtime\bases\*\python\python.exe" -ErrorAction SilentlyContinue
    $cand += Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe" -ErrorAction SilentlyContinue
    if ($cand.Count -gt 0) { return $cand[0].FullName }
    throw "找不到 python.exe，请用 -PythonExe 指定"
}

$t0   = Get-Date
$line = "{0} | " -f $t0.ToString('yyyy-MM-dd HH:mm:ss')
$ok   = $true
$runId = ""
$pd    = ""
$batch = ""
$entry = ""

try {
    $py = Find-Python
    $trainOut = & $py $TRAIN --out-dir $OutDir 2>&1
    $trainOut | Select-Object -Last 6 | ForEach-Object { Write-Host $_ }
    if ($LASTEXITCODE -ne 0) { throw "train_predict.py 退出码 $LASTEXITCODE" }

    $runId = (Sql "retail_ml" "SELECT CAST(MAX(run_id) AS varchar(10)) FROM dbo.prediction_run WHERE status='成功';").Trim()
    $pd    = (Sql "retail_store" "SELECT CONVERT(varchar(10), MAX(predict_date), 23) FROM dbo.vw_valid_prediction_run WHERE rn_latest=1 AND run_id=$runId;").Trim()
    if ($pd -notmatch '^\d{4}-\d{2}-\d{2}$') { throw "取不到本次运行的有效预测日（run_id=$runId）" }

    $res = & $SQLCMD -S $INSTANCE -E -d retail_store -W -s "|" -h "-1" -f 65001 -b -Q `
        "SET NOCOUNT ON; EXEC dbo.usp_restock_from_prediction @predict_date='$pd', @operator_id=1;"
    if ($LASTEXITCODE -ne 0) { throw "补货过程失败（退出码 $LASTEXITCODE）" }
    $res | Where-Object { $_ -match '^\d+\|\d+\|\d+\|' } | ForEach-Object {
        $p = $_.Split('|'); $batch = $p[0]; $entry = $p[2]
    }
    $line += "status=成功 | run_id=$runId | predict_date=$pd | restock_batch=$batch | 入库商品数=$entry | out=$OutDir"
}
catch {
    $ok = $false
    $line += ("status=失败 | run_id={0} | predict_date={1} | error={2}" -f $runId, $pd, ($_.Exception.Message -replace '\s+', ' '))
    Write-Host $line
}

Add-Content -Path $LOG -Value $line -Encoding utf8
Write-Host $line
Write-Host ("日志：{0}" -f $LOG)
if (-not $ok) { exit 1 }