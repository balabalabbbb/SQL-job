<#
并发压测：验证 usp_restock_from_prediction 的 UPDLOCK, HOLDLOCK、幂等检查与唯一索引在两会话下真实生效

为什么每次压测先跑一次预测：
  幂等键是 (prediction_run_id, product_id)。同一个 run 补过一次之后，再补就只会“跳过”，
  测不出锁等待和重复加库存。所以脚本先调 train_predict.py 生成一次新运行（run 号递增、
  旧记录保留），再拿这次运行做压测。

实验 A（锁等待）
  会话 X：BEGIN TRAN → 对 inventory 的 P0004 取 UPDLOCK, HOLDLOCK → WAITFOR 8 秒 → ROLLBACK
  会话 Y：X 持锁 3 秒后调用补货过程并计时。若耗时 ≈5 秒（被挡住），说明过程里的 UPDLOCK
          读真的在等别人持有的锁，并发补货被串行化，而不是“设计上写了但没生效”。

实验 B（真实竞争窗口：两个会话在同一 run 下几乎同时补货）
  另起一次全新预测运行（该 run 下这些商品没有任何补货单），先用外部会话对目标商品持
  UPDLOCK, HOLDLOCK 6 秒，再同时启动两个补货会话——两个会话都能通过 IF EXISTS（此时确实
  还没有补货单），然后在读实时库存时排队。锁释放后的两种合法结局：
    ① 先到者补货提交，后到者在 IF EXISTS 处被唯一索引的键范围锁挡住，提交后复查看到新行
       → 记“幂等保护”跳过；
    ② 后到者已越过 IF EXISTS，读到已被抬高到阈值的库存 → 记“库存充足”跳过。
  两种结局都不重复补货；若两者同时越过检查且同时走到 INSERT，则由唯一索引拦截，记
  “并发冲突（唯一索引拦截）”跳过。所以断言只要求：只新增 1 张补货单、库存只加一次、
  两个批次都成功、后到者的原因属于这三类之一——而不是硬性要求某一种。
  连续 3 轮（P0009 / P0005 / P0001）以减少偶然性。

实验 C（唯一索引兜底，确定性复现 2601）
  目标：让补货会话“越过幂等检查之后再撞唯一索引”。
  步骤：外部会话 X 先对 inventory(P0007) 持 UPDLOCK, HOLDLOCK 6 秒；
        补货会话此时已通过 IF EXISTS、正卡在读实时库存；
        第 3 秒由第三个会话 Z 插入 (run, P0007) 的补货单并提交；
        X 释放后补货会话继续，走到 INSERT 时被 UX_restock_pred_run_product 拦下（2601），
        过程把它转成“跳过（并发冲突…唯一索引拦截）”，批次照常提交、库存不再加。
  断言：该 (run, 商品) 只有 1 张补货单、库存仍等于预置值、反馈原因含“唯一索引拦截”、批次成功。

实验 D（并发销售消耗库存）
  补货会话在读库存前被外部锁挡住，期间一笔销售扣减同一商品库存；
  锁释放后补货按“它读到的实时库存”补到阈值。
  断言：feedback.live_stock_before + 实际补货量 = 需求阈值，且最终库存 = 预置 + 补货 − 销售，
  即不丢更新、也不重复补。

注意事项（真实踩过的坑）
  restock_order 上有筛选唯一索引 UX_restock_pred_run_product，带筛选索引的表在
  INSERT/UPDATE/DELETE 时要求会话的 QUOTED_IDENTIFIER / ANSI_NULLS 为 ON。
  sqlcmd 默认 OFF，会报 1934。因此本脚本所有生成出来的 .sql 文件都在 USE 之后统一
  写了 SET 选项（$SETOPT），调用过程的模块本身也在创建时固化了这两个选项。

