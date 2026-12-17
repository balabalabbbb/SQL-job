# test_api_channel.ps1 —— 验证 nl2sql.py 的 api 通道（第 14 周）
# 做法：起本地 OpenAI 兼容桩服务（mock_chat_server.py，只监听 127.0.0.1），让 nl2sql.py
#       用 --provider api 真正经 HTTP 取回答，再把落盘的 SQL 与 cache 通道的结果逐字比对。
# 覆盖三种情形：正常往返（14/14）、服务不可达（应退出码 4 且不落盘）、服务报 500（应退出码 4）。
# 用法：pwsh -NoProfile -File test_api_channel.ps1 [-Python <python.exe>] [-Port 8791]
# 说明：不传 -Python 时按 PATH → py 启动器 → 常见安装目录 的顺序自动找 python，找不到会明确报错。
param(
    [string]$Python = "",
    [int]$Port = 8791
)

$ErrorActionPreference = "Continue"
$env:PYTHONIOENCODING = "utf-8"
[Console]::OutputEncoding = [Text.Encoding]::UTF8

if (-not $Python) {
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd -and $cmd.Source) { $Python = $cmd.Source }
}
if (-not $Python) {
    foreach ($p in @(
            "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe",
            "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe",
            "$env:ProgramFiles\Python3*\python.exe",
            "$env:LOCALAPPDATA\Doubao\User Data\sandbox_runtime\bases\*\python\python.exe")) {
        $hit = Get-ChildItem $p -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($hit) { $Python = $hit.FullName; break }
    }
}
if (-not $Python -or -not (Test-Path -LiteralPath $Python)) {
    "找不到可用的 python。请安装 Python 3 后重试，或用 -Python <python.exe 的绝对路径> 指定。" | Write-Output
    exit 9
}
$here = $PSScriptRoot
$base = Split-Path $here -Parent
$nl = Join-Path $here "nl2sql.py"
$mock = Join-Path $here "mock_chat_server.py"
$tmp = Join-Path $env:TEMP "nl2sql_api_check"
if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
New-Item -ItemType Directory -Force $tmp | Out-Null
$mockLog = Join-Path $tmp "mock_requests.jsonl"
# 试跑的日志与 prompt 全部落临时目录，不污染 03_调用脚本/run_log.jsonl 与 rendered_prompts
$tLog = Join-Path $tmp "run_log_test.jsonl"
$tPrompt = Join-Path $tmp "prompts"

$pass = 0; $fail = 0
function Check($name, $cond, $detail) {
    if ($cond) { $script:pass++; "  [PASS] $name  $detail" } else { $script:fail++; "  [FAIL] $name  $detail" }
}

"=============================================================="
"nl2sql api 通道验证  " + (Get-Date -Format "yyyy-MM-dd HH:mm:ss")
"python : $Python"
"桩服务 : http://127.0.0.1:$Port/v1/chat/completions（回放 _model_out 中已存回答）"
"=============================================================="
""
"【情形 1】正常往返：桩服务在线，两轮均走 --provider api"
$env:MOCK_ROUND = "1"; $env:MOCK_LOG = $mockLog; $env:MOCK_STATUS = ""
$env:NL2SQL_API_KEY = "sk-mock-verify"   # 桩服务只校验“是否带 Bearer 头”，任意值即可
$env:MOCK_LOG = $mockLog

# 桩服务的轮次/错误码在进程启动时读环境变量，所以每次都要按需重启
function Start-Mock([string]$round, [string]$status = "") {
    $env:MOCK_ROUND = $round
    $env:MOCK_STATUS = $status
    $p = Start-Process -FilePath $Python -ArgumentList @($mock, "--port", $Port) -PassThru -WindowStyle Hidden
    for ($i = 0; $i -lt 50; $i++) {
        try { $c = New-Object Net.Sockets.TcpClient; $c.Connect("127.0.0.1", $Port); $c.Close(); return $p } catch { Start-Sleep -Milliseconds 200 }
    }
    return $null
}

$srv = Start-Mock "1"
$ready = [bool]$srv
Check "桩服务启动" $ready "端口 $Port 可连接"

$out1 = Join-Path $tmp "round1"
$o1 = & $Python $nl --round 1 --provider api --template v1 --base-url "http://127.0.0.1:$Port/v1" --model "mock-replay-round1" --out-dir $out1 --log-path $tLog --prompt-dir $tPrompt 2>&1
$e1 = $LASTEXITCODE
$o1 | ForEach-Object { "    $_" }
$n1 = @(Get-ChildItem $out1 -Filter "round1_q*.sql" -ErrorAction SilentlyContinue).Count
Check "第一轮 api 通道退出码为 0" ($e1 -eq 0) "exit=$e1"
Check "第一轮落盘 14 份 SQL" ($n1 -eq 14) "$n1/14"

Stop-Process -Id $srv.Id -Force -ErrorAction SilentlyContinue      # 第二轮换桩服务进程（轮次在启动时读环境变量）
Start-Sleep -Milliseconds 600
$srv = Start-Mock "2"
$out2 = Join-Path $tmp "round2"
$o2 = & $Python $nl --round 2 --provider api --template v2 --base-url "http://127.0.0.1:$Port/v1" --model "mock-replay-round2" --out-dir $out2 --log-path $tLog --prompt-dir $tPrompt 2>&1
$e2 = $LASTEXITCODE
$o2 | ForEach-Object { "    $_" }
$n2 = @(Get-ChildItem $out2 -Filter "round2_q*.sql" -ErrorAction SilentlyContinue).Count
Check "第二轮 api 通道退出码为 0" ($e2 -eq 0) "exit=$e2"
Check "第二轮落盘 14 份 SQL" ($n2 -eq 14) "$n2/14"

