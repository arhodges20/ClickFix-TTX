# Facilitator chain map

This is the file-by-file map for the current tabletop build. Read it alongside the dashboard **Event Timeline**. The [README](README.md) covers setup, [EXTENDING.md](EXTENDING.md) covers code extension, and the [cleanup guide](cleanup-scripts/README.md) covers resetting a Windows VM.

## One-screen path

```text
Participant browser
  ttx/index.html (lure and local clipboard copy; no server event)
    -> ttx/stage1.ps1 (first PowerShell stage, run without a local stage1 file)
       -> %PUBLIC%\WindowsVerification.ps1 (saved copy of ttx/rmm.ps1)
       -> WindowsVerification scheduled task (logon trigger; registration attempted)
          -> %PUBLIC%\rmm-<tool>.ps1 (selected module's install.ps1)
             -> module payload and module-specific events

Lab server
  /beacon requests -> nginx access log -> facilitator/server.py
                   -> Event Timeline, Machine Progress, Available Hosts, CSV
```

The first-stage script starts the loader in a separate process, so its later events can interleave with loader events. A repeat run can also produce another set of events for the same machine. The dashboard groups by reported machine name, not by a unique run ID.

## Before the participant: what the server prepares

| File or service | Role in this session |
| --- | --- |
| `.env`, `setup.sh`, `docker-compose.yml` | Supply the initial module choice and deployment values to the container. |
| [facilitator/prepare.py](facilitator/prepare.py) | Copies the checked-out module files into the served tree and inserts configured values into the selected built-in module's served copy. Source files in the checkout are not rewritten. |
| [ttx/select-rmm.sh](ttx/select-rmm.sh) | Sets the module ID in the served `rmm.ps1` and writes `.active-rmm` for dashboard status. |
| [ttx/set-url.sh](ttx/set-url.sh) | Updates the served page and scripts with this session's participant tunnel URL; writes `.current-url`. |
| `nginx` and [facilitator/server.py](facilitator/server.py) | Serve the participant content and read its event requests. The dashboard is separate on the Docker host's port 3000. |

A live Settings change can regenerate served files, but a Windows file already downloaded by a participant may still contain the prior selection or values. Dashboard changes do not update `.env`; a container restart starts from `.env` again. Difficulty and evasion settings may also change the served script's appearance compared with its source file in the repository. Weaponization toggles go further: they change how the served scripts execute on participant machines (ntdll unhooking, DLL mitigation policy on child processes, and an mshta-based first-stage cradle) rather than only how the scripts read.

## Participant chain: exact files and events

| Step | File or Windows artifact | What happens | Event sent, and when |
| --- | --- | --- | --- |
| 1. Lure | [ttx/index.html](ttx/index.html) | The participant page presents the fake CAPTCHA prompt. A browser copy happens locally. | **None.** A copy alone is not proof of execution. |
| 2. First contact | [ttx/stage1.ps1](ttx/stage1.ps1) | The first script contacts the lab server. It is not itself saved as a local `stage1.ps1` by this chain. | `stage1-start` when the script reaches its first beacon call; configured pre-execution headers run before it. |
| 3. Loader file | `%PUBLIC%\WindowsVerification.ps1`, sourced from [ttx/rmm.ps1](ttx/rmm.ps1) | The first stage downloads the selected loader into the public Windows folder. | `dropped` only after the file-presence check passes; this does not check its contents. |
| 4. First loader launch | `%PUBLIC%\WindowsVerification.ps1` | The first stage asks Windows to start the saved loader in another PowerShell process. | `first-exec` **before** the launch attempt, not a process-start confirmation. |
| 5. Logon task | Scheduled task `WindowsVerification` | The first stage attempts to register a task for the current user's logon that runs the saved loader. | `persist` **before** registration; `done` after the registration attempt. Neither proves the task was created. |
| 6. Loader fetch | `%PUBLIC%\rmm-<tool>.ps1`, sourced from `ttx/rmm/<tool>/install.ps1` | The saved loader writes `%PUBLIC%\WindowsVerification.log`, fetches the selected module's installer script, and runs it in the loader's PowerShell context. | `rmm-installer-fetch-failed` if the installer file is absent after fetch; otherwise `rmm-start-<tool>` before the module runs. |
| 7. Module | See the three paths below | The module handles its own payload and reports its own progress. | Module-specific events; there is no single all-tools “access confirmed” event. |

`<tool>` is the module ID (`rustdesk`, `splashtop`, or `simplebeacon`). The event names are literal strings emitted by the scripts. A server event proves the event request arrived; it does not verify the next action.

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

Source: [ttx/rmm/simplebeacon/install.ps1](ttx/rmm/simplebeacon/install.ps1); payload source: [SimpleBeacon.ps1](ttx/rmm/simplebeacon/SimpleBeacon.ps1). The module saves `%PUBLIC%\SimpleBeacon.ps1`. Its installer events return to this lab's `/beacon` endpoint; the separate Beaconator process communicates with its configured server directly. The dashboard does not read that server's console.