库存预置与还原都写 inventory_adjustment（reason 以“并发压测”开头）。
脚本在开头记录 10 个商品的库存快照，结束时（放在 finally 里，中途异常也会执行）
逐个还原并断言“全部回到快照值”，因此业务数据净变化为 0，
check_restock_loop.py 的库存对账仍然成立。实验 C 的测试补货单按 restock_id 前缀 RTESTC 删除。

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
$TRAIN    = Join-Path $HERE "../../week16/02_脚本/train_predict.py"
$OUT      = Join-Path $HERE "../03_结果"
New-Item -ItemType Directory -Force -Path $OUT | Out-Null
$LOG      = Join-Path $OUT "并发压测记录.txt"
$tmpRoot  = if ($env:TEMP) { $env:TEMP } else { [System.IO.Path]::GetTempPath() }
$TMP      = Join-Path $tmpRoot ("conc_" + [guid]::NewGuid().ToString("N").Substring(0, 8))
New-Item -ItemType Directory -Force -Path $TMP | Out-Null

# 带筛选索引的表做 DML 时要求这两个 SET 选项（sqlcmd 默认 OFF，否则报 1934）
$SETOPT = "SET QUOTED_IDENTIFIER ON;`r`nSET ANSI_NULLS ON;`r`nSET NOCOUNT ON;"

function Sql([string]$db, [string]$q) {
    & $SQLCMD -S $INSTANCE -E -d $db -W -s "|" -h "-1" -f 65001 -b -Q "$SETOPT`r`n$q"
}
function Say([string]$m) {
    Write-Host $m
    Add-Content -Path $LOG -Value $m -Encoding utf8
}
function Write-SqlFile([string]$path, [string]$body, [string]$db = "retail_store") {
    ("USE $db;`r`n" + $SETOPT + "`r`n" + $body) | Set-Content -Path $path -Encoding utf8
}
function Find-Python {
    if ($PythonExe) { if (Test-Path $PythonExe) { return $PythonExe } else { throw "指定的 python 不存在：$PythonExe" } }
    $cand = @()
    $cand += Get-ChildItem "$env:LOCALAPPDATA\Doubao\User Data\sandbox_runtime\bases\*\python\python.exe" -ErrorAction SilentlyContinue
    $cand += Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe" -ErrorAction SilentlyContinue
    if ($cand.Count -gt 0) { return $cand[0].FullName }
    # 非 Windows（Linux/macOS）或未装到默认位置时，退回 PATH 里的 python3 / python
    foreach ($n in @('python3','python')) {
        $c = Get-Command $n -ErrorAction SilentlyContinue
        if ($c) { return $c.Source }
    }
    throw "找不到 python，请用 -PythonExe 指定"
}

"===== 并发压测  $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') =====" | Set-Content -Path $LOG -Encoding utf8

$fail = @()
function Check([string]$name, $ok, [string]$detail) {
    $ok = [bool]$ok
    if ($ok) { Say ("[PASS] {0}  {1}" -f $name, $detail) }
    else     { Say ("[FAIL] {0}  {1}" -f $name, $detail); $script:fail += $name }
}

function Set-Stock([string]$productId, [int]$target, [string]$why) {
    $body = @"
BEGIN TRANSACTION;
DECLARE @before INT, @delta INT;
SELECT @before = quantity FROM dbo.inventory WHERE product_id = '$productId';
SET @delta = $target - @before;
IF @delta <> 0
BEGIN
    UPDATE dbo.inventory SET quantity = $target, last_updated = SYSDATETIME(), last_updated_by = 1 WHERE product_id = '$productId';
    INSERT INTO dbo.inventory_adjustment (product_id, adjust_quantity, quantity_before, quantity_after, reason, operator_id)
    VALUES ('$productId', @delta, @before, $target, N'$why', 1);
END
COMMIT TRANSACTION;
"@
    $f = Join-Path $TMP ("prep_" + $productId + "_" + [guid]::NewGuid().ToString("N").Substring(0, 4) + ".sql")
    Write-SqlFile $f $body
    & $SQLCMD -S $INSTANCE -E -f 65001 -b -i $f | Out-Null
}

function Start-Sql([string]$file, [string]$out) {
    $argList = @("-S", $INSTANCE, "-E", "-f", "65001", "-b", "-i", $file, "-o", $out)
    # -WindowStyle 只在 Windows 的 PowerShell 上支持（Linux/macOS 的 pwsh 会报参数不支持）
    $onWindows = ($PSVersionTable.PSVersion.Major -lt 6) -or $IsWindows
    if ($onWindows) {
        return Start-Process -FilePath $SQLCMD -ArgumentList $argList -PassThru -WindowStyle Hidden
    }
    return Start-Process -FilePath $SQLCMD -ArgumentList $argList -PassThru
}

