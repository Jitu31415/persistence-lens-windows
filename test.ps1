$ErrorActionPreference = 'Continue'
$dir = 'C:\Program Files\MyWatchdog'; $svc = 'MyWatchdogService'
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
Add-Type @'
using System; using System.Runtime.InteropServices; using System.Text; using System.Collections.Generic;
public static class W {
  [DllImport("kernel32.dll")] public static extern uint WTSGetActiveConsoleSessionId();
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint p);
  public struct R { public int l,t,r,b; }
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out R r);
  public delegate bool P(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] public static extern bool EnumWindows(P p, IntPtr l);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern IntPtr FindWindow(string c, string t);
  public static IntPtr Find(string t) { return FindWindow(null, t); }
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern IntPtr FindWindowEx(IntPtr p, IntPtr a, string c, string t);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern IntPtr SendMessage(IntPtr h, uint m, IntPtr w, string l);
  [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
  public static List<string> List() { var o = new List<string>(); EnumWindows((h,l)=>{ if(IsWindowVisible(h)){ var s=new StringBuilder(200); GetWindowText(h,s,200); uint p; GetWindowThreadProcessId(h,out p); R r; GetWindowRect(h,out r); if(s.Length>0) o.Add(p+" ["+(r.r-r.l)+"x"+(r.b-r.t)+"] "+s); } return true; }, IntPtr.Zero); return o; }
}
'@
function Say($t) { "`n=== $t" }
function Shot($name) { try { $b=[Windows.Forms.Screen]::PrimaryScreen.Bounds; $i=New-Object Drawing.Bitmap $b.Width,$b.Height; [Drawing.Graphics]::FromImage($i).CopyFromScreen(0,0,0,0,$i.Size); $i.Save("$PWD\$name.png") } catch { "screenshot failed: $_" } }
function State($when) { $s=(Get-Service $svc -ErrorAction SilentlyContinue).Status; $p=@(Get-Process guardian -ErrorAction SilentlyContinue); "${when}: service=$(if($s){$s}else{'none'}) guardian=$($p.Count) session=$($p.SessionId -join ',')" }

Say 'Machine'
(Get-CimInstance Win32_OperatingSystem).Caption + ' ' + [Environment]::OSVersion.Version
"test session $((Get-Process -Id $PID).SessionId), console session $([W]::WTSGetActiveConsoleSessionId()), screen $([Windows.Forms.Screen]::PrimaryScreen.Bounds)"

Add-Type -MemberDefinition '[DllImport("kernel32.dll")] public static extern bool IsProcessorFeaturePresent(int f);' -Name C -Namespace N
"processor: $((Get-CimInstance Win32_Processor | Select-Object -First 1).Name), AVX-512: $([N.C]::IsProcessorFeaturePresent(41)), battery: $([bool](Get-CimInstance Win32_Battery))"

Say 'Remove the Visual C++ runtime, as on a new Windows'
$keys='HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*','HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*'
Get-ItemProperty $keys -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -match 'Visual C\+\+ (2015|2017|2019|2022|v14).*x64' -and $_.QuietUninstallString } | ForEach-Object { "removing $($_.DisplayName)"; cmd /c $_.QuietUninstallString }
Get-ItemProperty $keys -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -match 'Visual C\+\+ (2022|v14).*X64 (Minimum|Additional) Runtime' } | ForEach-Object { "removing $($_.DisplayName)"; Start-Process msiexec "/x $($_.PSChildName) /qn /norestart IGNOREDEPENDENCIES=ALL" -Wait }
foreach ($f in Get-ChildItem C:\Windows\System32\vcruntime140*.dll,C:\Windows\System32\msvcp140*.dll | Where-Object Name -notmatch 'clr0400') { takeown /F $f.FullName /A | Out-Null; icacls $f.FullName /grant 'Administrators:F' | Out-Null; Rename-Item $f.FullName ($f.Name + '.away') -ErrorAction Continue }
foreach ($f in 'vcruntime140.dll','vcruntime140_1.dll','msvcp140.dll','msvcp140_1.dll') { "$f present: $(Test-Path C:\Windows\System32\$f)" }