| Order or branch | Event | Meaning |
| --- | --- | --- |
| Missing server setting | `simplebeacon-unconfigured` | The module has no usable server value and returns. |
| Reused host | `simplebeacon-already-running` | A matching PowerShell process was already visible; the module returns. |
| Payload absent after download | `simplebeacon-download-failed` | The expected script was not present; the module returns. |
| Process started | `simplebeacon-launch` | The separate process was about to be launched. |
| Process check | `simplebeacon-running` or `simplebeacon-notready` | A matching process appeared within the wait period, or it did not. Confirm any actual check-in in the Beaconator console. |

**Current dashboard quirk:** Machine Progress treats names ending in `-installed` or `-already-running` as Installed. A first `simplebeacon-running` event does **not** meet that rule, so the module column may still read Waiting even though Event Timeline shows the process report. Use the timeline and Beaconator console for this path.

## Difficulty, evasion, and weaponization settings

The **Settings** tab lets a facilitator change these at runtime. Toggles can be combined, although some combinations produce a clipboard command over the Run budget. Changes take effect on the next script download; previously downloaded files retain their earlier content.

### Difficulty

| Mode | What changes |
| --- | --- |
| Normal | No difficulty transform is applied; selected evasion and weaponization transforms can still modify served scripts. |
| Hard | Comments are stripped from served scripts. |
| Extra-hard | The script body is compressed into a gzip + base64 + `Invoke-Expression` one-liner. Headers (evasion/weaponization stubs) stay outside the blob. |

### Evasion

| Toggle | What it adds |
| --- | --- |
| AMSI bypass | Patches the `amsiInitFailed` field via reflection so AMSI scans return without inspecting content. |
| ETW patch | Disables `PSEtwLogProvider` to suppress script-block logging. **Adds a random 30–120 second sleep at each stage**; this is expected, not a hang. |
| Cradle obfuscation | Replaces the `IEX(…Net.WebClient…)` download cradle with format-operator variable indirection and `[scriptblock]::Create()`. |
| String break | Replaces detectable cmdlet names (`Invoke-WebRequest`, `Start-Process`, etc.) with `-f` format-operator expressions. |

The participant workflow targets the **Windows Run dialog**. The facilitator measures the generated clipboard value against a conservative 259-character Run budget and shows a warning when a selected combination exceeds it. With LOLBin enabled, this measures only the short `mshta` value; the downloaded HTA's embedded PowerShell command is not covered by the length check. Command Prompt, Windows PowerShell, and PowerShell 7 are separate parsing surfaces and are not validated paste targets for the same clipboard value.

The length check prevents a silent compatibility claim; it does not replace an end-to-end Windows test. Before an exercise, validate the exact configuration through the Run dialog on the same Windows version used by participants and confirm that the `stage1-start` request reaches the facilitator.

### Weaponization

| Toggle | What it adds |
| --- | --- |
| Ntdll unhook | Prepends a routine that attempts to copy the on-disk `ntdll.dll` `.text` section over the loaded section. It catches failures without reporting them. |
| DLL mitigation | Rewrites selected child PowerShell launches to call a function that attempts `PROCESS_CREATION_MITIGATION_POLICY_BLOCK_NON_MICROSOFT_BINARIES_ALWAYS_ON`. Its fallback starts a plain hidden process if the attempt throws; the dashboard does not verify the policy. |
| LOLBin cradle | Switches the clipboard command from `powershell …` to `mshta <url>/stage1.hta`. The HTA's VBScript runs the PowerShell cradle, moving initial execution off `powershell.exe`. |

All three groups reset to Normal / Off when the container restarts; dashboard changes do not persist to `.env`.

## How an event reaches the facilitator

Each script's event helper sends a request to `/beacon` with stage, machine, and user fields. `nginx` records the request; that endpoint deliberately returns 404. [facilitator/server.py](facilitator/server.py) parses the access log and supplies the dashboard and CSV. The displayed timestamp is the server's request time, not a timestamp written by the participant VM.

| Dashboard area | What it derives |
| --- | --- |
| **Event Timeline** | Raw parsed stage events, with machine filtering. Repeat runs can mix under one machine name. |
| **Machine Progress** | `stage1-start` for Reached; `*-installed` or `*-already-running` for Installed; `*-notready` or `*-download-failed` for Check log. RustDesk password and ID columns use their named events. |
| **Available Hosts** | A computed readiness label from those same events. It is a facilitator cue, not proof that a product connection succeeded. |
| **Export CSV** | Recent parsed events with time, machine, user, and stage. It is an event record, not a separate endpoint check. |

For the debrief, distinguish **reported progress** from **verified outcome**. A client connection or the product's own console is the independent check for the selected module. Export the timeline, then restore the Windows VM snapshot or use [Remove-ClickFixTTX.ps1](cleanup-scripts/Remove-ClickFixTTX.ps1) and its `-VerifyOnly` result for reset. The facilitator dashboard has no login or HTTPS, so keep its port within the intended lab network.
