<#
并发压测：验证 usp_restock_from_prediction 的 UPDLOCK, HOLDLOCK 与幂等在两会话下真实生效

为什么每次压测先跑一次预测：
  幂等键是 (prediction_run_id, product_id)。同一个 run 补过一次之后，再补就只会“跳过”，
  测不出锁等待和重复加库存。所以脚本先调 train_predict.py 生成一次新运行（run 号递增、
  旧记录保留），再拿这次运行做压测。

实验 A（锁等待）
  会话 X：BEGIN TRAN → 对 inventory 的 P0004 取 UPDLOCK, HOLDLOCK → WAITFOR 8 秒 → ROLLBACK
  会话 Y：X 持锁 3 秒后调用补货过程并计时。若耗时 ≈5 秒（被挡住），说明过程里的 UPDLOCK
          读真的在等别人持有的锁，并发补货被串行化，而不是“设计上写了但没生效”。

实验 B（双会话同跑只入一次）
  先把 P0009 库存再压到 0（need = 预测 1 + 安全 10 = 11），同时启动两个补货会话；
  两个会话都会算出 need=11，但幂等保护必须让它们全部跳过：不新增补货单、库存不变、
  两个批次都正常提交（0 件）。

库存预置与还原都写 inventory_adjustment（reason 以“并发压测”开头）。
脚本在开头记录 10 个商品的库存快照，结束时逐个还原并断言“全部回到快照值”，
因此业务数据净变化为 0，check_restock_loop.py 的库存对账仍然成立。

用法：
  pwsh -File 并发压测.ps1
  pwsh -File 并发压测.ps1 -PythonExe "C:\path\to\python.exe"
