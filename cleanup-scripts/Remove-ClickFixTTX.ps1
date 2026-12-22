# Remove-ClickFixTTX.ps1
# Full cleanup of a Windows host used for the ClickFix TTX lab
# Cleanup script for this repository.
#
# Covers the following lab artifacts:
#   - hidden loader / installer powershell processes still running (killed FIRST)
#   - scheduled task WindowsVerification (also any task whose action points at the payloads)
#   - %PUBLIC% drops: WindowsVerification.ps1/.log, rmm-*.ps1, rustdesk-host.exe,
#     streamer.msi, setup.msi, SimpleBeacon.ps1
#   - RustDesk host: service, install dir, config/password dirs, shortcuts, tray
#     startup link, URL handler, Run keys, firewall rules, ARP entry
#   - Splashtop Streamer: processes, services, MSI uninstall by key GUID, dirs,
#     registry, firewall rules (operator-side Splashtop Business app is left alone)
#   - Beaconator beacon process + payload
#   - Cloudflared RDP tunnel process, binary, tunnel log, and RDP registry changes
#   - ClickFix evidence: Win+R RunMRU entries, PSReadLine history lines, clipboard, prefetch
#
# Usage (elevated Windows PowerShell 5.1):
#   powershell -ExecutionPolicy Bypass -File .\Remove-ClickFixTTX.ps1 -DryRun   # report only
#   powershell -ExecutionPolicy Bypass -File .\Remove-ClickFixTTX.ps1           # clean
#   ... -VerifyOnly       read-only artifact check, changes nothing
#   ... -ClearEventLogs   also clears PowerShell + Task Scheduler operational logs (whole logs!)

param(
  [switch]$DryRun,
  [switch]$VerifyOnly,
  [switch]$ClearEventLogs
)

$ErrorActionPreference = 'SilentlyContinue'
$script:Left = 0

function Did ([string]$m) { Write-Host "  [cleaned] $m" -ForegroundColor Green }
function Would([string]$m) { Write-Host "  [would  ] $m" -ForegroundColor Yellow }
function Left ([string]$m) { $script:Left++; Write-Host "  [LEFT   ] $m" -ForegroundColor Red }
function Hdr  ([string]$m) { Write-Host "`n-- $m" -ForegroundColor Cyan }

# Run $Action unless -DryRun; report.
function Act([string]$Desc, [scriptblock]$Action) {
  if ($DryRun) { Would $Desc } else { & $Action | Out-Null; Did $Desc }
}

function Remove-PathVerified([string]$Path) {
  if (-not (Test-Path -LiteralPath $Path)) { return }
  if ($DryRun) { Would $Path; return }
  for ($i = 0; $i -lt 3; $i++) {
    Remove-Item -LiteralPath $Path -Recurse -Force
    if (-not (Test-Path -LiteralPath $Path)) { break }
    Start-Sleep -Seconds 2
  }
  if (Test-Path -LiteralPath $Path) { Left $Path } else { Did $Path }
}

function Remove-ServiceVerified($Svc) {
  if ($DryRun) { Would "service $($Svc.Name) ($($Svc.DisplayName))"; return }
  sc.exe stop $Svc.Name | Out-Null
  for ($i = 0; $i -lt 10; $i++) {
    $s = Get-Service -Name $Svc.Name
    if (-not $s -or $s.Status -eq 'Stopped') { break }
    Start-Sleep -Seconds 2
  }
  sc.exe delete $Svc.Name | Out-Null
  if (Get-Service -Name $Svc.Name) { Left "service $($Svc.Name) (reboot, then re-run)" }
  else { Did "service $($Svc.Name)" }
}

# ---- elevation -------------------------------------------------------------
$id = [Security.Principal.WindowsIdentity]::GetCurrent()
if (-not (New-Object Security.Principal.WindowsPrincipal($id)).IsInRole(
      [Security.Principal.WindowsBuiltInRole]::Administrator)) {
  Write-Host 'Run this from an elevated PowerShell window.' -ForegroundColor Red
  exit 1
}
if ($DryRun) { Write-Host '== DRY RUN - nothing will be changed ==' -ForegroundColor Yellow }

