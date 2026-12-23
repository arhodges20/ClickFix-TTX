# Facilitator chain map

This is the file-by-file map for the current tabletop build. Read it alongside the dashboard **Event Timeline**. The [README](README.md) covers setup, [EXTENDING.md](EXTENDING.md) covers code extension, and the [cleanup guide](cleanup-scripts/README.md) covers resetting a Windows VM.

## One-screen path

```text
Participant browser
  ttx/index.html (lure and local clipboard copy; no server event)
    -> [stage0.ps1] (staging/payload loader; only when AMSI/ETW/cradle/jitter is on; in-memory)
       -> ttx/stage1.ps1 (dropper; in-memory)
          -> %PUBLIC%\WindowsVerification.ps1 (saved copy of ttx/rmm.ps1)
          -> WindowsVerification scheduled task (logon trigger; registration attempted)
             -> %PUBLIC%\rmm-<tool>.ps1 (selected module's install.ps1)
                -> module payload and module-specific events

Lab server
  /beacon requests -> nginx access log -> facilitator/server.py
                   -> Event Timeline, Machine Progress, Available Hosts, CSV
```

When no staging or payload toggles (AMSI, ETW, cradle, jitter) are active, the clipboard command downloads stage1.ps1 directly. When any of them are on, the clipboard downloads stage0.ps1 instead, which runs the bypasses first and then downloads stage1.ps1. Both stage0 and stage1 execute in-memory via `iwr | iex` and are never written to disk on the victim. When the **TermFix** delivery method is selected, stage0's content (if needed) is inlined directly into the base64-encoded command rather than downloaded as a separate file — this avoids AMSI scanning the bypass code during a two-stage download.

The first-stage script starts the loader in a separate process, so its later events can interleave with loader events. A repeat run can also produce another set of events for the same machine. The dashboard groups by reported machine name, not by a unique run ID.

## Before the participant: what the server prepares

| File or service | Role in this session |
| --- | --- |
| `.env`, `setup.sh`, `docker-compose.yml` | Supply the initial module choice and deployment values to the container. |
| [facilitator/prepare.py](facilitator/prepare.py) | Copies the checked-out module files into the served tree and inserts configured values into the selected built-in module's served copy. Source files in the checkout are not rewritten. |
| [ttx/select-rmm.sh](ttx/select-rmm.sh) | Sets the module ID in the served `rmm.ps1` and writes `.active-rmm` for dashboard status. |
| [ttx/set-url.sh](ttx/set-url.sh) | Updates the served page and scripts with this session's participant tunnel URL; writes `.current-url`. |
| `nginx` and [facilitator/server.py](facilitator/server.py) | Serve the participant content and read its event requests. The dashboard is separate on the Docker host's port 3000. |

A live Settings change can regenerate served files, but a Windows file already downloaded by a participant may still contain the prior selection or values. Dashboard changes do not update `.env`; a container restart starts from `.env` again. Delivery, staging, and payload settings change both the served script's appearance and how they execute on participant machines (ntdll unhooking, DLL mitigation policy on child processes, an mshta-based first-stage cradle, TermFix encoded commands).

Two files are **generated at runtime** by the facilitator and are not checked into the repository:

| Generated file | When it exists | What creates it |
| --- | --- | --- |
| `stage0.ps1` | When AMSI, ETW, cradle, or jitter is toggled on (and TermFix delivery is not selected) | `_generate_stage0()` in transforms.py; removed when all four are off or when TermFix inlines it into the encoded command |
| `stage1.hta` | When LOLBin delivery method is selected (and TermFix is not) | `_write_stage1_hta()` in transforms.py; removed when another delivery method is selected |

## Participant chain: exact files and events