#>
param(
    [string]$PythonExe = ""
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [Text.Encoding]::UTF8

$SQLCMD   = "C:\Program Files\Microsoft SQL Server\Client SDK\ODBC\170\Tools\Binn\SQLCMD.EXE"
$INSTANCE = "localhost\SQLEXPRESS"
$HERE     = $PSScriptRoot
$TRAIN    = Join-Path $HERE "..\..\week16\02_脚本\train_predict.py"
$OUT      = Join-Path $HERE "..\03_结果"
New-Item -ItemType Directory -Force -Path $OUT | Out-Null
$LOG      = Join-Path $OUT "并发压测记录.txt"
$TMP      = Join-Path $env:TEMP ("conc_" + [guid]::NewGuid().ToString("N").Substring(0, 8))
New-Item -ItemType Directory -Force -Path $TMP | Out-Null

function Sql([string]$db, [string]$q) {
    & $SQLCMD -S $INSTANCE -E -d $db -W -s "|" -h "-1" -f 65001 -b -Q "SET NOCOUNT ON; $q"
}
function Say([string]$m) {
    Write-Host $m
    Add-Content -Path $LOG -Value $m -Encoding utf8
}
function Find-Python {
    if ($PythonExe) { if (Test-Path $PythonExe) { return $PythonExe } else { throw "指定的 python 不存在：$PythonExe" } }
    $cand = @()
    $cand += Get-ChildItem "$env:LOCALAPPDATA\Doubao\User Data\sandbox_runtime\bases\*\python\python.exe" -ErrorAction SilentlyContinue
    $cand += Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe" -ErrorAction SilentlyContinue
    if ($cand.Count -gt 0) { return $cand[0].FullName }
    throw "找不到 python.exe，请用 -PythonExe 指定"
}

"===== 并发压测  $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') =====" | Set-Content -Path $LOG -Encoding utf8

$fail = @()
function Check([string]$name, [bool]$ok, [string]$detail) {
    if ($ok) { Say ("[PASS] {0}  {1}" -f $name, $detail) }
    else     { Say ("[FAIL] {0}  {1}" -f $name, $detail); $script:fail += $name }
}

# ---------------------------------------------------------------- 0. 生成一次新的预测运行
$py = Find-Python
$predOut = Join-Path $TMP "pred"
Say "0) 生成新预测运行（保证本次压测用的 run 还没补过货）"
$trainLog = & $py $TRAIN --out-dir $predOut 2>&1
$trainLog | Select-Object -Last 4 | ForEach-Object { Say ("   " + $_) }
if ($LASTEXITCODE -ne 0) { throw "train_predict.py 运行失败" }

$runId = [int](Sql "retail_ml" "SELECT MAX(run_id) FROM dbo.prediction_run WHERE status='成功';").Trim()
$PredictDate = (Sql "retail_store" "SELECT MAX(predict_date) FROM dbo.vw_valid_prediction_run WHERE rn_latest=1 AND run_id=$runId;").Trim()
Say ("   本次压测依据：run_id=$runId，预测日 $PredictDate")

# ---------------------------------------------------------------- 1. 库存快照
$snap = @{}
foreach ($row in (Sql "retail_store" "SELECT product_id+'='+CAST(quantity AS varchar(10)) FROM dbo.inventory ORDER BY product_id;")) {
    $kv = $row.Split('='); $snap[$kv[0]] = [int]$kv[1]
}
$total0 = ($snap.Values | Measure-Object -Sum).Sum
$ord0   = [int](Sql "retail_store" "SELECT COUNT(*) FROM dbo.restock_order;").Trim()
$bat0   = [int](Sql "retail_store" "SELECT ISNULL(MAX(batch_id),0) FROM dbo.restock_batch;").Trim()
Say ("1) 库存快照：合计 $total0（P0004=$($snap['P0004'])，P0009=$($snap['P0009'])，P0005=$($snap['P0005'])）；补货单 $ord0 张，批次 $bat0 个")

# ---------------------------------------------------------------- 2. 预置库存：让两个商品真的“缺货”
$p4 = $snap['P0004']; $p9 = $snap['P0009']
$prep = Join-Path $TMP "prep.sql"
@"
USE retail_store;
BEGIN TRANSACTION;
DECLARE @b4 INT, @b9 INT;
SELECT @b4 = quantity FROM dbo.inventory WHERE product_id = 'P0004';
UPDATE dbo.inventory SET quantity = @b4 - 84, last_updated = SYSDATETIME(), last_updated_by = 1 WHERE product_id = 'P0004';
INSERT INTO dbo.inventory_adjustment (product_id, adjust_quantity, quantity_before, quantity_after, reason, operator_id)
VALUES ('P0004', -84, @b4, @b4 - 84, N'并发压测预置库存', 1);
SELECT @b9 = quantity FROM dbo.inventory WHERE product_id = 'P0009';
UPDATE dbo.inventory SET quantity = @b9 - 11, last_updated = SYSDATETIME(), last_updated_by = 1 WHERE product_id = 'P0009';
INSERT INTO dbo.inventory_adjustment (product_id, adjust_quantity, quantity_before, quantity_after, reason, operator_id)
VALUES ('P0009', -11, @b9, @b9 - 11, N'并发压测预置库存', 1);
COMMIT TRANSACTION;
"@ | Set-Content -Path $prep -Encoding utf8
& $SQLCMD -S $INSTANCE -E -f 65001 -b -i $prep | Out-Null
Say ("2) 预置：P0004 {0}→{1}（预置后库存 2，按实时库存算应补额见下），P0009 {2}→{3}（预测 1 + 安全 10，应补 11）" -f $p4, ($p4-84), $p9, ($p9-11))

# ---------------------------------------------------------------- 3. 实验 A：锁等待
Say ""
Say "----- 实验 A：外部会话持 UPDLOCK, HOLDLOCK，看补货过程是否被挡住 -----"
$lockerSql = Join-Path $TMP "locker.sql"
@"
USE retail_store;
BEGIN TRANSACTION;
SELECT quantity AS locked_qty FROM dbo.inventory WITH (UPDLOCK, HOLDLOCK) WHERE product_id = 'P0004';
PRINT 'LOCK ACQUIRED on inventory(P0004)';
WAITFOR DELAY '00:00:08';
ROLLBACK TRANSACTION;
PRINT 'LOCK RELEASED';
"@ | Set-Content -Path $lockerSql -Encoding utf8
$lockerOut = Join-Path $TMP "locker.out"
$x = Start-Process -FilePath $SQLCMD -ArgumentList @("-S", $INSTANCE, "-E", "-f", "65001", "-i", $lockerSql, "-o", $lockerOut) -PassThru -WindowStyle Hidden
Start-Sleep -Seconds 3

$restockSql = Join-Path $TMP "restock.sql"
@"
USE retail_store;
EXEC dbo.usp_restock_from_prediction @predict_date = '$PredictDate', @operator_id = 1;
"@ | Set-Content -Path $restockSql -Encoding utf8
$yOut = Join-Path $TMP "y.out"
$sw = [Diagnostics.Stopwatch]::StartNew()
& $SQLCMD -S $INSTANCE -E -f 65001 -b -i $restockSql -o $yOut | Out-Null
$elapsed = $sw.Elapsed.TotalSeconds
$sw.Stop()
$x.WaitForExit()
Say ("会话 X 持锁 8 秒，启动后 3 秒发起会话 Y")
Say ("会话 Y（补货过程）耗时 {0:N2} 秒" -f $elapsed)
Say "会话 Y 输出："
Get-Content $yOut -Encoding utf8 | ForEach-Object { Say ("  " + $_) }
Check "A1 UPDLOCK 读真的等待外部锁" ($elapsed -ge 4.0 -and $elapsed -lt 20) ("Y 耗时 {0:N2}s，≈ X 剩余持锁时间，说明被 UPDLOCK, HOLDLOCK 挡住" -f $elapsed)

$ordA = [int](Sql "retail_store" "SELECT COUNT(*) FROM dbo.restock_order;").Trim()
$newA = Sql "retail_store" "SELECT product_id+'='+CAST(restock_quantity AS varchar(10)) FROM dbo.restock_order WHERE prediction_run_id=$runId ORDER BY product_id;"
Say ("会话 Y 结束：补货单 {0} 张（新增 {1}）：{2}" -f $ordA, ($ordA-$ord0), (($newA -join '，')))
$thr4 = [int](Sql "retail_ml" "SELECT pred_qty_int + safety_stock FROM dbo.prediction_result WHERE run_id=$runId AND product_id='P0004';").Trim()
$thr9 = [int](Sql "retail_ml" "SELECT pred_qty_int + safety_stock FROM dbo.prediction_result WHERE run_id=$runId AND product_id='P0009';").Trim()
$exp4 = $thr4 - ($p4 - 84)
$exp9 = $thr9 - ($p9 - 11)
Say ("按实时库存应补：P0004 = 需求阈值 {0} − 预置后库存 {1} = {2}；P0009 = {3} − {4} = {5}" -f $thr4, ($p4-84), $exp4, $thr9, ($p9-11), $exp9)
Check "A2 等待结束后按实时库存补齐" `
      (($newA -contains "P0004=$exp4") -and ($newA -contains "P0009=$exp9")) `
      ("新增 {0} 张：{1}；期望 P0004={2}、P0009={3}" -f ($ordA-$ord0), (($newA -join '，')), $exp4, $exp9)

# ---------------------------------------------------------------- 4. 实验 B：双会话同跑
Say ""
Say "----- 实验 B：两个会话同时补同一个预测日，幂等必须只入一次 -----"
$prep2 = Join-Path $TMP "prep2.sql"
@"
USE retail_store;
BEGIN TRANSACTION;
DECLARE @b9 INT;
SELECT @b9 = quantity FROM dbo.inventory WHERE product_id = 'P0009';
UPDATE dbo.inventory SET quantity = @b9 - 11, last_updated = SYSDATETIME(), last_updated_by = 1 WHERE product_id = 'P0009';
INSERT INTO dbo.inventory_adjustment (product_id, adjust_quantity, quantity_before, quantity_after, reason, operator_id)
VALUES ('P0009', -11, @b9, @b9 - 11, N'并发压测预置库存', 1);
COMMIT TRANSACTION;
"@ | Set-Content -Path $prep2 -Encoding utf8
& $SQLCMD -S $INSTANCE -E -f 65001 -b -i $prep2 | Out-Null
$p9b = [int](Sql "retail_store" "SELECT quantity FROM dbo.inventory WHERE product_id='P0009';").Trim()
$ordB0 = [int](Sql "retail_store" "SELECT COUNT(*) FROM dbo.restock_order;").Trim()
$batB0 = [int](Sql "retail_store" "SELECT ISNULL(MAX(batch_id),0) FROM dbo.restock_batch;").Trim()
Say "再把 P0009 压到 $p9b：没有幂等保护的话，两个会话会各补 11 件（合计 +22）"

$o1 = Join-Path $TMP "b1.out"; $o2 = Join-Path $TMP "b2.out"
$p1 = Start-Process -FilePath $SQLCMD -ArgumentList @("-S", $INSTANCE, "-E", "-f", "65001", "-i", $restockSql, "-o", $o1) -PassThru -WindowStyle Hidden
$p2 = Start-Process -FilePath $SQLCMD -ArgumentList @("-S", $INSTANCE, "-E", "-f", "65001", "-i", $restockSql, "-o", $o2) -PassThru -WindowStyle Hidden
$p1.WaitForExit(); $p2.WaitForExit()
Say "会话 1 输出："
Get-Content $o1 -Encoding utf8 | ForEach-Object { Say ("  " + $_) }
Say "会话 2 输出："
Get-Content $o2 -Encoding utf8 | ForEach-Object { Say ("  " + $_) }

$ordB = [int](Sql "retail_store" "SELECT COUNT(*) FROM dbo.restock_order;").Trim()
$p9c  = [int](Sql "retail_store" "SELECT quantity FROM dbo.inventory WHERE product_id='P0009';").Trim()
$batB = Sql "retail_store" "SELECT CAST(batch_id AS varchar(10))+'/'+batch_status+'/'+ISNULL(RIGHT(note,18),'-') FROM dbo.restock_batch WHERE batch_id > $batB0 ORDER BY batch_id;"
Say ("双跑之后：补货单 {0} 张（新增 {1}），P0009 = {2}" -f $ordB, ($ordB-$ordB0), $p9c)
Say ("新增批次：{0}" -f ($batB -join ' | '))
Check "B1 双跑没有新增补货单" (($ordB - $ordB0) -eq 0) ("新增 {0} 张" -f ($ordB-$ordB0))
Check "B2 双跑没有重复加库存" ($p9c -eq $p9b) ("P0009 {0}→{1}" -f $p9b, $p9c)
Check "B3 两个批次都成功提交" (((@($batB) | Where-Object { $_ -match '/成功/' }).Count) -eq 2) ("批次：" + ($batB -join ' | '))

# ---------------------------------------------------------------- 5. 还原并逐商品对账
Say ""
Say "----- 5. 还原 10 个商品库存到快照值 -----"
$restore = Join-Path $TMP "restore.sql"
$sb = New-Object System.Text.StringBuilder
[void]$sb.AppendLine("USE retail_store;")
[void]$sb.AppendLine("BEGIN TRANSACTION;")
[void]$sb.AppendLine("DECLARE @cur INT, @delta INT, @pid VARCHAR(10);")
foreach ($k in ($snap.Keys | Sort-Object)) {
    $v = $snap[$k]
    [void]$sb.AppendLine("SET @pid='$k'; SELECT @cur = quantity FROM dbo.inventory WHERE product_id=@pid;")
    [void]$sb.AppendLine("IF @cur <> $v BEGIN SET @delta = $v - @cur;")
    [void]$sb.AppendLine("  UPDATE dbo.inventory SET quantity=$v, last_updated=SYSDATETIME(), last_updated_by=1 WHERE product_id=@pid;")
    [void]$sb.AppendLine("  INSERT dbo.inventory_adjustment(product_id,adjust_quantity,quantity_before,quantity_after,reason,operator_id)")
    [void]$sb.AppendLine("  VALUES(@pid,@delta,@cur,$v,N'并发压测还原库存',1); END")
}
[void]$sb.AppendLine("COMMIT TRANSACTION;")
Set-Content -Path $restore -Value $sb.ToString() -Encoding utf8
& $SQLCMD -S $INSTANCE -E -f 65001 -b -i $restore | Out-Null

$snap2 = @{}
foreach ($row in (Sql "retail_store" "SELECT product_id+'='+CAST(quantity AS varchar(10)) FROM dbo.inventory ORDER BY product_id;")) {
    $kv = $row.Split('='); $snap2[$kv[0]] = [int]$kv[1]
}
$total1 = ($snap2.Values | Measure-Object -Sum).Sum
$diff = ($snap.Keys | Where-Object { $snap2[$_] -ne $snap[$_] })
$dup  = [int](Sql "retail_store" "SELECT COUNT(*) FROM (SELECT prediction_run_id, product_id FROM dbo.restock_order GROUP BY prediction_run_id, product_id HAVING COUNT(*) > 1) d;").Trim()
$sumAdj = Sql "retail_store" "SELECT CAST(SUM(adjust_quantity) AS varchar(10))+' / 补货合计 '+CAST((SELECT SUM(restock_quantity) FROM dbo.restock_order WHERE restock_status='已入库') AS varchar(10)) FROM dbo.inventory_adjustment WHERE reason LIKE N'并发压测%';"
Say ("结束状态：库存合计 $total1（快照 $total0），逐商品差异：{0}" -f $(if ($diff) { $diff -join ',' } else { '无' }))
Say ("本次压测调整流水合计 / 已入库补货合计：{0}" -f $sumAdj)
Check "C1 库存合计回到快照值" ($total1 -eq $total0) ("$total1 vs $total0")
Check "C2 10 个商品逐个回到快照值" ($diff.Count -eq 0) ("差异商品：{0}" -f $(if ($diff) { $diff -join ',' } else { '无' }))
Check "C3 同一预测运行+商品无重复补货单" ($dup -eq 0) ("重复组 $dup")

Say ""
if ($fail.Count -eq 0) {
    Say "结论：全部检查通过（A1-A2、B1-B3、C1-C3）"
    exit 0
} else {
    Say ("结论：失败项 " + ($fail -join ', '))
    exit 1
}