# 清理上次中断可能残留的测试补货单
& $SQLCMD -S $INSTANCE -E -f 65001 -Q "$SETOPT`r`nUSE retail_store; DELETE FROM dbo.restock_order WHERE restock_id LIKE 'RTESTC%';" | Out-Null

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

try {
    # ------------------------------------------------------------ 2. 预置库存
    $p4 = $snap['P0004']; $p9 = $snap['P0009']
    $prep = Join-Path $TMP "prep.sql"
    Write-SqlFile $prep @"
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
"@
    & $SQLCMD -S $INSTANCE -E -f 65001 -b -i $prep | Out-Null
    Say ("2) 预置：P0004 {0}→{1}，P0009 {2}→{3}（预测 1 + 安全 10，应补 11）" -f $p4, ($p4-84), $p9, ($p9-11))

    # ------------------------------------------------------------ 3. 实验 A：锁等待
    Say ""
    Say "----- 实验 A：外部会话持 UPDLOCK, HOLDLOCK，看补货过程是否被挡住 -----"
    $lockerSql = Join-Path $TMP "locker.sql"
    Write-SqlFile $lockerSql @"
BEGIN TRANSACTION;
SELECT quantity AS locked_qty FROM dbo.inventory WITH (UPDLOCK, HOLDLOCK) WHERE product_id = 'P0004';
PRINT 'LOCK ACQUIRED on inventory(P0004)';
WAITFOR DELAY '00:00:08';
ROLLBACK TRANSACTION;
PRINT 'LOCK RELEASED';
"@
    $lockerOut = Join-Path $TMP "locker.out"
    $x = Start-Sql $lockerSql $lockerOut
    Start-Sleep -Seconds 3

    $restockSql = Join-Path $TMP "restock.sql"
    Write-SqlFile $restockSql "EXEC dbo.usp_restock_from_prediction @predict_date = '$PredictDate', @operator_id = 1;"
    $yOut = Join-Path $TMP "y.out"
    $sw = [Diagnostics.Stopwatch]::StartNew()
    & $SQLCMD -S $INSTANCE -E -f 65001 -b -i $restockSql -o $yOut | Out-Null
    $elapsed = $sw.Elapsed.TotalSeconds
    $sw.Stop()
    $x.WaitForExit()
    Say "会话 X 持锁 8 秒，启动后 3 秒发起会话 Y"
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

    # ------------------------------------------------------------ 4. 实验 B
    Say ""
    Say "----- 实验 B：两个会话在同一 run 下几乎同时补货，只有一方真正入库（连续 3 轮） -----"
    Say "   前置：B 另起一次全新预测运行，保证这些商品在该 run 下没有任何补货单"
    $trainLog2 = & $py $TRAIN --out-dir $predOut 2>&1
    if ($LASTEXITCODE -ne 0) { throw "train_predict.py 第二次运行失败" }
    $runB = [int](Sql "retail_ml" "SELECT MAX(run_id) FROM dbo.prediction_run WHERE status='成功';").Trim()
    $PredictDateB = (Sql "retail_store" "SELECT MAX(predict_date) FROM dbo.vw_valid_prediction_run WHERE rn_latest=1 AND run_id=$runB;").Trim()
    Say ("   实验 B 依据：run_id=$runB（与 A 的 $runId 不同），预测日 $PredictDateB")

    $rsB = Join-Path $TMP "restockB.sql"
    Write-SqlFile $rsB "EXEC dbo.usp_restock_from_prediction @predict_date = '$PredictDateB', @operator_id = 1;"

    $rounds = @('P0009', 'P0005', 'P0001')
    $bRound = 0
    foreach ($pidR in $rounds) {
        $bRound++
        $thr = [int](Sql "retail_ml" "SELECT pred_qty_int + safety_stock FROM dbo.prediction_result WHERE run_id=$runB AND product_id='$pidR';").Trim()
        $target = [Math]::Max(0, $thr - 10)
        $need = $thr - $target
        Set-Stock $pidR $target "并发压测预置库存"
        $ordBefore = [int](Sql "retail_store" "SELECT COUNT(*) FROM dbo.restock_order WHERE prediction_run_id=$runB AND product_id='$pidR';").Trim()
        $batBefore = [int](Sql "retail_store" "SELECT ISNULL(MAX(batch_id),0) FROM dbo.restock_batch;").Trim()
        Say ("   第 {0} 轮：{1} 需求阈值 {2}，预置库存 {3}，应补 {4}；该 run 下已有补货单 {5} 张" -f $bRound, $pidR, $thr, $target, $need, $ordBefore)

        $lockSql = Join-Path $TMP "lockB$bRound.sql"
        Write-SqlFile $lockSql @"
BEGIN TRANSACTION;
SELECT quantity FROM dbo.inventory WITH (UPDLOCK, HOLDLOCK) WHERE product_id = '$pidR';
PRINT 'LOCK ACQUIRED on inventory($pidR)';
WAITFOR DELAY '00:00:06';
ROLLBACK TRANSACTION;
PRINT 'LOCK RELEASED';
"@
        $lk = Start-Sql $lockSql (Join-Path $TMP "lockB$bRound.out")
        Start-Sleep -Seconds 2

        $o1 = Join-Path $TMP "b${bRound}_1.out"; $o2 = Join-Path $TMP "b${bRound}_2.out"
        $t0 = Get-Date
        $p1 = Start-Sql $rsB $o1
        Start-Sleep -Milliseconds 800
        $p2 = Start-Sql $rsB $o2
        $p1.WaitForExit(); $el1 = ((Get-Date) - $t0).TotalSeconds
        $p2.WaitForExit(); $el2 = ((Get-Date) - $t0).TotalSeconds
        $lk.WaitForExit()

        $ordAfter = [int](Sql "retail_store" "SELECT COUNT(*) FROM dbo.restock_order WHERE prediction_run_id=$runB AND product_id='$pidR';").Trim()
        $qtyAfter = [int](Sql "retail_store" "SELECT quantity FROM dbo.inventory WHERE product_id='$pidR';").Trim()
        $fb = Sql "retail_store" "SELECT CAST(f.batch_id AS varchar(10))+'|'+f.line_status+'|'+CAST(f.actual_qty AS varchar(10))+'|'+ISNULL(f.reason,'-') FROM dbo.restock_feedback f WHERE f.batch_id > $batBefore AND f.product_id='$pidR' ORDER BY f.batch_id;"
        $skipStock = @($fb | Where-Object { $_ -match '库存充足' })
        $skipIdem  = @($fb | Where-Object { $_ -match '幂等保护' })
        $skipDup   = @($fb | Where-Object { $_ -match '唯一索引拦截' })
        $skipFail  = @($fb | Where-Object { $_ -match '\|失败\|' })
        $batOk = @(Sql "retail_store" "SELECT CAST(batch_id AS varchar(10))+'/'+batch_status FROM dbo.restock_batch WHERE batch_id > $batBefore;")
        $batOkCnt = @($batOk | Where-Object { $_ -match '/成功$' }).Count
        $skipAll = $skipStock.Count + $skipIdem.Count + $skipDup.Count

        Say ("     两个会话耗时：{0:N2}s / {1:N2}s（外部锁 6 秒，均在锁释放后完成）" -f $el1, $el2)
        Say ("     新增补货单 {0} 张；库存 {1}→{2}（期望 {3}）；反馈 {4}" -f ($ordAfter-$ordBefore), $target, $qtyAfter, ($target+$need), ($fb -join ' ; '))
        Say ("     批次状态：{0}" -f ($batOk -join ' | '))

        Check ("B$bRound-1 第 $bRound 轮只新增 1 张补货单") (($ordAfter-$ordBefore) -eq 1) ("新增 {0} 张" -f ($ordAfter-$ordBefore))
        Check ("B$bRound-2 第 $bRound 轮库存只加一次") ($qtyAfter -eq ($target + $need)) ("{0} vs 期望 {1}" -f $qtyAfter, ($target + $need))
        Check ("B$bRound-3 第 $bRound 轮后到者被串行化后跳过（库存充足/幂等保护/唯一索引三者之一）") `
              (($skipAll -eq 1) -and ($skipFail.Count -eq 0)) `
              ("跳过 1 条：{0}；库存充足 {1} / 幂等保护 {2} / 唯一索引拦截 {3}" -f `
                 $(if ($skipStock.Count) {'库存充足'} elseif ($skipIdem.Count) {'幂等保护'} elseif ($skipDup.Count) {'唯一索引拦截'} else {'无'}), `
                 $skipStock.Count, $skipIdem.Count, $skipDup.Count)
        Check ("B$bRound-4 第 $bRound 轮两个批次都提交成功") ($batOkCnt -eq 2) ("{0}" -f ($batOk -join ' | '))
    }

    # ------------------------------------------------------------ 5. 实验 C：唯一索引兜底
    Say ""
    Say "----- 实验 C：越过幂等检查后并发插入同一 (run, 商品)，唯一索引拦截第二次 -----"
    $pidC = 'P0007'
    $thrC = [int](Sql "retail_ml" "SELECT pred_qty_int + safety_stock FROM dbo.prediction_result WHERE run_id=$runB AND product_id='$pidC';").Trim()
    $targetC = [Math]::Max(0, $thrC - 8)
    Set-Stock $pidC $targetC "并发压测预置库存"
    $batBeforeC = [int](Sql "retail_store" "SELECT ISNULL(MAX(batch_id),0) FROM dbo.restock_batch;").Trim()
    $ordBeforeC = [int](Sql "retail_store" "SELECT COUNT(*) FROM dbo.restock_order WHERE prediction_run_id=$runB AND product_id='$pidC';").Trim()
    Say ("   {0} 需求阈值 {1}，预置库存 {2}；该 run 下已有补货单 {3} 张" -f $pidC, $thrC, $targetC, $ordBeforeC)

    # X：持库存行锁 6 秒，把补货会话卡在读实时库存处（此时它已通过 IF EXISTS）
    $lockC = Join-Path $TMP "lockC.sql"
    Write-SqlFile $lockC @"
BEGIN TRANSACTION;
SELECT quantity FROM dbo.inventory WITH (UPDLOCK, HOLDLOCK) WHERE product_id = '$pidC';
PRINT 'X: inventory($pidC) LOCKED';
WAITFOR DELAY '00:00:06';
ROLLBACK TRANSACTION;
PRINT 'X: LOCK RELEASED';
"@
    $lkC = Start-Sql $lockC (Join-Path $TMP "lockC.out")
    Start-Sleep -Seconds 1

    # 补货会话：1 秒后启动，会在读 inventory 时被 X 挡住
    $oC = Join-Path $TMP "c_restock.out"
    $swC = [Diagnostics.Stopwatch]::StartNew()
    $pc = Start-Sql $rsB $oC
    Start-Sleep -Seconds 2

    # Z：第三个会话，插入同 (run, 商品) 的补货单并提交（此时补货会话正卡在库存读）
    $insC = Join-Path $TMP "c_inserter.sql"
    Write-SqlFile $insC @"
BEGIN TRANSACTION;
INSERT INTO dbo.restock_order
    (restock_id, product_id, restock_quantity, restock_status, operator_id, create_time, inbound_time, prediction_run_id)
VALUES ('RTESTC01', '$pidC', 1, '已入库', 1, SYSDATETIME(), SYSDATETIME(), $runB);
COMMIT TRANSACTION;
PRINT 'Z: INSERT COMMITTED (prediction_run_id=$runB, $pidC)';
"@
    $zOut = Join-Path $TMP "c_ins.out"
    & $SQLCMD -S $INSTANCE -E -f 65001 -b -i $insC -o $zOut | Out-Null
    $zCode = $LASTEXITCODE
    Say "   会话 Z 插入并提交同 (run, 商品) 的补货单：退出码 $zCode"
    Get-Content $zOut -Encoding utf8 | ForEach-Object { Say ("     " + $_) }

    $pc.WaitForExit(); $lkC.WaitForExit()
    $swC.Stop()
    Say ("   补货会话耗时 {0:N2}s，输出：" -f $swC.Elapsed.TotalSeconds)
    Get-Content $oC -Encoding utf8 | ForEach-Object { Say ("     " + $_) }

    $ordAfterC = [int](Sql "retail_store" "SELECT COUNT(*) FROM dbo.restock_order WHERE prediction_run_id=$runB AND product_id='$pidC';").Trim()
    $qtyC = [int](Sql "retail_store" "SELECT quantity FROM dbo.inventory WHERE product_id='$pidC';").Trim()
    $fbC = Sql "retail_store" "SELECT f.line_status+'|'+CAST(f.actual_qty AS varchar(10))+'|'+ISNULL(f.reason,'-') FROM dbo.restock_feedback f WHERE f.batch_id > $batBeforeC AND f.product_id='$pidC';"
    $dupReason = @($fbC | Where-Object { $_ -match '唯一索引拦截' })
    $batC = Sql "retail_store" "SELECT CAST(batch_id AS varchar(10))+'/'+batch_status FROM dbo.restock_batch WHERE batch_id > $batBeforeC;"
    Say ("   补货单新增 {0} 张（Z 的 1 张）；库存 {1}（应为 {2}，补货会话不得再加）；反馈：{3}" -f ($ordAfterC-$ordBeforeC), $qtyC, $targetC, ($fbC -join ' ; '))
    $c1ok = [bool](($ordAfterC - $ordBeforeC) -eq 1)
    $c2ok = [bool]($qtyC -eq $targetC)
    $c3ok = [bool](([int]$dupReason.Count) -eq 1)
    $c4ok = [bool]((@($batC | Where-Object { $_ -match '/成功$' }).Count) -eq 1)
    Check "C1 该 (run, 商品) 只有 1 张补货单" $c1ok ("新增 {0} 张" -f ($ordAfterC-$ordBeforeC))
    Check "C2 补货会话没有重复加库存" $c2ok ("{0} vs {1}" -f $qtyC, $targetC)
    Check "C3 唯一索引冲突被转成“跳过”并写入原因" $c3ok ([string]($fbC -join ' ; '))
    Check "C4 冲突后批次仍正常提交" $c4ok ([string]($batC -join ' | '))
    Sql "retail_store" "DELETE FROM dbo.restock_order WHERE restock_id LIKE 'RTESTC%';" | Out-Null
    Say "   已清理实验 C 的测试补货单（restock_id LIKE 'RTESTC%'）"

    # ------------------------------------------------------------ 6. 实验 D：并发销售
    Say ""
    Say "----- 实验 D：补货等待期间发生销售，补货按它读到的实时库存补到阈值 -----"
    $pidD = 'P0002'
    $thrD = [int](Sql "retail_ml" "SELECT pred_qty_int + safety_stock FROM dbo.prediction_result WHERE run_id=$runB AND product_id='$pidD';").Trim()
    $targetD = [Math]::Max(1, $thrD - 12)
    Set-Stock $pidD $targetD "并发压测预置库存"
    $batBeforeD = [int](Sql "retail_store" "SELECT ISNULL(MAX(batch_id),0) FROM dbo.restock_batch;").Trim()

    $lockD = Join-Path $TMP "lockD.sql"
    Write-SqlFile $lockD @"
BEGIN TRANSACTION;
SELECT quantity FROM dbo.inventory WITH (UPDLOCK, HOLDLOCK) WHERE product_id = '$pidD';
PRINT 'LOCK ACQUIRED on inventory($pidD)';
WAITFOR DELAY '00:00:06';
ROLLBACK TRANSACTION;
PRINT 'LOCK RELEASED';
"@
    $lkD = Start-Sql $lockD (Join-Path $TMP "lockD.out")
    Start-Sleep -Seconds 2

    $oD = Join-Path $TMP "d_restock.out"
    $pr = Start-Sql $rsB $oD
    Start-Sleep -Seconds 2

    $saleSql = Join-Path $TMP "d_sale.sql"
    Write-SqlFile $saleSql @"
BEGIN TRANSACTION;
DECLARE @before INT;
SELECT @before = quantity FROM dbo.inventory WHERE product_id = '$pidD';
UPDATE dbo.inventory SET quantity = quantity - 5, last_updated = SYSDATETIME(), last_updated_by = 1 WHERE product_id = '$pidD';
INSERT INTO dbo.inventory_adjustment (product_id, adjust_quantity, quantity_before, quantity_after, reason, operator_id)
VALUES ('$pidD', -5, @before, @before - 5, N'并发压测模拟销售', 1);
COMMIT TRANSACTION;
PRINT 'SALE DONE';
"@
    $ps = Start-Sql $saleSql (Join-Path $TMP "d_sale.out")

    $pr.WaitForExit(); $ps.WaitForExit(); $lkD.WaitForExit()

    $qtyD = [int](Sql "retail_store" "SELECT quantity FROM dbo.inventory WHERE product_id='$pidD';").Trim()
    $restD = [int](Sql "retail_store" "SELECT ISNULL(SUM(restock_quantity),0) FROM dbo.restock_order WHERE prediction_run_id=$runB AND product_id='$pidD';").Trim()
    $fbD = Sql "retail_store" "SELECT TOP 1 CAST(live_stock_before AS varchar(10))+'|'+CAST(actual_qty AS varchar(10))+'|'+ISNULL(reason,'-') FROM dbo.restock_feedback WHERE batch_id > $batBeforeD AND product_id='$pidD' ORDER BY feedback_id DESC;"
    $beforeD = [int]($fbD.Split('|')[0])
    Say ("   预置 {0}，需求阈值 {1}，销售 -5；补货实补 {2}，补货读到的库存 {3}，最终库存 {4}" -f $targetD, $thrD, $restD, $beforeD, $qtyD)
    Check "D1 最终库存 = 预置 + 实补 − 销售（不丢更新）" ($qtyD -eq ($targetD + $restD - 5)) ("{0} vs {1}" -f $qtyD, ($targetD + $restD - 5))
    Check "D2 补货量按读到的实时库存补齐到阈值" (($beforeD + $restD) -eq $thrD) ("{0}+{1} vs {2}" -f $beforeD, $restD, $thrD)
    Check "D3 补货读到的是销售前或销售后的库存" ($beforeD -eq $targetD -or $beforeD -eq ($targetD - 5)) ("live_stock_before={0}" -f $beforeD)
}
finally {
    # -------------------------------------------------------- 7. 还原并逐商品对账（异常也执行）
    Say ""
    Say "----- 7. 还原 10 个商品库存到快照值 -----"
    if ($snap.Count -gt 0) {
        $restore = Join-Path $TMP "restore.sql"
        $sb = New-Object System.Text.StringBuilder
        [void]$sb.AppendLine("USE retail_store;")
        [void]$sb.AppendLine($SETOPT)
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
        $diff = @($snap.Keys | Where-Object { $snap2[$_] -ne $snap[$_] })
        $dup  = [int](Sql "retail_store" "SELECT COUNT(*) FROM (SELECT prediction_run_id, product_id FROM dbo.restock_order GROUP BY prediction_run_id, product_id HAVING COUNT(*) > 1) d;").Trim()
        $sumAdj = Sql "retail_store" "SELECT CAST(SUM(adjust_quantity) AS varchar(10))+' / 补货合计 '+CAST((SELECT SUM(restock_quantity) FROM dbo.restock_order WHERE restock_status='已入库') AS varchar(10)) FROM dbo.inventory_adjustment WHERE reason LIKE N'并发压测%';"
        Say ("结束状态：库存合计 $total1（快照 $total0），逐商品差异：{0}" -f $(if ($diff.Count) { $diff -join ',' } else { '无' }))
        Say ("本次压测调整流水合计 / 已入库补货合计：{0}" -f $sumAdj)
        Check "R1 库存合计回到快照值" ($total1 -eq $total0) ("$total1 vs $total0")
        Check "R2 10 个商品逐个回到快照值" ($diff.Count -eq 0) ("差异商品：{0}" -f $(if ($diff.Count) { $diff -join ',' } else { '无' }))
        Check "R3 同一预测运行+商品无重复补货单" ($dup -eq 0) ("重复组 $dup")
    }
}

Say ""
if ($fail.Count -eq 0) {
    Say "结论：全部检查通过（A1-A2、B1-1..B3-4、C1-C4、D1-D3、R1-R3）"
    exit 0
} else {
    Say ("结论：失败项 " + ($fail -join ', '))
    exit 1
}
