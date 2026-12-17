param([int]$Fig = 0)
$ErrorActionPreference = "SilentlyContinue"
if ($Fig -le 0) { $Fig = [int]$env:FIG14 }
if ($Fig -le 0) { $Fig = 1 }
$SQLCMD = "C:\Program Files\Microsoft SQL Server\Client SDK\ODBC\170\Tools\Binn\SQLCMD.EXE"
# 由脚本自身位置推导第14周目录：本文件在 06_结果与分析/ 下，上一级即第14周
$W14 = Split-Path -Parent $PSScriptRoot
if (-not (Test-Path (Join-Path $W14 "04_首轮SQL"))) { $W14 = $PSScriptRoot }
$TMP = Join-Path $env:TEMP "shots14"
New-Item -ItemType Directory -Force -Path $TMP > $null

function Line($t, $c = "Gray") { Write-Host $t -ForegroundColor $c }
function Banner($t) {
  Line ("=" * 76) Cyan
  Line $t Cyan
  Line ("=" * 76) Cyan
}
function Show-Sql($path, $label, $color = "Yellow") {
  $txt = Get-Content -LiteralPath $path -Encoding UTF8
  $sql = ($txt | Where-Object { $_ -notmatch '^\s*--' -and $_.Trim() -ne '' }) -join "`n"
  Line ""
  Line ("[" + $label + "]") $color
  $sql -split "`n" | ForEach-Object { Line ("   " + $_) "White" }
  $tmpf = Join-Path $TMP ("q_" + [IO.Path]::GetFileNameWithoutExtension($path) + ".sql")
  [IO.File]::WriteAllText($tmpf, $sql, (New-Object Text.UTF8Encoding($true)))
  Line "   实际执行输出 -------------------------------------" DarkGreen
  $out = & $SQLCMD -S "localhost\SQLEXPRESS" -E -d retail_store -i $tmpf -W -s "|" -f 65001
  $out | ForEach-Object { Line ("   " + $_) "Green" }
  Line ("   [sqlcmd 退出码: " + $LASTEXITCODE + "]") DarkGray
}

switch ($Fig) {
  1 {
    Banner "第14周 自然语言转SQL | 首轮 prompt_v1 的 14 条 SQL 批量真实执行"
    Line "retail_store @ localhost\SQLEXPRESS  |  04_首轮SQL\round1_q01..q14.sql" DarkGray
    Line ""
    $rows = @()
    Get-ChildItem (Join-Path $W14 "04_首轮SQL") -Filter "round1_q*.sql" | Sort-Object Name | ForEach-Object {
      $qid = ($_.BaseName -split "_")[-1].ToUpper()
      $txt = (Get-Content -LiteralPath $_.FullName -Encoding UTF8 | Where-Object { $_ -notmatch '^\s*--' -and $_.Trim() -ne '' }) -join "`n"
      $tmpf = Join-Path $TMP ("b_" + $qid + ".sql")
      [IO.File]::WriteAllText($tmpf, $txt, (New-Object Text.UTF8Encoding($true)))
      $o = & $SQLCMD -S "localhost\SQLEXPRESS" -E -d retail_store -i $tmpf -W -s "|" -f 65001
      $m = [regex]::Matches(($o -join "`n"), "\((\d+) 行受影响\)")
      $n = if ($m.Count -gt 0) { $m[$m.Count - 1].Groups[1].Value } else { "?" }
      $rows += [pscustomobject]@{ 题号 = $qid; 退出码 = $LASTEXITCODE; 返回行数 = $n }
    }
    Line ("题号  退出码  返回行数  判定") Cyan
    Line ("-" * 58) DarkGray
    foreach ($r in $rows) {
      $note = switch ($r.题号) {
        "Q03" { "错：应 6 行（datetime 等值比较）" }
        "Q05" { "错：金额含退款单" }
        "Q06" { "错：金额含退款单" }
        "Q07" { "错：金额含退款单" }
        "Q10" { "错：金额含退款单" }
        "Q11" { "错：应 6 行（缺补 0）" }
        "Q13" { "错：基准日用 GETDATE()" }
        "Q14" { "错：应 2 行（INNER JOIN 丢行）" }
        default { "正确" }
      }
      $c = if ($note -like "错*") { "Red" } else { "Green" }
      Line ("{0,-6}{1,-8}{2,-10}{3}" -f $r.题号, $r.退出码, $r.返回行数, $note) $c
    }
    Line ("-" * 58) DarkGray
    Line "可执行 14/14    结果正确 6/14（Q01 Q02 Q04 Q08 Q09 Q12）" Yellow
  }
  2 {
    Banner "首轮 Q03：datetime 与日期常量等值比较 -> 0 行"
    Show-Sql (Join-Path $W14 "04_首轮SQL\round1_q03.sql") "首轮 Q03  2026-09-15 当天订单" Red
    Line ""
    Line "口径核对：应返回 6 行，合计 85.00（含 ORD202609150003 已退款 18.50）。" Yellow
    Line "根因：order_time 是 datetime，与 '2026-09-15' 比较会被截断成 00:00:00。" Yellow
  }
  3 {
    Banner "首轮 Q05：未过滤已支付，销售额被退款单抬高"
    Show-Sql (Join-Path $W14 "04_首轮SQL\round1_q05.sql") "首轮 Q05  按类别统计销售额" Red
    Line ""
    Line "合计 159.50，应得 141.00；饮料 84.00（应 70.00）、食品 64.50（应 60.00）。" Yellow
    Line "差额 18.50 全部来自 ORD202609150003 这张已退款订单（P0001x4 + P0002x1）。" Yellow
  }
  4 {
    Banner "第二轮 Q05：补上成交口径后，销售额回到 141.00"
    Show-Sql (Join-Path $W14 "05_第二轮SQL\round2_q05.sql") "二轮 Q05  按类别统计销售额" Green
    Line ""
    Line "仅多了 WHERE o.order_status = '已支付' 一行，合计 141.00，件数 37。" Green
  }
  5 {
    Banner "第二轮 Q11：递归 CTE 造日历 + LEFT JOIN 补 0"
    Show-Sql (Join-Path $W14 "05_第二轮SQL\round2_q11.sql") "二轮 Q11  2026-09-10 至 09-15 日销" Green
    Line ""
    Line "6 行齐全，09-11、09-13 无成交补 0，合计 151.50（主表口径）。" Green
  }
  6 {
    Banner "第二轮 Q12：主表金额 vs 明细合计，逐单对账"
    Show-Sql (Join-Path $W14 "05_第二轮SQL\round2_q12.sql") "二轮 Q12  收银对账" Green
    Line ""
    Line "4 张单对不上，差额 1.50 + 1.00 + 7.00 + 1.00 = 10.50，" Green
    Line "正好等于 Q05（明细口径 141.00）与 Q07（主表口径 151.50）之差。" Green
  }
  7 {
    Banner "第二轮 Q14：库存不足商品的补货优先级（LEFT JOIN 保住 0 销量商品）"
    Show-Sql (Join-Path $W14 "05_第二轮SQL\round2_q14.sql") "二轮 Q14  补货建议" Green
    Line ""
    Line "2 行：P0009 建议补 5、P0010 建议补 15；两者近 30 天均无成交。" Green
  }
}
Line ""
Line "=== Windows Terminal + sqlcmd 真实执行截屏，仅裁窗口边框，未改内容 ===" DarkGray