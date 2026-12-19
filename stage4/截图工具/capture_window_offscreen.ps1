# 离屏窗口截图：不依赖可见桌面，直接让目标窗口把自己画到内存位图（PrintWindow）。
# 用途：远程/锁屏状态下屏幕截图全黑时，仍能取到真实终端窗口内容。
# 用法：pwsh -NoProfile -File capture_window_offscreen.ps1 -Cmd "<命令>" -Out "C:\...\图.png" [-Title "标签"] [-ZoomOut 2] [-TimeoutSec 120]
param(
    [Parameter(Mandatory = $true)][string]$Cmd,
    [Parameter(Mandatory = $true)][string]$Out,
    [string]$Title = "截图",
    [int]$ZoomOut = 0,
    [int]$TimeoutSec = 120,
    [int]$ZoomPauseMs = 250,
    [int]$Width = 0,
    [int]$Height = 0,
    [switch]$ScrollTop,
    [switch]$ScrollEnd
)

Add-Type -AssemblyName System.Drawing, System.Windows.Forms
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class PWin {
    [DllImport("shcore.dll")] public static extern int SetProcessDpiAwareness(int v);
    [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr hwnd, IntPtr hdc, uint flags);
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hwnd, out RECT r);
    [DllImport("user32.dll")] public static extern bool MoveWindow(IntPtr hwnd, int x, int y, int w, int h, bool repaint);
    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int n);
}
"@
# 先让本进程识别物理像素，否则高 DPI 下 GetWindowRect 返回逻辑尺寸，截出来的图右半边被裁掉
try { [PWin]::SetProcessDpiAwareness(2) | Out-Null } catch { }

$flag = Join-Path $env:TEMP ("pwdone_" + $Title + ".txt")
Remove-Item -LiteralPath $flag -ErrorAction SilentlyContinue
if (Test-Path -LiteralPath $Out) { Remove-Item -LiteralPath $Out -Force }

$full = "`$Host.UI.RawUI.WindowTitle='$Title'; " + $Cmd.TrimEnd() + "; Set-Content -LiteralPath '$flag' -Value DONE"
$p = Start-Process -FilePath "pwsh.exe" -ArgumentList "-NoProfile", "-NoExit", "-Command", $full -PassThru

$proc = $null
$t0 = Get-Date
while (((Get-Date) - $t0).TotalSeconds -lt 30) {
    $proc = Get-Process | Where-Object { $_.MainWindowTitle -eq $Title } | Select-Object -First 1
    if ($proc) { break }
    Start-Sleep -Milliseconds 300
}
if (-not $proc) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue; throw "找不到标题为 $Title 的窗口" }

$h = $proc.MainWindowHandle
if ($Width -gt 0 -and $Height -gt 0) {
    # 屏外大窗：窗口比屏幕宽也能被 PrintWindow 完整渲染，行宽足够放下长断言
    [PWin]::MoveWindow($h, 40, 40, $Width, $Height, $true) | Out-Null
} else {
    [PWin]::ShowWindow($h, 3) | Out-Null
}
[PWin]::SetForegroundWindow($h) | Out-Null
Start-Sleep -Milliseconds 900

for ($i = 0; $i -lt $ZoomOut; $i++) {
    [System.Windows.Forms.SendKeys]::SendWait("^-")
    Start-Sleep -Milliseconds $ZoomPauseMs
}
Start-Sleep -Milliseconds 400

$t0 = Get-Date
while (-not (Test-Path -LiteralPath $flag)) {
    if (((Get-Date) - $t0).TotalSeconds -gt $TimeoutSec) { break }
    Start-Sleep -Milliseconds 400
}
$done = Test-Path -LiteralPath $flag
Start-Sleep -Milliseconds 800

if ($ScrollTop) { [PWin]::SetForegroundWindow($h) | Out-Null; [System.Windows.Forms.SendKeys]::SendWait("^{HOME}"); Start-Sleep -Milliseconds 600 }
if ($ScrollEnd) { [PWin]::SetForegroundWindow($h) | Out-Null; [System.Windows.Forms.SendKeys]::SendWait("^{END}"); Start-Sleep -Milliseconds 600 }
Start-Sleep -Milliseconds 500

$r = New-Object PWin+RECT
[PWin]::GetWindowRect($h, [ref]$r) | Out-Null
$w = $r.Right - $r.Left; $hh = $r.Bottom - $r.Top
$bmp = New-Object System.Drawing.Bitmap($w, $hh)
$g = [System.Drawing.Graphics]::FromImage($bmp)
$hdc = $g.GetHdc()
$ok = [PWin]::PrintWindow($h, $hdc, 2)   # 2 = PW_RENDERFULLCONTENT
$g.ReleaseHdc($hdc)
New-Item -ItemType Directory -Force (Split-Path $Out -Parent) | Out-Null
$bmp.Save($Out, [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $bmp.Dispose()

[PWin]::ShowWindow($h, 9) | Out-Null
Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
Remove-Item -LiteralPath $flag -ErrorAction SilentlyContinue

$state = if ($done) { "已完成" } else { "超时" }
"{0} {1} {2}x{3} PrintWindow={4}" -f $state, (Split-Path $Out -Leaf), $w, $hh, $ok | Write-Output