# 与 cache 通道（第 14 周正式留存的证据文件）逐字比对 SQL 正文
function Body($p) { (Get-Content -LiteralPath $p -Raw) -split "`r?`n" | Where-Object { $_ -notmatch '^--' -and $_.Trim() -ne '' } }
$diff = @()
foreach ($r in @(@{d = "04_首轮SQL"; o = $out1; tag = "round1" }, @{ d = "05_第二轮SQL"; o = $out2; tag = "round2" })) {
    foreach ($f in Get-ChildItem (Join-Path $base $r.d) -Filter "$($r.tag)_q*.sql") {
        $b = Join-Path $r.o $f.Name
        if (-not (Test-Path $b)) { $diff += "$($f.Name):缺失"; continue }
        $ba = (Body $f.FullName) -join "`n"
        $bb = (Body $b) -join "`n"
        if ($ba -ne $bb) { $diff += $f.Name }
    }
}
Check "api 通道 SQL 与 cache 通道逐字一致" ($diff.Count -eq 0) $(if ($diff.Count -eq 0) { "28/28 相同" } else { "不一致：" + ($diff -join ",") })

$reqs = if (Test-Path $mockLog) { @(Get-Content $mockLog) } else { @() }
Check "桩服务收到 2 次真实 HTTP 请求" ($reqs.Count -eq 2) "$($reqs.Count) 条"
$authOk = ($reqs | Where-Object { ($_ | ConvertFrom-Json).auth_bearer_present } ).Count
Check "每个请求都带 Bearer 鉴权头" ($authOk -eq $reqs.Count -and $reqs.Count -gt 0) "$authOk/$($reqs.Count)"
$qcnt = ($reqs | ForEach-Object { ($_ | ConvertFrom-Json).qid_count } | Sort-Object -Unique) -join "/"
Check "请求体包含全部 14 个题号" ($qcnt -eq "14") "qid_count=$qcnt"
if ($reqs.Count -gt 0) { "    请求日志首条：" + $reqs[0] }

""
"【情形 2】服务不可达：停掉桩服务后再调 api 通道"
Stop-Process -Id $srv.Id -Force -ErrorAction SilentlyContinue
Start-Sleep -Milliseconds 800
$dead = Join-Path $tmp "dead"
$o3 = & $Python $nl --round 1 --provider api --template v1 --base-url "http://127.0.0.1:$Port/v1" --model "mock-replay-round1" --out-dir $dead --log-path $tLog --prompt-dir $tPrompt 2>&1
$e3 = $LASTEXITCODE
$o3 | ForEach-Object { "    $_" }
$n3 = @(Get-ChildItem $dead -Filter "*.sql" -ErrorAction SilentlyContinue).Count
Check "连接失败退出码为 4" ($e3 -eq 4) "exit=$e3"
Check "连接失败时不落盘任何 SQL" ($n3 -eq 0) "$n3 个文件"

""
"【情形 3】服务返回 500：桩服务在错误模式下重启"
$env:MOCK_STATUS = "500"
$srv2 = Start-Process -FilePath $Python -ArgumentList @($mock, "--port", $Port) -PassThru -WindowStyle Hidden
for ($i = 0; $i -lt 50; $i++) {
    try { $c = New-Object Net.Sockets.TcpClient; $c.Connect("127.0.0.1", $Port); $c.Close(); break } catch { Start-Sleep -Milliseconds 200 }
}
$bad = Join-Path $tmp "bad"
$o4 = & $Python $nl --round 1 --provider api --template v1 --base-url "http://127.0.0.1:$Port/v1" --model "mock-replay-round1" --out-dir $bad --log-path $tLog --prompt-dir $tPrompt 2>&1
$e4 = $LASTEXITCODE
$o4 | ForEach-Object { "    $_" }
$n4 = @(Get-ChildItem $bad -Filter "*.sql" -ErrorAction SilentlyContinue).Count
Check "HTTP 500 退出码为 4" ($e4 -eq 4) "exit=$e4"
Check "HTTP 500 时不落盘任何 SQL" ($n4 -eq 0) "$n4 个文件"
Stop-Process -Id $srv2.Id -Force -ErrorAction SilentlyContinue

""
"【情形 4】未设密钥时的兜底提示"
$env:NL2SQL_API_KEY = ""
$o5 = & $Python $nl --round 1 --provider api --template v1 --base-url "http://127.0.0.1:$Port/v1" --out-dir (Join-Path $tmp "nokey") --log-path $tLog --prompt-dir $tPrompt 2>&1
$e5 = $LASTEXITCODE
$o5 | ForEach-Object { "    $_" }
Check "缺密钥退出码为 2" ($e5 -eq 2) "exit=$e5"

""
"--------------------------------------------------------------"
"合计：PASS $pass 项，FAIL $fail 项"
"运行日志：$mockLog"
if (Test-Path $mockLog) { Get-Content $mockLog | ForEach-Object { "    $_" } }
if ($fail -gt 0) { "结论：存在失败项" } else { "结论：api 通道链路（请求构造 → HTTP 往返 → 响应解析 → QNN 切分 → 落盘 → 记账）全部通过" }
"--------------------------------------------------------------"
exit $(if ($fail -gt 0) { 1 } else { 0 })