Say 'Install'
$t=Get-Date; $p=Start-Process release_build\Output\GuardianSetup.exe '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /LOG=setup.log' -PassThru
if (-not $p.WaitForExit(300000)) { 'installer still running after 5 minutes'; Shot 'install-stuck' }
"exit $($p.ExitCode) after $([int]((Get-Date)-$t).TotalSeconds) s"
Get-Content setup.log | Select-String 'Filename:|exit code|error|fail' | Where-Object Line -notmatch 'Dest filename' | Select-Object -Last 6 | ForEach-Object Line
"old runtime left out of the app folder: $(-not (Test-Path "$dir\msvcp140.dll"))"
"runtime now present: $(Test-Path C:\Windows\System32\vcruntime140.dll)"
State 'right after install'; Start-Sleep 25; State '25 s later'
"service log:"; Get-Content "$dir\service_host.log" -ErrorAction SilentlyContinue | Select-Object -Last 12
"app log:"; Get-Content "$dir\hydra.log" -ErrorAction SilentlyContinue | Select-Object -Last 12
Get-WinEvent -FilterHashtable @{LogName='System';ProviderName='Service Control Manager';StartTime=$t} -ErrorAction SilentlyContinue | Where-Object Message -match 'Telemetry|MyWatchdog' | Select-Object -First 6 | ForEach-Object { "event: $($_.Message -replace '\s+',' ')" }

function Why($since) {
  Get-WinEvent -FilterHashtable @{LogName='Application';StartTime=$since} -ErrorAction SilentlyContinue | Where-Object Message -match 'service_host|guardian|MyWatchdog' | Select-Object -First 4 | ForEach-Object { "  app event: $(($_.Message -replace '\s+',' ').Substring(0,[Math]::Min(500,($_.Message -replace '\s+',' ').Length)))" }
  Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Windows Defender/Operational';StartTime=$since} -ErrorAction SilentlyContinue | Select-Object -First 4 | ForEach-Object { "  defender $($_.Id): $(($_.Message -replace '\s+',' ').Substring(0,[Math]::Min(300,($_.Message -replace '\s+',' ').Length)))" }
  "  unpack folders: $((Get-ChildItem C:\Windows\Temp,C:\Windows\SystemTemp -Directory -Filter 'onefile*' -ErrorAction SilentlyContinue | ForEach-Object { "$($_.Name) $(@(Get-ChildItem $_.FullName -Recurse -File).Count) files" }) -join '; ')"
}
if ((Get-Service $svc).Status -ne 'Running') { Say 'Why it did not start'; Why $t
  $o=Start-Process "$dir\service_host.exe" 'debug' -PassThru -NoNewWindow -RedirectStandardError err.txt -RedirectStandardOutput out.txt; if (-not $o.WaitForExit(15000)) { $o.Kill($true) }; "  run by hand: exit $($o.ExitCode)"; Get-Content err.txt,out.txt | Select-Object -Last 15 }
