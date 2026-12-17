# 补拍：统一把字号缩到 5 档，避免长行被右边缘裁掉
$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$R   = Split-Path $PSScriptRoot -Parent
function Resolve-Exe([string]$name, [string[]]$fallbacks) {
    $c = Get-Command $name -ErrorAction SilentlyContinue
    if ($c -and $c.Source) { return $c.Source }
    foreach ($p in $fallbacks) {
        $hit = Get-ChildItem $p -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($hit) { return $hit.FullName }
    }
    return $name
}
$PW  = Resolve-Exe "pwsh" @("$env:LOCALAPPDATA\Doubao\User Data\sandbox_runtime\bases\*\pwsh\pwsh.exe", "$env:ProgramFiles\PowerShell\7\pwsh.exe")
$PY  = Resolve-Exe "python" @("$env:LOCALAPPDATA\Doubao\User Data\sandbox_runtime\bases\*\python\python.exe", "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe")
$SQL = Resolve-Exe "sqlcmd" @("$env:ProgramFiles\Microsoft SQL Server\Client SDK\ODBC\170\Tools\Binn\SQLCMD.EXE", "$env:ProgramFiles\Microsoft SQL Server\Client SDK\ODBC\*\Tools\Binn\SQLCMD.EXE")
$CAP = "$R\截图工具\capture_window.ps1"
$PRE = "chcp 65001 > `$null; [Console]::OutputEncoding=[Text.Encoding]::UTF8; `$env:PYTHONIOENCODING='utf-8'; "

function Shot($title, $cmd, $out, $top = $false, $to = 150) {
    Write-Output ("=== " + $title)
    & $PW -NoProfile -File $CAP -Cmd $cmd -Out $out -Title $title -ZoomOut 5 -ScrollTop:$top -TimeoutSec $to
}

Shot "第16周 训练与次日预测" ($PRE + "& '$PY' '$R\week16\02_脚本\train_predict.py' --no-write") "$R\week16\03_结果\截图\图1_训练与次日预测.png" $false 180
Shot "第16周 预测结果检查 21 项" ($PRE + "& '$PY' '$R\week16\02_脚本\check_prediction.py'") "$R\week16\03_结果\截图\图2_预测结果检查_21项.png" $true 150
Shot "第16周 运行谱系 prediction_run" ($PRE + "& '$SQL' -S 'localhost\SQLEXPRESS' -E -i '$R\截图工具\tmp\运行谱系.sql' -f 65001 -W -s '|'") "$R\week16\03_结果\截图\图3_运行谱系查询.png" $true 90
Shot "第17周 重置演示环境 库存回 385" ($PRE + "& '$SQL' -S 'localhost\SQLEXPRESS' -E -d retail_store -f 65001 -W -s '|' -i '$R\week17\03_结果\查询_闭环.sql'") "$R\week17\03_结果\截图\图0_闭环查询.png" $true 90
Shot "第17周 过期预测被拒 53102" ($PRE + "& '$SQL' -S 'localhost\SQLEXPRESS' -E -i '$R\截图工具\tmp\过期预测被拒.sql' -f 65001 -W -s '|'") "$R\week17\03_结果\截图\图2_过期预测被拒_53102.png" $false 90
Shot "第17周 补货闭环检查 20 项" ($PRE + "cd '$R\week17\02_脚本'; & '$PY' '.\check_restock_loop.py'") "$R\week17\03_结果\截图\图5_闭环检查_20项.png" $true 150
Shot "第17周 压测 8 项结果记录" ($PRE + "Get-Content '$R\week17\03_结果\并发压测记录.txt'") "$R\week17\03_结果\截图\图4b_压测8项结果记录.png" $true 60
Shot "第17周 每日调度验证记录" ($PRE + "Get-Content '$R\week17\03_结果\每日调度验证.txt'; Write-Host ''; Get-Content '$R\week17\03_结果\每日调度日志.txt'") "$R\week17\03_结果\截图\图6_每日调度验证.png" $true 60
Shot "第14周 第二轮 14 问批量执行" ($PRE + "& '$PY' '$R\week14\03_调用脚本\run_sql_round.py' 2 --overwrite") "$R\week14\06_结果与分析\截图\图8_第二轮批量执行.png" $false 240
Write-Output "补拍结束"