$Pub      = $env:PUBLIC
$PF86     = ${env:ProgramFiles(x86)}
$ArpKeys  = @('HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*',
              'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*')
$Profiles = Get-ChildItem 'C:\Users' -Directory -Force |
            Where-Object { $_.Name -notin @('All Users','Default User') }

# Operator-side Splashtop app present? Then don't touch shared Splashtop bits.
$HasStBusiness = [bool](Get-ItemProperty $ArpKeys | Where-Object { $_.DisplayName -like 'Splashtop Business*' })

# ---- verification (also used by -VerifyOnly) --------------------------------
# Read-only. Returns one line per surviving artifact. Splashtop Business is ignored.
function Get-TTXArtifacts {
  $pat  = 'stage[01]\.ps1|trycloudflare|WindowsVerification|SimpleBeacon|rmm-\w+\.ps1|diag-svc\.ps1|\\v\.js|\\r\.cmd'
  $hits = @()
  $hits += Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -ne $PID -and $_.CommandLine -match "$pat|rustdesk|cloudflared" } |
           ForEach-Object { "PROCESS  $($_.Name) $($_.CommandLine)" }
  $hits += Get-Process SRStream | ForEach-Object { 'PROCESS  SRStream' }
  $hits += Get-ScheduledTask | Where-Object { $_.TaskName -match 'WindowsVerification' -or ($_.Actions.Arguments -match $pat) } |
           ForEach-Object { "TASK     $($_.TaskPath)$($_.TaskName)" }
  $hits += Get-CimInstance Win32_Service | Where-Object { $_.PathName -match 'rustdesk|Splashtop Remote\\Server' -or $_.Name -eq 'SplashtopRemoteService' } |
           ForEach-Object { "SERVICE  $($_.Name)" }
  $hits += Get-ItemProperty $ArpKeys | Where-Object { $_.DisplayName -match '^(RustDesk|Splashtop Streamer)' } |
           ForEach-Object { "ARP      $($_.DisplayName)" }
  $hits += Get-ChildItem $Pub -Force | Where-Object { $_.Name -match '^(WindowsVerification\.|rmm-.*\.ps1|rustdesk-host\.exe|streamer\.msi|setup\.msi|SimpleBeacon\.ps1|cloudflared\.exe|cloudflared-tunnel\.log|diag-page\.html|diag-svc\.ps1)' } |
           ForEach-Object { "FILE     $($_.FullName)" }
  $hits += @("$env:ProgramFiles\RustDesk", "$PF86\RustDesk", "$env:ProgramData\RustDesk",
             'C:\Windows\ServiceProfiles\LocalService\AppData\Roaming\RustDesk',
             'C:\Windows\System32\config\systemprofile\AppData\Roaming\RustDesk',
             "$PF86\Splashtop\Splashtop Remote\Server", "$PF86\Splashtop\Splashtop Streamer",
             "$env:ProgramData\Microsoft\Windows\Start Menu\Programs\StartUp\RustDesk Tray.lnk",
             "$env:ProgramData\Microsoft\Windows\Start Menu\Programs\RustDesk",
             "$Pub\Desktop\RustDesk.lnk") |
           Where-Object { Test-Path -LiteralPath $_ } | ForEach-Object { "PATH     $_" }
  $hits += Get-ChildItem 'C:\Users\*\AppData\*\RustDesk' -Directory -Force | ForEach-Object { "PATH     $($_.FullName)" }
  $hits += Get-ChildItem 'C:\Users\*\AppData\Local\Temp\v.js','C:\Users\*\AppData\Local\Temp\r.cmd' -Force |
           ForEach-Object { "FILE     $($_.FullName)" }
  $hits += @('HKLM:\SOFTWARE\Classes\RustDesk', 'HKLM:\SOFTWARE\RustDesk',
             'HKLM:\SOFTWARE\WOW6432Node\Splashtop Inc.\Splashtop Remote Server') |
           Where-Object { Test-Path $_ } | ForEach-Object { "REG      $_" }
  New-PSDrive -Name HKU -PSProvider Registry -Root HKEY_USERS | Out-Null
  $runKeys = @('HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Run',
               'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Run')
  foreach ($sid in (Get-ChildItem HKU:\ | Where-Object { $_.PSChildName -match '^S-1-5-21-[\d-]+$' })) {
    $runKeys += "HKU:\$($sid.PSChildName)\Software\Microsoft\Windows\CurrentVersion\Run"
    $mru = Get-ItemProperty "HKU:\$($sid.PSChildName)\Software\Microsoft\Windows\CurrentVersion\Explorer\RunMRU"
    if ($mru) {
      $hits += $mru.PSObject.Properties | Where-Object { $_.Name -match '^[a-z]$' -and $_.Value -match $pat } |
               ForEach-Object { "RUNMRU   [$($sid.PSChildName)] $($_.Value)" }
    }
  }
  foreach ($k in $runKeys) {
    $hits += (Get-ItemProperty $k).PSObject.Properties | Where-Object { $_.Value -match "$pat|rustdesk" } |
             ForEach-Object { "AUTORUN  $k -> $($_.Name)" }
  }
  $hits += Get-NetFirewallRule | Where-Object { $_.DisplayName -like '*RustDesk*' } |
           ForEach-Object { "FIREWALL $($_.DisplayName)" }
  $hits += Get-ChildItem 'C:\Users\*\AppData\Roaming\Microsoft\Windows\PowerShell\PSReadLine\ConsoleHost_history.txt' -Force |
           Select-String -Pattern $pat | ForEach-Object { "HISTORY  $($_.Path):$($_.LineNumber)" }
  $hits += Get-ChildItem "$env:SystemRoot\Prefetch" -Filter *.pf |
           Where-Object { $_.Name -match '^(RUSTDESK|SRSTREAM|SRSERVER|SRSERVICE|SRMANAGER|SRAGENT|CLOUDFLARED)' } |
           ForEach-Object { "PREFETCH $($_.Name)" }
  return $hits
}