if ($env:PART -eq 'starts') {
  Say 'Start the service program ten times from a second, unlocked service'
  sc.exe create StartTest binPath= "\`"$dir\service_host.exe\`"" start= demand obj= LocalSystem | Out-Null
  for ($n=1; $n -le 10; $n++) { $s0=Get-Date; $r=(sc.exe start StartTest | Out-String) -replace '\s+',' '; Start-Sleep 3; $st=(Get-Service StartTest).Status; "$n $st after $([int]((Get-Date)-$s0).TotalMilliseconds) ms $(if($st -ne 'Running'){$r})"; if ($st -ne 'Running') { Why $s0 }; sc.exe stop StartTest | Out-Null; Start-Sleep 2 }
}
if (-not (Get-Process guardian -ErrorAction SilentlyContinue)) {
  Say 'Not running, so try what a restart would do'
  sc.exe start $svc; Start-Sleep 45; State 'after starting the service again'
  Get-Content "$dir\hydra.log" -ErrorAction SilentlyContinue | Select-Object -Last 8
}

Say 'Locks'
"sc stop:";   sc.exe stop $svc | Select-Object -Last 3
"sc delete:"; sc.exe delete $svc | Select-Object -Last 3
"delete a file:"; try { Remove-Item "$dir\model.onnx" -ErrorAction Stop; 'DELETED' } catch { "refused: $($_.Exception.Message)" }
"end the app:"; Stop-Process -Name guardian -Force -ErrorAction SilentlyContinue; Start-Sleep 1; State 'after 1 s'; Start-Sleep 12; State 'after 13 s'

if ($env:PART -eq 'use') {
Say 'Use'
& C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe /nologo /target:winexe /out:win.exe win.cs
Add-Type -MemberDefinition '[DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h,int n);' -Name S -Namespace N
function Title($h) { $s=New-Object Text.StringBuilder 200; [void][W]::GetWindowText($h,$s,200); "$s" }
function Try-Window($title,$text,$w,$h,$seconds) {
  Set-Content text.txt $text -Encoding utf8; $p=Start-Process .\win.exe "`"$title`" $w $h" -PassThru -WorkingDirectory $PWD
  for ($i=0; $i -lt 40 -and [W]::Find($title) -eq [IntPtr]::Zero; $i++) { Start-Sleep -Milliseconds 100 }
  $h1=[W]::Find($title); [void][W]::SetForegroundWindow($h1); Start-Sleep -Milliseconds 300; "'$title' opened: $($h1 -ne [IntPtr]::Zero), in front: $([W]::GetForegroundWindow() -eq $h1)"; Shot ($title -replace '\W','-')
  $t0=Get-Date; $min=0
  while (((Get-Date)-$t0).TotalSeconds -lt $seconds) {
    if ($p.HasExited) { "  closed after $([int]((Get-Date)-$t0).TotalSeconds) s, minimised $min times before that"; return }
    if ([W]::IsIconic($h1)) { $min++; "  minimised after $([int]((Get-Date)-$t0).TotalSeconds) s; opening it again"; Start-Sleep 1; [void][N.S]::ShowWindow($h1,9); [void][W]::SetForegroundWindow($h1) }
    Start-Sleep -Milliseconds 500 }
  "  still open after $seconds s, minimised $min times"; Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
}
Try-Window 'Harmless window' 'The river bank moved again this year and the village moved with it' 900 600 35
Try-Window 'Small window' 'hello' 400 200 35
Try-Window 'Tiny window' 'OK' 220 120 35
$n=0; foreach ($f in Get-ChildItem C:\Windows\Web -Recurse -Filter *.jpg | Sort-Object Length -Descending | Select-Object -First 14) { $n++; $small=$n % 2; "picture $($f.Name)"; Try-Window "Picture $n" "image:$($f.FullName)" $(if($small){380}else{1000}) $(if($small){260}else{700}) 25 }
$cores=[Environment]::ProcessorCount; $g=Get-Process guardian | Select-Object -First 1; $c0=$g.TotalProcessorTime.TotalSeconds; Start-Sleep 40; $g.Refresh(); "processor time in 40 s, nothing changing: $([Math]::Round($g.TotalProcessorTime.TotalSeconds-$c0,1)) s on $cores cores; memory $([int]($g.WorkingSet64/1MB)) MB"
Try-Window 'Listed words' ('erotica ' * 9) 900 600 100
$ok = -join [char[]](0x09A8,0x09A6,0x09C0,0x09B0,0x0020,0x09AA,0x09BE,0x09A1,0x09BC,0x09C7,0x0020,0x0997,0x09C1,0x09A6,0x09BE,0x09AE,0x0020,0x0986,0x099B,0x09C7,0x0020); $rude = -join [char[]](0x099A,0x09CB,0x09A6,0x09A8,0x0020)   # warehouse; a listed word
Try-Window 'Harmless Bangla' ($ok * 6) 900 600 60
Try-Window 'Listed Bangla' ($rude * 9) 900 600 100
Say 'Picture check: a copy that flags everything has to close the window'
$copy="$env:TEMP\guardian-copy"; New-Item -ItemType Directory $copy -Force | Out-Null; robocopy $dir $copy /E /XF *.log guardian.lock /NFL /NDL /NJH /NJS | Out-Null; '{"threshold": 0.0}' | Set-Content "$copy\config.json" -Encoding ascii
$c=Start-Process "$copy\guardian.exe" -WorkingDirectory $copy -PassThru; Start-Sleep 6; "copy running: $(-not $c.HasExited)"
Try-Window 'Flagged picture' 'hello' 900 600 60
Stop-Process -Id $c.Id -Force -ErrorAction SilentlyContinue; Get-Content "$copy\hydra.log" | Select-Object -Last 14
Say 'Log of the installed app'
Get-Content "$dir\hydra.log" | Select-Object -Last 40
}

