# 真实终端截图工具
# 做法：用一个可读的窗口标题在新标签里跑命令 -> 按标题找到承载它的窗口（Win11 默认终端是 Windows Terminal，窗口属于它的进程）->
#      最大化置前、按需缩小字号 -> 命令跑完后整屏截图（真实屏幕像素）-> 还原窗口 -> 关掉这个标签。
# 用法：
#   pwsh -NoProfile -File capture_window.ps1 -Cmd "<窗口里执行的命令>" -Out "C:\...\图1.png" `
#        [-Title "第15周 数据集检查 v2"] [-ZoomOut 3] [-ScrollTop] [-TimeoutSec 300]
param(
    [Parameter(Mandatory = $true)][string]$Cmd,
    [Parameter(Mandatory = $true)][string]$Out,
    [string]$Title = "截图",
    [int]$ZoomOut = 0,
    [switch]$ScrollTop,
    [switch]$ScrollEnd,
    [int]$TimeoutSec = 300,
    [int]$SettleMs = 1200
)

Add-Type -AssemblyName System.Drawing, System.Windows.Forms
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class WinCap5 {
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int n);
}
"@

$tag = $Title
$flag = Join-Path $env:TEMP ("capdone_" + $tag + ".txt")

$full = "`$Host.UI.RawUI.WindowTitle='$tag'; " + $Cmd.TrimEnd() +
        "; Set-Content -LiteralPath '$flag' -Value DONE"

$p = Start-Process -FilePath "pwsh.exe" -ArgumentList "-NoProfile", "-NoExit", "-Command", $full -PassThru

# 等承载窗口出现：按窗口标题精确匹配（标题先是唯一标记，找到后再改成可读标题）
$proc = $null
$t0 = Get-Date
while (((Get-Date) - $t0).TotalSeconds -lt 30) {
    $proc = Get-Process | Where-Object { $_.MainWindowTitle -eq $tag } | Select-Object -First 1
    if ($proc) { break }
    Start-Sleep -Milliseconds 300
}
if (-not $proc) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue; throw "找不到标题为 $tag 的窗口：$Out" }

$h = $proc.MainWindowHandle
[WinCap5]::ShowWindow($h, 3) | Out-Null      # SW_MAXIMIZE
[WinCap5]::SetForegroundWindow($h) | Out-Null
Start-Sleep -Milliseconds 900

# 缩小字号，让一行能放下更长的输出
for ($i = 0; $i -lt $ZoomOut; $i++) {
    [System.Windows.Forms.SendKeys]::SendWait("^-")
    Start-Sleep -Milliseconds 220
}
Start-Sleep -Milliseconds 400

# 等命令跑完
$t0 = Get-Date
while (-not (Test-Path -LiteralPath $flag)) {
    if (((Get-Date) - $t0).TotalSeconds -gt $TimeoutSec) { break }
    Start-Sleep -Milliseconds 400
}
$done = Test-Path -LiteralPath $flag
Start-Sleep -Milliseconds 600

# 需要看开头时滚到缓冲区顶部
if ($ScrollTop) {
    [WinCap5]::SetForegroundWindow($h) | Out-Null
    [System.Windows.Forms.SendKeys]::SendWait("^{HOME}")
    Start-Sleep -Milliseconds 500
}
if ($ScrollEnd) {
    [WinCap5]::SetForegroundWindow($h) | Out-Null
    [System.Windows.Forms.SendKeys]::SendWait("^{END}")
    Start-Sleep -Milliseconds 500
}
Start-Sleep -Milliseconds $SettleMs

# 整屏截图（真实像素）
$bounds = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$bmp = New-Object System.Drawing.Bitmap($bounds.Width, $bounds.Height)
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($bounds.X, $bounds.Y, 0, 0, $bmp.Size)
New-Item -ItemType Directory -Force (Split-Path $Out -Parent) | Out-Null
$bmp.Save($Out, [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $bmp.Dispose()

# 还原窗口，再关掉这个标签
[WinCap5]::ShowWindow($h, 9) | Out-Null
Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
Remove-Item -LiteralPath $flag -ErrorAction SilentlyContinue

$state = if ($done) { "已完成" } else { "超时" }
"{0} {1} {2}x{3}" -f $state, (Split-Path $Out -Leaf), $bounds.Width, $bounds.Height | Write-Output