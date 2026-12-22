# Windows host cleanup

`Remove-ClickFixTTX.ps1` is the single cleanup script for a Windows VM used in this lab. Run it from an **elevated Windows PowerShell 5.1** window. It does not relaunch itself with elevation. Keep a VM snapshot as your preferred reset point.

## Recommended flow

Copy `cleanup-scripts/Remove-ClickFixTTX.ps1` to the Windows VM. From the folder containing it, run these commands one at a time:

```powershell
powershell -ExecutionPolicy Bypass -File .\Remove-ClickFixTTX.ps1 -DryRun
powershell -ExecutionPolicy Bypass -File .\Remove-ClickFixTTX.ps1
powershell -ExecutionPolicy Bypass -File .\Remove-ClickFixTTX.ps1 -VerifyOnly
```

`-DryRun` reports planned actions without removing artifacts. The regular run cleans them. `-VerifyOnly` checks for remaining artifacts without cleaning them and prints `CLEAN` when none are found. If anything shows `[LEFT]`, reboot and run the cleanup and verification again.

`-ClearEventLogs` is optional on a regular cleanup run. It clears the **entire** Windows PowerShell, PowerShell Operational, and Task Scheduler Operational event logs, including unrelated entries. Leave it off unless that is explicitly part of your lab reset plan.

## Output legend

| Label | Meaning |
| --- | --- |
| `[cleaned]` | An action ran or an item was removed. |
| `[would]` | Dry run: an action would run. |
| `[present]` | A matching artifact remains during dry run or verification. |
| `[ok]` | The verification sweep found no matching artifacts. |
| `[LEFT]` | An item survived cleanup; the script exits with an error. Reboot and re-run. |

## What it covers

| Artifact | Scope |
| --- | --- |
| Scheduled task | `WindowsVerification` and tasks whose actions point to lab payloads. |
| `%PUBLIC%` drops | Loader, log, cached `rmm-*.ps1` scripts, RustDesk executable, Splashtop MSI files, Beaconator script, and Cloudflared binary. |
| RustDesk | Matching processes and service, installation and data folders, shortcuts, registry entries, and firewall rules. |
| Splashtop Streamer | Streamer processes and service, MSI registration, installation files, registry entries, and relevant firewall rules. **Splashtop Business is intentionally left alone.** |
| Beaconator beacon | Matching PowerShell process and `%PUBLIC%\SimpleBeacon.ps1`. |
| Cloudflared tunnel | Matching process, `%PUBLIC%\cloudflared.exe`, `%PUBLIC%\cloudflared-tunnel.log`, and web shell files (`diag-page.html`, `diag-svc.ps1`). |
| Win+R RunMRU | Matching entries in loaded user hives. |
| PSReadLine history | Matching lines in user console history files. |
| Clipboard | Current session clipboard during a regular run. |
| Prefetch | Matching RustDesk, Splashtop, and Cloudflared prefetch files. |

The script also reports repository copies it finds on user desktops or in Downloads and Documents; it does not delete those copies. It cannot account for unrelated commands run through a Beaconator session.

When checking PSReadLine history, avoid pasting commands that contain the script's search patterns into an interactive console: those commands create new history matches after cleanup. Use the `-VerifyOnly` command above for the final check.