| Step | File or Windows artifact | What happens | Event sent, and when |
| --- | --- | --- | --- |
| 1. Lure | [ttx/index.html](ttx/index.html) | The participant page presents the fake CAPTCHA prompt. A browser copy happens locally. | **None.** A copy alone is not proof of execution. |
| 2. Staging/payload loader | `stage0.ps1` (generated at runtime; in-memory only) | When AMSI, ETW, cradle, or jitter is toggled on, the clipboard downloads and runs stage0.ps1 instead of stage1.ps1. stage0 runs the selected bypasses (jitter delay, AMSI patch, ETW disable, TLS setup), then downloads and executes stage1.ps1. **Skipped when none are active** — the clipboard points directly to stage1.ps1. | **None.** stage0 does not beacon; its only job is to prepare the environment for stage1. |
| 3. Dropper | [ttx/stage1.ps1](ttx/stage1.ps1) | The dropper contacts the lab server. It runs in-memory and is not saved as a local file. | `stage1-start` when the script reaches its first beacon call; configured pre-execution headers run before it. |
| 4. Loader file | `%PUBLIC%\WindowsVerification.ps1`, sourced from [ttx/rmm.ps1](ttx/rmm.ps1) | The dropper downloads the selected loader into the public Windows folder. | `dropped` only after the file-presence check passes; this does not check its contents. |
| 5. First loader launch | `%PUBLIC%\WindowsVerification.ps1` | The dropper asks Windows to start the saved loader in another PowerShell process. | `first-exec` **before** the launch attempt, not a process-start confirmation. |
| 6. Logon task | Scheduled task `WindowsVerification` | The dropper attempts to register a task for the current user's logon that runs the saved loader. **Skipped when fileless execution is enabled** — the sequence goes directly from `first-exec` to `done`. | `persist` **before** registration; `done` after the registration attempt. Neither proves the task was created. |
| 7. Loader fetch | `%PUBLIC%\rmm-<tool>.ps1`, sourced from `ttx/rmm/<tool>/install.ps1` | The saved loader writes `%PUBLIC%\WindowsVerification.log`, fetches the selected module's installer script, and runs it in the loader's PowerShell context. | `rmm-installer-fetch-failed` if the installer file is absent after fetch; otherwise `rmm-start-<tool>` before the module runs. |
| 8. Module | See the module paths below | The module handles its own payload and reports its own progress. | Module-specific events; there is no single all-tools “access confirmed” event. |

`<tool>` is the module ID (`rustdesk`, `splashtop`, `simplebeacon`, `cloudflared`, or `cloudflared-webshell`). The event names are literal strings emitted by the scripts. A server event proves the event request arrived; it does not verify the next action.

## Module path: RustDesk

Source: [ttx/rmm/rustdesk/install.ps1](ttx/rmm/rustdesk/install.ps1). The module uses `%PUBLIC%\rustdesk-host.exe` and then looks for an installed `rustdesk.exe`. The configured unattended password comes from the prepared copy of this script. The connection ID is reported as an event, while the password itself is not in that ID event.

| Order or branch | Event | Meaning |
| --- | --- | --- |
| Reused host | `rustdesk-already-running` | A RustDesk process was already visible; the module skips its install path but still attempts the password and ID steps. |
| Payload absent after download | `rustdesk-download-failed` | The expected executable was not present; the module returns. |
| New install started | `rustdesk-install-launch` | The installation process was about to be launched. |
| Process check | `rustdesk-installed` or `rustdesk-notready` | A RustDesk process appeared within the wait period, or it did not. “Installed” is a process observation. |
| Password attempt | `rustdesk-password-set`, `rustdesk-password-unverified`, or `rustdesk-password-failed` | RustDesk printed confirmation, returned silently, or did not accept the command after retries. A real connection is still the access check. |
| ID read | `rustdesk-id-<ID>` or `rustdesk-id-unknown` | The client returned a numeric connection ID, or the script could not read one. The ID is not a password. |

A `rustdesk-notready` or download failure ends the new-install path before password and ID reporting. A password failure can still be followed by an ID event.

## Module path: Splashtop Streamer

Source: [ttx/rmm/splashtop/install.ps1](ttx/rmm/splashtop/install.ps1). Its local files are `%PUBLIC%\streamer.msi` and `%PUBLIC%\setup.msi`. The install is a visible wizard; the module checks for the `SRStream` process afterward.

| Order or branch | Event | Meaning |
| --- | --- | --- |
| Reused host | `splashtop-already-running` | `SRStream` was already running; the module returns without a new wizard. |
| Payload absent after download | `rmm-download-failed` | The expected MSI was not present; the module returns. |
| Wizard started | `splashtop-wizard-launch` | The wizard was about to be launched. It still depends on participant interaction. |
| Process check | `splashtop-installed` or `splashtop-notready` | `SRStream` appeared within the wait period, or it did not. Confirm enrollment and access in Splashtop separately. |

## Module path: Beaconator

Source: [ttx/rmm/simplebeacon/install.ps1](ttx/rmm/simplebeacon/install.ps1); payload source: [SimpleBeacon.ps1](ttx/rmm/simplebeacon/SimpleBeacon.ps1). The module saves `%PUBLIC%\SimpleBeacon.ps1`. Its installer events return to this lab's `/beacon` endpoint; the separate Beaconator process communicates with its configured [BeaconatorC2](https://github.com/CroodSolutions/BeaconatorC2) server directly. The dashboard does not read that server's console.

