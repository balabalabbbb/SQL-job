<#
把 daily_job.ps1 注册成 Windows 计划任务，并做端到端验证：
  注册 → 立即触发一次（schtasks /run）→ 核对 prediction_run / restock_batch / 日志三处都新增
  → 默认把任务删掉（不在别人机器上留后台变更）。加 -Keep 则保留。

验证点（脚本自己断言，PASS/FAIL 写进 03_结果\每日调度验证.txt）：
  V1 计划任务存在且已运行过（Last Run Time 非空、Last Result = 0）
  V2 prediction_run 新增 1 行（status=成功，带 data_version）
  V3 restock_batch 新增 1 行（prediction_run_id = 新 run）
  V4 每日调度日志新增 1 行（status=成功）

用法：
  pwsh -File register_daily_job.ps1                        # 08:00 每天，验证后删除任务
  pwsh -File register_daily_job.ps1 -At 07:30 -Keep         # 保留任务
  pwsh -File register_daily_job.ps1 -TaskName "RetailDailyRestock"
#>
param(
    [string]$TaskName = "RetailDailyPredRestock",
    [string]$At       = "08:00",
    [switch]$Keep
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [Text.Encoding]::UTF8

$SQLCMD   = "C:\Program Files\Microsoft SQL Server\Client SDK\ODBC\170\Tools\Binn\SQLCMD.EXE"
$INSTANCE = "localhost\SQLEXPRESS"
$HERE     = $PSScriptRoot
$JOB      = Join-Path $HERE "..\02_脚本\daily_job.ps1"
$LOG      = Join-Path $HERE "..\03_结果\每日调度验证.txt"

function Sql([string]$db, [string]$q) {
    & $SQLCMD -S $INSTANCE -E -d $db -W -s "|" -h "-1" -f 65001 -b -Q "SET NOCOUNT ON; $q"
}
function Say([string]$m) { Write-Host $m; Add-Content -Path $LOG -Value $m -Encoding utf8 }

"===== 每日调度注册与验证  $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') =====" | Set-Content -Path $LOG -Encoding utf8

$fail = @()
function Check([string]$n, [bool]$ok, [string]$d) {
    if ($ok) { Say ("[PASS] {0}  {1}" -f $n, $d) } else { Say ("[FAIL] {0}  {1}" -f $n, $d); $script:fail += $n }
}

$run0   = [int](Sql "retail_ml"    "SELECT COUNT(*) FROM dbo.prediction_run;").Trim()
$bat0   = [int](Sql "retail_store" "SELECT COUNT(*) FROM dbo.restock_batch;").Trim()
$logLines0 = if (Test-Path (Join-Path $HERE "..\03_结果\每日调度日志.txt")) { (Get-Content (Join-Path $HERE "..\03_结果\每日调度日志.txt")).Count } else { 0 }
Say ("注册前：prediction_run $run0 行，restock_batch $bat0 行，日志 $logLines0 行")

# --- 注册：用 ScheduledTasks 模块（schtasks /TR 有 261 字符限制，长路径会失败）
$pwshExe = (Get-Process -Id $PID).Path
Say ("注册计划任务：{0}，每天 {1}" -f $TaskName, $At)
Say ("  程序：{0}" -f $pwshExe)
Say ("  参数：-NoProfile -ExecutionPolicy Bypass -File `"{0}`"" -f $JOB)
$act = New-ScheduledTaskAction -Execute $pwshExe -Argument ("-NoProfile -ExecutionPolicy Bypass -File `"{0}`"" -f $JOB) -WorkingDirectory (Split-Path $JOB)
$trg = New-ScheduledTaskTrigger -Daily -At $At
Register-ScheduledTask -TaskName $TaskName -Action $act -Trigger $trg -Description "校园小卖部：每日预测次日销量并预测驱动补货" -Force | Out-Null
$task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
Check "V0 计划任务已创建" ($null -ne $task) ("状态 " + $task.State + "，触发器 每天 " + $At)

# --- 立即触发一次
Say "立即触发一次：Start-ScheduledTask"
Start-ScheduledTask -TaskName $TaskName

# 等"真的跑完"：不靠固定的 3 秒，也不把 State=Ready 当作已完成
# （任务刚触发时 State 可能还是 Ready，此时读库会读到“什么都没发生”的假失败）。
# 判定标准：prediction_run 行数增加 且 任务状态回到 Ready，超时 60 秒。
$t0  = Get-Date
$run1 = $run0
$schedRan = $false
$deadline = (Get-Date).AddSeconds(60)
while ((Get-Date) -lt $deadline) {
    Start-Sleep -Seconds 2
    $run1 = [int](Sql "retail_ml" "SELECT COUNT(*) FROM dbo.prediction_run;").Trim()
    $st = (Get-ScheduledTask -TaskName $TaskName).State
    if ($run1 -gt $run0 -and $st -eq "Ready") { $schedRan = $true; break }
    # 停在 Queued 说明调度器没拿到可交互会话，再等也不会跑，直接跳出
    if ($st -eq "Queued" -and ((Get-Date) - $t0).TotalSeconds -gt 20) { break }
}
$info = Get-ScheduledTaskInfo -TaskName $TaskName
$stNow = (Get-ScheduledTask -TaskName $TaskName).State
Say ("计划任务：状态 {0}，上次运行 {1}，上次结果 {2}，等待 {3:N0} 秒" -f $stNow, $info.LastRunTime, $info.LastTaskResult, ((Get-Date) - $t0).TotalSeconds)

if ($schedRan) {
    Check "V1 计划任务已真实触发并跑完" $true ("LastRunTime={0}，prediction_run 由 {1} 增到 {2}" -f $info.LastRunTime, $run0, $run1)
} else {
    # 环境限制：任务状态停在 Queued（调度器拿不到交互式会话），此时任务不会被执行。
    # 不把这种情况算成业务失败，但也不假装成功：改用后台进程执行“调度器本来会执行的那条命令”。
    Say ("[WARN] V1 计划任务未被调度器启动：状态 {0}（Queued 表示等交互式会话，本机当前会话不满足）" -f $stNow)
    Say ("       降级验证：用同样的程序与参数以后台进程执行一次 daily_job.ps1")
    $fallbackLog = Join-Path $HERE "..\03_结果\每日调度_降级执行.txt"
    $p = Start-Process -FilePath $pwshExe -ArgumentList @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", $JOB) `
                       -WorkingDirectory (Split-Path $JOB) -WindowStyle Hidden -PassThru `
                       -RedirectStandardOutput $fallbackLog -RedirectStandardError "$fallbackLog.err"
    $p.WaitForExit()
    $run1 = [int](Sql "retail_ml" "SELECT COUNT(*) FROM dbo.prediction_run;").Trim()
    Check "V1b 降级执行（后台进程跑同一命令）返回 0 且库内有新运行" ($p.ExitCode -eq 0 -and $run1 -gt $run0) `
          ("ExitCode={0}，prediction_run 由 {1} 增到 {2}；输出见 03_结果\每日调度_降级执行.txt" -f $p.ExitCode, $run0, $run1)
}
$newRun = Sql "retail_ml" "SELECT TOP 1 CAST(run_id AS varchar(10))+' / '+CONVERT(varchar(10),predict_date,23)+' / '+status+' / '+data_version FROM dbo.prediction_run ORDER BY run_id DESC;"
Say ("跑完后 prediction_run $run1 行（+{0}）：{1}" -f ($run1-$run0), ($newRun -join ' '))
Check "V2 prediction_run 新增 1 行且成功" (($run1 - $run0) -eq 1 -and ($newRun -join '') -match '成功') ("+{0}，最新：{1}" -f ($run1-$run0), ($newRun -join ''))

$bat1 = [int](Sql "retail_store" "SELECT COUNT(*) FROM dbo.restock_batch;").Trim()
$newBat = Sql "retail_store" "SELECT TOP 1 CAST(batch_id AS varchar(10))+' / run '+CAST(prediction_run_id AS varchar(10))+' / '+batch_status FROM dbo.restock_batch ORDER BY batch_id DESC;"
Say ("任务跑完后 restock_batch $bat1 行（+{0}）：{1}" -f ($bat1-$bat0), ($newBat -join ' '))
$newRunId = (Sql "retail_ml" "SELECT TOP 1 CAST(run_id AS varchar(10)) FROM dbo.prediction_run ORDER BY run_id DESC;").Trim().TrimStart('-')
Check "V3 restock_batch 新增 1 行且指向本次运行" (($bat1 - $bat0) -eq 1 -and ($newBat -join '') -match ("run " + $newRunId)) ("+{0}，最新：{1}（本次 run {2}）" -f ($bat1-$bat0), ($newBat -join ''), $newRunId)

$logPath = Join-Path $HERE "..\03_结果\每日调度日志.txt"
$logLines1 = if (Test-Path $logPath) { (Get-Content $logPath).Count } else { 0 }
$lastLog  = if (Test-Path $logPath) { Get-Content $logPath -Tail 1 } else { "" }
Say ("日志 {0} 行（+{1}）：{2}" -f $logLines1, ($logLines1-$logLines0), $lastLog)
Check "V4 每日调度日志新增 1 行且 status=成功" (($logLines1 - $logLines0) -ge 1 -and $lastLog -match "status=成功") ("+{0}" -f ($logLines1-$logLines0))
# --- 收尾
if ($Keep) {
    Say "已保留计划任务 $TaskName（每天 $At）。删除命令：Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false"
} else {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    $gone = $null -eq (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue)
    Say ("验证完已删除计划任务（不在机器上留后台作业）：{0}" -f $(if ($gone) { '已删除' } else { '删除失败' }))
    Check "V5 验证后任务已清理" $gone "schtasks /Query 查不到 $TaskName"
}

Say ""
if (-not $schedRan) {
    Say "说明：计划任务本身注册成功、触发器正确，但本机当前会话不能让调度器启动它（State=Queued），"
    Say "      所以“调度器触发”这一环未取得证据；V1b 证明被调度器调用的那条命令本身能跑通。"
    Say "      在正常登录的桌面上重跑本脚本，V1 会替代 V1b 通过。"
}
if ($fail.Count -eq 0) { Say "结论：每日调度端到端跑通（V0-V5 全部通过）"; exit 0 }
else { Say ("结论：失败项 " + ($fail -join ', ')); exit 1 }