if ($env:PART -eq 'uninstall') {
Say 'Uninstall: password typed as soon as the box opens'
New-Item -ItemType Directory recovered -Force | Out-Null
for ($n=1; $n -le 4; $n++) {
  $u=Start-Process 'uninstall guardian.exe' -WorkingDirectory $PWD -PassThru
  for ($i=0; $i -lt 200 -and [W]::Find('Password prompt') -eq [IntPtr]::Zero; $i++) { Start-Sleep -Milliseconds 100 }
  $h=[W]::Find('Password prompt'); $t0=Get-Date; [void][W]::SetForegroundWindow($h); Start-Sleep -Milliseconds 400
  "attempt ${n}: box open $($h -ne [IntPtr]::Zero), in front $([W]::GetForegroundWindow() -eq $h)"
  if ([W]::GetForegroundWindow() -eq $h) { [Windows.Forms.SendKeys]::SendWait('God{ENTER}') } else { $e=[W]::FindWindowEx($h,[IntPtr]::Zero,'Edit',$null); [void][W]::SendMessage($e,0x0C,[IntPtr]::Zero,'God'); [void][W]::PostMessage($e,0x100,[IntPtr]13,[IntPtr]::Zero); [void][W]::PostMessage($e,0x101,[IntPtr]13,[IntPtr]::Zero) }
  "  submitted $([int]((Get-Date)-$t0).TotalMilliseconds) ms after the box opened"
  Start-Sleep 2; Shot "after-$n"
  for ($i=0; $i -lt 60 -and -not $u.HasExited; $i++) { Start-Sleep 1; if ($i -in 8,30) { Shot "during-$n-$i"; [W]::List() } }
  "  uninstaller ended: $($u.HasExited) after $([int]((Get-Date)-$t0).TotalSeconds) s, exit code $(if($u.HasExited){$u.ExitCode})"
  State '  now'
  if (-not (Test-Path $dir) -or -not (Get-Service $svc -ErrorAction SilentlyContinue)) { break }
  Get-Process | Where-Object { $_.Path -like '*uninstall guardian.exe' } | Stop-Process -Force -ErrorAction SilentlyContinue; Start-Sleep 3
}
Shot 'end'; Start-Sleep 15; State '15 s later'
"folder left: $(Test-Path $dir)  files: $(@(Get-ChildItem $dir -Recurse -File -ErrorAction SilentlyContinue).Count)"
"service registry key left: $(Test-Path HKLM:\SYSTEM\CurrentControlSet\Services\$svc)"
"entry in Installed apps left: $([bool](Get-ItemProperty $keys -ErrorAction SilentlyContinue | Where-Object { $_.PSPath -match 'is1' -and ($_.InstallLocation -like '*MyWatchdog*') }))"
'app log:'; Get-Content "$dir\hydra.log" -ErrorAction SilentlyContinue | Select-Object -Last 6
}