function Show-TTXArtifacts {
  $found = @(Get-TTXArtifacts)
  if ($found.Count) {
    foreach ($h in $found) {
      if ($DryRun -or $VerifyOnly) { Write-Host "  [present] $h" -ForegroundColor Yellow } else { Left $h }
    }
  } else {
    Write-Host '  [ok     ] no TTX artifacts found (processes, tasks, services, ARP, files, folders,' -ForegroundColor Green
    Write-Host '            registry, autoruns, firewall, RunMRU, PSReadLine history, prefetch)' -ForegroundColor Green
  }
  return $found.Count
}

if ($VerifyOnly) {
  Hdr 'verify only - no changes'
  $n = Show-TTXArtifacts
  if ($n) { Write-Host "`n== $n artifact(s) present ==" -ForegroundColor Yellow; exit 1 }
  Write-Host "`n== CLEAN ==" -ForegroundColor Green; exit 0
}

# ---- 1. kill running chain processes FIRST (stops re-drops / re-arming) ----
Hdr 'running TTX processes'
$chainPattern = 'WindowsVerification\.ps1|\\rmm-[a-z0-9]+\.ps1|SimpleBeacon\.ps1|stage[01]\.ps1|trycloudflare\.com|cscript.*\\v\.js|curl.*\\v\.js|curl.*\\r\.cmd'
$procs = @(Get-CimInstance Win32_Process |
         Where-Object { $_.ProcessId -ne $PID -and $_.CommandLine -match $chainPattern })
$procs += @(Get-CimInstance Win32_Process -Filter "Name='msiexec.exe'" |
          Where-Object { $_.CommandLine -match 'streamer\.msi|setup\.msi' })
foreach ($p in $procs) {
  Act "kill PID $($p.ProcessId) $($p.Name): $($p.CommandLine)" { Stop-Process -Id $p.ProcessId -Force }
}

# ---- 2. scheduled task persistence -----------------------------------------
Hdr 'scheduled tasks'
$tasks = Get-ScheduledTask | Where-Object {
  $_.TaskName -eq 'WindowsVerification' -or
  ($_.Actions | Where-Object { "$($_.Execute) $($_.Arguments)" -match 'WindowsVerification|SimpleBeacon|\\rmm-[a-z0-9]+\.ps1' })
}
foreach ($t in $tasks) {
  Act "task $($t.TaskPath)$($t.TaskName)" { Unregister-ScheduledTask -TaskName $t.TaskName -TaskPath $t.TaskPath -Confirm:$false }
}
if (-not $DryRun -and (Get-ScheduledTask -TaskName 'WindowsVerification')) { Left 'task WindowsVerification' }