| Order or branch | Event | Meaning |
| --- | --- | --- |
| Missing server setting | `simplebeacon-unconfigured` | The module has no usable server value and returns. |
| Reused host | `simplebeacon-already-running` | A matching PowerShell process was already visible; the module returns. |
| Payload absent after download | `simplebeacon-download-failed` | The expected script was not present; the module returns. |
| Process started | `simplebeacon-launch` | The separate process was about to be launched. |
| Process check | `simplebeacon-running` or `simplebeacon-notready` | A matching process appeared within the wait period, or it did not. Confirm any actual check-in in the Beaconator console. |

**Current dashboard quirk:** Machine Progress treats names ending in `-installed` or `-already-running` as Installed. A first `simplebeacon-running` event does **not** meet that rule, so the module column may still read Waiting even though Event Timeline shows the process report. Use the timeline and Beaconator console for this path.

## Module path: Cloudflared RDP Tunnel

Source: [ttx/rmm/cloudflared/install.ps1](ttx/rmm/cloudflared/install.ps1). The module saves `%PUBLIC%\cloudflared.exe` and `%PUBLIC%\cloudflared-tunnel.log`. It starts a Cloudflare quick tunnel pointed at the victim's RDP listener (port 3389) and beacons the tunnel URL home. The operator connects via `cloudflared access rdp` on their own machine. No deployment keys or server configuration is needed.

| Order or branch | Event | Meaning |
| --- | --- | --- |
| Reused host | `cloudflared-already-running` | A cloudflared process was already visible; the module returns without a new tunnel. |
| Payload absent after download | `cloudflared-download-failed` | The expected executable was not present; the module returns. |
| RDP not listening | `cloudflared-rdp-unavailable` | RDP was not listening on localhost:3389; the script attempts to enable it via registry. |
| RDP enabled | `cloudflared-rdp-enabled` | The script successfully enabled RDP via registry and started the TermService. |
| Tunnel started | `cloudflared-tunnel-launch` | The tunnel process was about to be launched. |
| Tunnel active | `cloudflared-tunnel-active` | The quick tunnel URL was obtained from cloudflared output. |
| Tunnel URL | `cloudflared-url-<URL>` | The full `.trycloudflare.com` tunnel URL. Use this with `cloudflared access rdp --hostname <URL> --url localhost:<port>` and connect your RDP client to `localhost:<port>`. |
| Tunnel failed | `cloudflared-tunnel-crashed` | The cloudflared process exited before the tunnel was established. |
| Timeout | `cloudflared-notready` | The tunnel URL was not found within 2.5 minutes. |

The quick tunnel URL is unauthenticated — anyone who obtains it can reach the RDP listener. Valid Windows credentials are still required to sign in. The URL changes on each run.

## Module path: Cloudflared Web Shell

Source: [ttx/rmm/cloudflared-webshell/install.ps1](ttx/rmm/cloudflared-webshell/install.ps1). The module saves `%PUBLIC%\cloudflared.exe`, `%PUBLIC%\cloudflared-tunnel.log`, `%PUBLIC%\diag-page.html`, and `%PUBLIC%\diag-svc.ps1`. Instead of tunneling RDP, it starts a lightweight web shell on a localhost port and tunnels it through a Cloudflare quick tunnel. The operator opens the tunnel URL in any browser to get a PowerShell prompt running as the user who executed the payload. No Windows credentials needed, no admin required, no software needed on the operator machine.

| Order or branch | Event | Meaning |
| --- | --- | --- |
| Reused host | `cloudflared-already-running` | A cloudflared process was already visible; the module returns without a new tunnel. |
| Payload absent after download | `cloudflared-download-failed` | The expected executable was not present; the module returns. |
| Web shell started | `cloudflared-shell-launch` | The web shell listener process was about to be launched. |
| Tunnel started | `cloudflared-tunnel-launch` | The cloudflared tunnel process was about to be launched. |
| Tunnel active | `cloudflared-tunnel-active` | The quick tunnel URL was obtained from cloudflared output. |
| Tunnel URL | `cloudflared-url-<URL>` | The full `.trycloudflare.com` tunnel URL. Open this in any browser. |
| Tunnel failed | `cloudflared-tunnel-crashed` | The cloudflared process exited before the tunnel was established. |
| Timeout | `cloudflared-notready` | The tunnel URL was not found within 2.5 minutes. |

The quick tunnel URL is unauthenticated — anyone with the URL gets shell access as the victim user. The URL changes on each run.

## What lands on disk vs. what stays in memory

