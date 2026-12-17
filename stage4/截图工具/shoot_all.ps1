# 批量抓真实终端截图
# 每个场景开一个终端标签跑真实命令，跑完整屏截图，然后关掉标签。
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [Text.Encoding]::UTF8

# 路径按本脚本位置推导：脚本在 <仓库>\stage4\截图工具\ 下，$R 即 stage4
$R    = Split-Path $PSScriptRoot -Parent

function Resolve-Exe([string]$name, [string[]]$fallbacks) {
    $c = Get-Command $name -ErrorAction SilentlyContinue
    if ($c -and $c.Source) { return $c.Source }
    foreach ($p in $fallbacks) {
        $hit = Get-ChildItem $p -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($hit) { return $hit.FullName }
    }
    return $name
}
$PW   = Resolve-Exe "pwsh" @("$env:LOCALAPPDATA\Doubao\User Data\sandbox_runtime\bases\*\pwsh\pwsh.exe", "$env:ProgramFiles\PowerShell\7\pwsh.exe")
$PY   = Resolve-Exe "python" @("$env:LOCALAPPDATA\Doubao\User Data\sandbox_runtime\bases\*\python\python.exe", "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe")
$SQL  = Resolve-Exe "sqlcmd" @("$env:ProgramFiles\Microsoft SQL Server\Client SDK\ODBC\170\Tools\Binn\SQLCMD.EXE", "$env:ProgramFiles\Microsoft SQL Server\Client SDK\ODBC\*\Tools\Binn\SQLCMD.EXE")
$CAP  = "$R\截图工具\capture_window.ps1"

$PRE  = "chcp 65001 > `$null; [Console]::OutputEncoding=[Text.Encoding]::UTF8; `$env:PYTHONIOENCODING='utf-8'; "

function Shot($title, $cmd, $out, $zoom, $top, $timeout = 180) {
    Write-Output ("=== " + $title)
    & $PW -NoProfile -File $CAP -Cmd $cmd -Out $out -Title $title -ZoomOut $zoom -ScrollTop:$top -TimeoutSec $timeout
}

# 1 第 15 周：数据集就绪检查（v2，23 项）
Shot "第15周 数据集就绪检查 v2（23 项）" `
     ($PRE + "& '$PY' '$R\week15\05_质量检查\check_dataset_ready.py' --data-dir '$R\week15\03_数据文件\v2' --profile v2") `
     "$R\week15\05_质量检查\截图\图1_数据集就绪检查_23项_v2.png" 4 $true 120

# 2 第 16 周：训练与次日预测（不写库，库内运行记录保持不变）
Shot "第16周 训练与次日预测 2026-12-18" `
     ($PRE + "& '$PY' '$R\week16\02_脚本\train_predict.py' --no-write") `
     "$R\week16\03_结果\截图\图1_训练与次日预测.png" 4 $false 180

# 3 第 16 周：预测结果 21 项检查
Shot "第16周 预测结果检查（21 项）" `
     ($PRE + "& '$PY' '$R\week16\02_脚本\check_prediction.py'") `
     "$R\week16\03_结果\截图\图2_预测结果检查_21项.png" 4 $true 180

# 4 第 16 周：运行谱系查询
Shot "第16周 运行谱系 prediction_run" `
     ($PRE + "& '$SQL' -S 'localhost\SQLEXPRESS' -E -d retail_ml -f 65001 -W -s '|' -Q `"SET NOCOUNT ON; SELECT run_id, CONVERT(varchar(19),run_at,120) AS [运行时间], predict_date AS [预测日], train_rows AS [训练行], status AS [状态], LEFT(data_version,30) AS [数据版本] FROM dbo.prediction_run ORDER BY run_id;`"") `
     "$R\week16\03_结果\截图\图3_运行谱系查询.png" 4 $true 120

# 5 第 17 周：重置演示环境（库存回基线 385）
Shot "第17周 重置演示环境（库存回 385）" `
     ($PRE + "& '$SQL' -S 'localhost\SQLEXPRESS' -E -i '$R\week17\03_执行\00_重置演示环境.sql' -f 65001 -W -s '|'; " +
      "& '$SQL' -S 'localhost\SQLEXPRESS' -E -d retail_store -f 65001 -W -s '|' -Q `"SET NOCOUNT ON; SELECT SUM(quantity) AS [库存合计] FROM dbo.inventory;`"") `
     "$R\week17\03_结果\截图\图1_重置后库存基线.png" 4 $false 120

# 6 第 17 周：过期预测被拒（53102）
Shot "第17周 过期预测被过程拒绝（53102）" `
     ($PRE + "& '$SQL' -S 'localhost\SQLEXPRESS' -E -d retail_store -f 65001 -W -s '|' -Q `"SET NOCOUNT ON; EXEC dbo.usp_restock_from_prediction @predict_date='2026-12-10', @operator_id=1;`"; " +
      "& '$SQL' -S 'localhost\SQLEXPRESS' -E -d retail_store -f 65001 -W -s '|' -Q `"SET NOCOUNT ON; SELECT COUNT(*) AS [批次行数] FROM dbo.restock_batch; SELECT COUNT(*) AS [补货单数] FROM dbo.restock_order;`"") `
     "$R\week17\03_结果\截图\图2_过期预测被拒_53102.png" 4 $false 120

# 7 第 17 周：四场景（过期→失败→成功→幂等）
Shot "第17周 四场景：过期/失败/成功/幂等" `
     ($PRE + "& '$SQL' -S 'localhost\SQLEXPRESS' -E -i '$R\week17\03_执行\test_loop.sql' -f 65001 -W -s '|'") `
     "$R\week17\03_结果\截图\图3_四场景演示.png" 4 $false 240

# 8 第 17 周：并发压测（8 项）
Shot "第17周 补货并发双会话压测（8 项）" `
     ($PRE + "& '$PW' -NoProfile -File '$R\week17\03_执行\并发压测.ps1'") `
     "$R\week17\03_结果\截图\图4_并发压测_8项.png" 4 $false 300

# 9 第 17 周：闭环检查（20 项）
Shot "第17周 补货闭环检查（20 项）" `
     ($PRE + "cd '$R\week17\02_脚本'; & '$PY' '.\check_restock_loop.py'") `
     "$R\week17\03_结果\截图\图5_闭环检查_20项.png" 4 $true 180

# 10 第 17 周：每日调度验证记录（历史实跑记录回显）
Shot "第17周 每日调度验证记录 V0-V5" `
     ($PRE + "Get-Content '$R\week17\03_结果\每日调度验证.txt'; Write-Host ''; Get-Content '$R\week17\03_结果\每日调度日志.txt'") `
     "$R\week17\03_结果\截图\图6_每日调度验证.png" 4 $true 60

# 11 第 14 周：第二轮 14 条 SQL 批量执行
Shot "第14周 第二轮 14 问批量执行" `
     ($PRE + "& '$PY' '$R\week14\03_调用脚本\run_sql_round.py' 2 --overwrite") `
     "$R\week14\06_结果与分析\截图\图8_第二轮批量执行.png" 4 $false 240

Write-Output "全部截图任务结束"