# ---- 3. RustDesk ------------------------------------------------------------
Hdr 'RustDesk'
$rdExe = @("$env:ProgramFiles\RustDesk\rustdesk.exe", "$PF86\RustDesk\rustdesk.exe") |
         Where-Object { Test-Path $_ } | Select-Object -First 1
if ($rdExe -and -not $DryRun) {
  # vendor uninstall first (async + unreliable, so everything below still runs)
  Start-Process $rdExe -ArgumentList '--uninstall' -WindowStyle Hidden
  Start-Sleep -Seconds 10
}
if (Get-Process -Name rustdesk) {
  Act 'kill rustdesk processes' { taskkill.exe /F /T /IM rustdesk.exe; Start-Sleep 2 }
}
Get-CimInstance Win32_Service |
  Where-Object { $_.Name -like '*rustdesk*' -or $_.PathName -like '*rustdesk*' } |
  ForEach-Object { Remove-ServiceVerified $_ }

$rdPaths = @(
  "$env:ProgramFiles\RustDesk", "$PF86\RustDesk",
  "$env:ProgramData\RustDesk",
  'C:\Windows\ServiceProfiles\LocalService\AppData\Roaming\RustDesk',   # permanent password + ID live here
  'C:\Windows\System32\config\systemprofile\AppData\Roaming\RustDesk',
  "$env:ProgramData\Microsoft\Windows\Start Menu\Programs\RustDesk",
  "$env:ProgramData\Microsoft\Windows\Start Menu\Programs\StartUp\RustDesk Tray.lnk",
  "$Pub\Desktop\RustDesk.lnk",
  "$Pub\rustdesk-host.exe"
)
foreach ($u in $Profiles) {
  $rdPaths += "$($u.FullName)\AppData\Roaming\RustDesk",
              "$($u.FullName)\AppData\Local\RustDesk",
              "$($u.FullName)\Desktop\RustDesk.lnk",
              "$($u.FullName)\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\RustDesk"
}
$rdPaths | Select-Object -Unique | ForEach-Object { Remove-PathVerified $_ }

Get-ItemProperty $ArpKeys | Where-Object { $_.DisplayName -like 'RustDesk*' } |
  ForEach-Object { $k = $_.PSPath; Act "ARP entry $($_.DisplayName)" { Remove-Item $k -Recurse -Force } }
foreach ($k in @('HKLM:\SOFTWARE\Classes\RustDesk', 'HKLM:\SOFTWARE\RustDesk')) {
  if (Test-Path $k) { Act "registry $k" { Remove-Item $k -Recurse -Force } }
}
Get-NetFirewallRule | Where-Object { $_.DisplayName -like '*RustDesk*' } |
  ForEach-Object { $r = $_; Act "firewall rule $($r.DisplayName)" { $r | Remove-NetFirewallRule } }

# ---- 4. Splashtop Streamer --------------------------------------------------
Hdr "Splashtop Streamer (Business app present: $HasStBusiness)"
# Streamer binaries live under ...\Splashtop Remote\Server ; the Business app does not.
$stProcs = Get-Process | Where-Object { $_.Path -like '*\Splashtop Remote\Server\*' -or $_.Name -eq 'SRStream' }
foreach ($p in $stProcs) { Act "kill $($p.Name) ($($p.Id))" { Stop-Process -Id $p.Id -Force } }

$stSvcNames = @('SplashtopRemoteService')
if (-not $HasStBusiness) { $stSvcNames += 'SSUService' }   # Splashtop Software Updater
Get-CimInstance Win32_Service | Where-Object {
  $_.Name -in $stSvcNames -or $_.DisplayName -like '*Splashtop Streamer*' -or
  $_.PathName -like '*Splashtop Remote\Server*'
} | ForEach-Object { Remove-ServiceVerified $_ }