| Artifact | On disk? | Location |
| --- | --- | --- |
| stage0.ps1 (staging/payload loader) | No | In-memory via `iwr \| iex` |
| stage1.ps1 (dropper) | No | In-memory via `iwr \| iex` |
| stage1.hta (LOLBin wrapper) | No | In-memory via `mshta` |
| WindowsVerification.ps1 (rmm loader) | **Yes** | `%PUBLIC%\WindowsVerification.ps1` |
| WindowsVerification.log | **Yes** | `%PUBLIC%\WindowsVerification.log` |
| rmm-\<tool\>.ps1 (tool installer) | **Yes** | `%PUBLIC%\rmm-<tool>.ps1` |
| Tool payload (exe/msi) | **Yes** | `%PUBLIC%\` (tool-specific) |
| cloudflared-tunnel.log (tunnel output) | **Yes** | `%PUBLIC%\cloudflared-tunnel.log` (cloudflared modules only) |
| diag-page.html (web shell page) | **Yes** | `%PUBLIC%\diag-page.html` (cloudflared-webshell module only) |
| diag-svc.ps1 (web shell listener) | **Yes** | `%PUBLIC%\diag-svc.ps1` (cloudflared-webshell module only) |

When **fileless execution** is enabled, `stage1.ps1` writes the loader to a random `%TEMP%` path instead of `%PUBLIC%\WindowsVerification.ps1`, skips persistence, and deletes the file after launch. The RMM loader similarly writes to `%TEMP%` and cleans up. Cloudflared modules download the binary to a random temp path and delete it after launch; the web shell variant keeps its HTML and listener script entirely in memory via `$env:` variables and `-EncodedCommand`.

The [cleanup script](cleanup-scripts/Remove-ClickFixTTX.ps1) covers all on-disk artifacts and also scrubs in-memory evidence (RunMRU entries, PSReadLine history, clipboard, prefetch).

## Delivery, staging, payload, and difficulty settings

The **Settings** tab lets a facilitator change these at runtime. Settings are organized by attack-chain phase: delivery method, staging, payload techniques, and script difficulty. TermFix delivery automatically locks AMSI bypass and ETW patch (see below). All standard ClickFix combinations produce a clipboard command within the Windows Run dialog's 259-character limit; TermFix switches to Windows Terminal which has no character limit. Changes take effect on the next script download; previously downloaded files retain their earlier content.

### Delivery method

| Method | What it does |
| --- | --- |
| ClickFix | Default. The participant page presents a fake CAPTCHA prompting the user to open the Windows Run dialog (Win+R) and paste a clipboard command. The clipboard uses `powershell …` and must stay within a 259-character budget. |
| TermFix | Switches from ClickFix (Win+R → Run dialog) to **TermFix** (Win+X → Terminal). The participant page instructs the user to open Windows Terminal instead of the Run dialog. The clipboard command uses `powershell -w 1 -e <base64>`. This bypasses Defender's ClickFix.ABA behavioral detection, which monitors `explorer.exe` child processes for download-and-execute patterns; TermFix's process tree (`explorer → wt.exe → powershell`) breaks that parent-process check. When stage0 is needed (AMSI/ETW/cradle active), its content is inlined directly into the encoded command rather than downloaded separately. **Automatically locks** AMSI bypass and ETW patch — AMSI scans `-EncodedCommand` content before execution, so reflection-based patches (`amsiInitFailed`, `PSEtwLogProvider`) trigger PsAttack.B before they can take effect. The dashboard shows locked toggles with a "Locked — TermFix" badge. Compatible toggles (cradle obfuscation, string break, ntdll unhook, DLL mitigation) continue to work normally. |
| LOLBin | Switches the clipboard command from `powershell …` to `mshta <url>/stage1.hta`. The HTA uses VBScript to launch PowerShell with `-EncodedCommand`, which downloads stage0.ps1 or stage1.ps1 (depending on staging/payload state). This moves initial execution off `powershell.exe` as the user-visible process. |

### Staging

Staging techniques affect how the payload is delivered and loaded before execution. When any of AMSI, ETW, cradle, or jitter are active, a separate **stage0.ps1** loader is generated dynamically. stage0 executes the bypasses first and then downloads stage1.ps1, so AMSI never sees the main payload. The clipboard command remains a short `iwr <url> -useb | iex` that always fits within the Run dialog limit.

| Toggle | Where it runs | What it does |
| --- | --- | --- |
| Cradle obfuscation | stage0.ps1 | Replaces stage0's download of stage1.ps1 with format-operator variable indirection and `[scriptblock]::Create()` to avoid `IEX(…Net.WebClient…)` regex patterns. |
| Jitter delay | stage0.ps1 + script header | Adds a random 30–120 second `Start-Sleep` before execution to evade sandbox auto-analysis timeouts. When stage0 is active the sleep runs there before downloading stage1; it also runs in the script header before any payload code. |

### Payload techniques

Payload techniques modify the served scripts to add evasion stubs, obfuscation, or execution changes. AMSI and ETW run in stage0.ps1 (before the main payload); string break and the others modify stage1 and module scripts directly.

| Toggle | Where it runs | What it does |
| --- | --- | --- |
| AMSI bypass | stage0.ps1 | Uses `[char]` codes to build `AmsiUtils` / `amsiInitFailed` at runtime (avoiding string-pattern detection), then sets the field to `$true` via .NET reflection. AMSI scans stop inspecting content for the rest of the session. |
| ETW patch | stage0.ps1 | Disables `PSEtwLogProvider` by setting `m_enabled = 0`, suppressing PowerShell script-block logging and ETW event tracing. |
| String break | stage1.ps1 body | Replaces detectable cmdlet names (`Invoke-WebRequest`, `Start-Process`, etc.) with `-f` format-operator expressions in the served stage1 and install scripts. |
| Ntdll unhook | stage1.ps1 header | Prepends a routine that attempts to copy the on-disk `ntdll.dll` `.text` section over the loaded section, restoring any API hooks an EDR placed in user-mode. It catches failures without reporting them. |
| DLL mitigation | stage1.ps1 body | Rewrites selected child PowerShell launches to use `CreateProcess` with `PROCESS_CREATION_MITIGATION_POLICY_BLOCK_NON_MICROSOFT_BINARIES_ALWAYS_ON`, preventing EDR user-mode DLLs from loading into the child process. Falls back to a plain hidden process if the API call throws; the dashboard does not verify the policy. |
| Fileless execution | stage1.ps1 body | Enables fileless cloudflared execution (requires the cloudflared module). Uses random temp paths instead of `%PUBLIC%`, skips persistence (`persist` event is omitted), and deletes files after launch. The web shell variant keeps HTML and listener in memory. Locked when a non-cloudflared module is selected. |

The default participant workflow targets the **Windows Run dialog**. The facilitator measures the generated clipboard value against a 259-character Run dialog budget. All standard combinations fit within this limit because staging/payload code lives in stage0, not the clipboard. The dashboard shows `within_budget: true/false` in the launch diagnostics. When TermFix delivery is selected, the participant page switches to a TermFix workflow (Win+X → Terminal) which has no character limit; the Run budget does not apply.

AMSI bypass and ETW patch are **automatically disabled** when TermFix delivery is selected. AMSI scans `-EncodedCommand` content before any of it executes, so the reflection-based patches trigger PsAttack.B before they can take effect. The dashboard locks these toggles with a visual badge.

Before an exercise, validate the exact configuration on the same Windows version used by participants and confirm that the `stage1-start` request reaches the facilitator. For TermFix, validate the TermFix workflow (Win+X → Terminal) instead of the Run dialog.

### Difficulty

| Mode | What changes |
| --- | --- |
| Normal | No difficulty transform is applied; selected delivery, staging, and payload transforms can still modify served scripts. |
| Hard | Comments are stripped from served scripts. |
| Extra-hard | Headers (payload technique stubs) and the script body are compressed together into a single gzip + base64 + `Invoke-Expression` one-liner. |

All settings reset to ClickFix / Off / Normal when the container restarts; dashboard changes do not persist to `.env`.

## How an event reaches the facilitator

Each script's event helper sends a request to `/beacon` with stage, machine, and user fields. `nginx` records the request; that endpoint deliberately returns 404. [facilitator/server.py](facilitator/server.py) parses the access log and supplies the dashboard and CSV. The displayed timestamp is the server's request time, not a timestamp written by the participant VM.

| Dashboard area | What it derives |
| --- | --- |
| **Event Timeline** | Raw parsed stage events, with machine filtering. Repeat runs can mix under one machine name. |
| **Machine Progress** | `stage1-start` for Reached; `*-installed` or `*-already-running` for Installed; `*-notready` or `*-download-failed` for Check log. RustDesk password and ID columns use their named events. |
| **Available Hosts** | A computed readiness label from those same events. It is a facilitator cue, not proof that a product connection succeeded. |
| **Export CSV** | Recent parsed events with time, machine, user, and stage. It is an event record, not a separate endpoint check. |

For the debrief, distinguish **reported progress** from **verified outcome**. A client connection or the product's own console is the independent check for the selected module. Export the timeline, then restore the Windows VM snapshot or use [Remove-ClickFixTTX.ps1](cleanup-scripts/Remove-ClickFixTTX.ps1) and its `-VerifyOnly` result for reset. The facilitator dashboard has no login or HTTPS, so keep its port within the intended lab network.