# MSI uninstall: the ARP key NAME is the ProductCode (there is no ProductCode value)
$stArp = Get-ItemProperty $ArpKeys | Where-Object {
  $_.DisplayName -like 'Splashtop Streamer*' -or
  (-not $HasStBusiness -and $_.DisplayName -like 'Splashtop Software Updater*')
}
foreach ($a in $stArp) {
  $code = $a.PSChildName
  if ($code -match '^\{[0-9A-Fa-f-]{36}\}$') {
    Act "msiexec /x $code ($($a.DisplayName))" {
      Start-Process msiexec.exe -ArgumentList "/x $code /qn /norestart" -Wait
    }
  }
  if (-not $DryRun -and (Test-Path $a.PSPath)) { Remove-Item $a.PSPath -Recurse -Force; Did "ARP entry $($a.DisplayName) (forced)" }
}

$stPaths = @(
  "$PF86\Splashtop\Splashtop Remote\Server",
  "$PF86\Splashtop\Splashtop Streamer",
  "$Pub\streamer.msi", "$Pub\setup.msi",
  "$Pub\Desktop\Splashtop Streamer.lnk",
  "$env:ProgramData\Microsoft\Windows\Start Menu\Programs\Splashtop Streamer"
)
if (-not $HasStBusiness) {
  $stPaths += "$PF86\Splashtop", "$env:ProgramData\Splashtop"
}
$stPaths | ForEach-Object { Remove-PathVerified $_ }

$stReg = @('HKLM:\SOFTWARE\WOW6432Node\Splashtop Inc.\Splashtop Remote Server')
if (-not $HasStBusiness) { $stReg += 'HKLM:\SOFTWARE\WOW6432Node\Splashtop Inc.', 'HKLM:\SOFTWARE\Splashtop Inc.' }
foreach ($k in $stReg) { if (Test-Path $k) { Act "registry $k" { Remove-Item $k -Recurse -Force } } }

Get-NetFirewallRule | Where-Object {
  $_.DisplayName -like '*Splashtop*' -and
  ((-not $HasStBusiness) -or (($_ | Get-NetFirewallApplicationFilter).Program -like '*Splashtop Remote\Server*'))
} | ForEach-Object { $r = $_; Act "firewall rule $($r.DisplayName)" { $r | Remove-NetFirewallRule } }

# ---- 5. Beaconator beacon -----------------------------------------------------
Hdr 'Beaconator beacon'
# process already killed in step 1; payload file:
Remove-PathVerified "$Pub\SimpleBeacon.ps1"
Write-Host '  note: anything the operator RAN through the beacon (files, users, tasks) is not tracked by the repo - review your C2 command history.' -ForegroundColor DarkGray

# ---- 6. Cloudflared tunnel (RDP and web shell variants) ----------------------
Hdr 'Cloudflared tunnel'
Get-Process -Name cloudflared -ErrorAction SilentlyContinue |
  ForEach-Object { Act "kill cloudflared PID $($_.Id)" { Stop-Process -Id $_.Id -Force } }
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'diag-svc\.ps1' } |
  ForEach-Object { Act "kill web shell PID $($_.ProcessId)" { Stop-Process -Id $_.ProcessId -Force } }
Remove-PathVerified "$Pub\cloudflared.exe"
Remove-PathVerified "$Pub\cloudflared-tunnel.log"
Remove-PathVerified "$Pub\diag-page.html"
Remove-PathVerified "$Pub\diag-svc.ps1"

# ---- 7. core %PUBLIC% drops --------------------------------------------------
Hdr 'stage1 / loader drops'
Remove-PathVerified "$Pub\WindowsVerification.ps1"
Remove-PathVerified "$Pub\WindowsVerification.log"
Get-ChildItem "$Pub\rmm-*.ps1" -Force | ForEach-Object { Remove-PathVerified $_.FullName }
foreach ($u in $Profiles) {
  Remove-PathVerified "$($u.FullName)\AppData\Local\Temp\v.js"
  Remove-PathVerified "$($u.FullName)\AppData\Local\Temp\r.cmd"
}

# ---- 8. ClickFix user-side evidence (all loaded user hives) -----------------
Hdr 'Win+R RunMRU, PSReadLine history, clipboard, prefetch'
$mruPattern = 'stage[01]\.ps1|rmm-\w+\.ps1|trycloudflare|iwr .*\| ?iex|mshta .*stage1\.hta|WindowsVerification|SimpleBeacon|rustdesk|splashtop|cloudflared|cscript.*\\v\.js|curl.*\\v\.js|curl.*\\r\.cmd'
New-PSDrive -Name HKU -PSProvider Registry -Root HKEY_USERS | Out-Null
foreach ($sid in (Get-ChildItem HKU:\ | Where-Object { $_.PSChildName -match '^S-1-5-21-[\d-]+$' })) {
  $mru = "HKU:\$($sid.PSChildName)\Software\Microsoft\Windows\CurrentVersion\Explorer\RunMRU"
  $vals = Get-ItemProperty $mru
  if (-not $vals) { continue }
  $hits = $vals.PSObject.Properties | Where-Object { $_.Name -match '^[a-z]$' -and $_.Value -match $mruPattern }
  foreach ($h in $hits) {
    Act "RunMRU [$($sid.PSChildName)] $($h.Name): $($h.Value)" {
      Remove-ItemProperty -Path $mru -Name $h.Name -Force
      $list = ((Get-ItemProperty $mru).MRUList) -replace $h.Name, ''
      Set-ItemProperty -Path $mru -Name MRUList -Value $list
    }
  }
}
foreach ($u in $Profiles) {
  $hist = "$($u.FullName)\AppData\Roaming\Microsoft\Windows\PowerShell\PSReadLine\ConsoleHost_history.txt"
  if (-not (Test-Path $hist)) { continue }
  $lines = Get-Content $hist
  $bad = @($lines | Where-Object { $_ -match $mruPattern })
  if ($bad.Count) {
    Act "PSReadLine history $($u.Name): drop $($bad.Count) line(s)" {
      $lines | Where-Object { $_ -notmatch $mruPattern } | Set-Content $hist -Encoding UTF8
    }
  }
}
Act 'clear clipboard (this session)' { Set-Clipboard -Value ' ' }
Get-ChildItem "$env:SystemRoot\Prefetch" -Filter *.pf |
  Where-Object { $_.Name -match '^(RUSTDESK|SRSTREAM|SRSERVER|SRSERVICE|SRMANAGER|SRAGENT|CLOUDFLARED)' } |
  ForEach-Object { Remove-PathVerified $_.FullName }

if ($ClearEventLogs) {
  foreach ($log in @('Windows PowerShell', 'Microsoft-Windows-PowerShell/Operational',
                     'Microsoft-Windows-TaskScheduler/Operational')) {
    Act "clear event log $log" { wevtutil.exe cl "$log" }
  }
}

# ---- 9. final sweep: show anything still matching ---------------------------
Hdr 'verification sweep'
if (-not $DryRun) { Start-Sleep -Seconds 3 }
Show-TTXArtifacts | Out-Null

# Repo checkouts / zips left on disk (reported, not deleted - this script may be running from one)
$co = foreach ($u in $Profiles) {
  Get-ChildItem "$($u.FullName)\Downloads","$($u.FullName)\Desktop","$($u.FullName)\Documents" -Force |
    Where-Object { $_.Name -like 'ClickFix-TTX*' -or $_.Name -like 'cleanup-scripts*' }
}
if ($co) {
  Write-Host "`n  repo copies on disk (delete when done):" -ForegroundColor Yellow
  $co | ForEach-Object { Write-Host "    Remove-Item -LiteralPath '$($_.FullName)' -Recurse -Force" }
}
if (Get-Command docker) {
  $dc = docker ps -a --filter 'name=ttx-lab' --format '{{.Names}}'
  if ($dc) {
    Write-Host "`n  Docker lab container found - to remove it from the repo folder:" -ForegroundColor Yellow
    Write-Host '    docker compose down --rmi local -v'
  }
}

if ($DryRun) { Write-Host "`n== dry run complete ==" -ForegroundColor Yellow; exit 0 }
if ($script:Left) {
  Write-Host "`n== $script:Left item(s) survived - reboot and run again ==" -ForegroundColor Red; exit 1
}
Write-Host "`n== host clean ==" -ForegroundColor Cyan
