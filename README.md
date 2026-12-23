# ClickFix TTX Lab

<p align="center">
  <img src="mascot.png" alt="ClickFix TTX mascot" width="300">
</p>

This lab runs a fake CAPTCHA exercise with a facilitator dashboard. A participant follows the page's prompt on a Windows test VM. The lab records each reported stage and runs the tool module selected by the facilitator. The included modules are RustDesk, Splashtop Streamer, a Beaconator C2 beacon, and two Cloudflared tunnel options (RDP tunnel and browser-based web shell).

Facilitators can use the [facilitator overview](FACILITATOR_OVERVIEW.md) as a quick reference for the scenario, event meanings, and dashboard limits.

Use only systems and participants authorized for the exercise. Plan to restore the Windows VM after each rehearsal.

## What you need

- A Docker host with Docker Compose and access to the Internet for the participant tunnel.
- A Windows test VM you can snapshot or reset.
- A browser that can reach the Docker host's IP address on TCP port 3000.
- The installer and deployment settings for the module you choose below.

## Set up and run

Run these commands on the Docker host from a checkout of the version you want to test. Replace `YOUR_BRANCH_OR_TAG` with the branch or tag you want to run:

```sh
git clone --branch YOUR_BRANCH_OR_TAG --single-branch https://github.com/Zetet1c/ClickFix-TTX.git
cd ClickFix-TTX
```

If you already have a checkout, start in its `ClickFix-TTX` directory.

### 1. Choose the module

```sh
cp .env.example .env
bash setup.sh
```

If `.env` already exists, skip the copy command so you keep its settings. Select a module from the menu. This writes `RMM_TOOL` to `.env` and keeps any other values you have set there.

### 2. Add its installer and settings

| Module | What to provide on the Docker host |
| --- | --- |
| RustDesk | Save the Windows host executable as `ttx/rmm/rustdesk/rustdesk-host.exe`. Set `RUSTDESK_PASSWORD` in `.env`. Get the executable from the [official RustDesk releases](https://github.com/rustdesk/rustdesk/releases). See the example command below. |
| Splashtop | Save your deployment MSI as `ttx/rmm/splashtop/streamer.msi`. Set `SPLASHTOP_DCODE` in `.env`. |
| Beaconator | Its PowerShell payload is included. Set `BEACONATOR_SERVER` in `.env`; change the optional port, encoding, or interval only if your server requires it. See [BeaconatorC2](https://github.com/CroodSolutions/BeaconatorC2) for the server. |
| Cloudflared | Save `cloudflared.exe` as `ttx/rmm/cloudflared/cloudflared.exe`. No `.env` settings needed. Get it from the [official cloudflared releases](https://github.com/cloudflare/cloudflared/releases) (`cloudflared-windows-amd64.exe`). See the example command below. |
| Cloudflared Web Shell | Save `cloudflared.exe` as `ttx/rmm/cloudflared-webshell/cloudflared.exe`. No `.env` settings needed. Same binary as the Cloudflared module above. |

**RustDesk example:** download the latest Windows host executable and place it in the expected path:

```sh
# Find the latest release tag
LATEST=$(curl -sI https://github.com/rustdesk/rustdesk/releases/latest | grep -i '^location:' | sed 's|.*/||' | tr -d '\r')

# Download the Windows x86_64 host executable
curl -Lo ttx/rmm/rustdesk/rustdesk-host.exe \
  "https://github.com/rustdesk/rustdesk/releases/download/${LATEST}/rustdesk-${LATEST}-x86_64.exe"
```

Verify the file is in place with `bash preflight.sh`. The download URL follows the naming convention `rustdesk-<version>-x86_64.exe`; check the [releases page](https://github.com/rustdesk/rustdesk/releases) if the naming changes.

**Cloudflared example:** download the latest Windows binary. Both modules use the same binary; copy or symlink it into whichever module directory you plan to use:

```sh
curl -Lo ttx/rmm/cloudflared/cloudflared.exe \
  "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
```

```sh
cp ttx/rmm/cloudflared/cloudflared.exe ttx/rmm/cloudflared-webshell/cloudflared.exe
```

Edit `.env` with `nano .env` or another editor. Quote a value if it contains shell characters, for example `RUSTDESK_PASSWORD='your-value-here'`. Keep `.env` and deployment binaries out of Git. `PAYLOAD MISSING` in the setup menu means the expected installer file is not yet in place.

### 3. Check the setup

```sh
bash preflight.sh
```

Resolve every `FAIL` before continuing. Preflight checks Docker, `.env`, the selected module, its payload, and required settings.

### 4. Start the lab

```sh
docker compose up -d --build
docker logs ttx-lab | tail -20
```

The first build can take a few minutes. If the participant URL is not in the logs yet, repeat the log command shortly afterward. The URL changes when the container is recreated.

### 5. Open the facilitator dashboard

From any VM on the lab network, open `http://DOCKER_HOST_IP:3000` in a browser, replacing `DOCKER_HOST_IP` with the Docker host's IP address. On the Docker host itself, `http://localhost:3000` also works. If the page does not load, allow TCP port 3000 from your facilitator VM or lab subnet in the Docker host's firewall and any VM network rules.

The dashboard has no login or HTTPS, so keep port 3000 limited to your controlled lab network. The participant URL is a separate Cloudflare quick tunnel; it does not expose the dashboard.

The **Settings** tab exposes five groups of options that change the served scripts and lure page at runtime without editing files or rebuilding the container:

| Group | Toggles | Effect |
| --- | --- | --- |
| **Lure template** | Captcha / Windows Update / MFA | Changes the participant-facing social engineering page. Captcha shows a fake video streaming site with a human-verification popup (default). Windows Update shows a fake Windows Update screen requiring manual verification. MFA shows a fake Microsoft sign-in page with an identity verification prompt. |
| **Delivery method** | ClickFix / TermFix / LOLBin | ClickFix uses the Windows Run dialog (Win+R). TermFix switches to Windows Terminal (Win+X → Terminal) with `-EncodedCommand` to bypass Defender's ClickFix.ABA behavioral detection; it automatically locks AMSI and ETW (reflection-based patches trigger PsAttack.B inside `-EncodedCommand`). LOLBin switches the clipboard command from `powershell` to `mshta`. |
| **Staging** | Cradle obfuscation, Jitter delay | Cradle obfuscation replaces the download cradle with format-operator variable indirection and `[scriptblock]::Create()` to avoid `IEX(…Net.WebClient…)` regex patterns. Jitter delay adds a random 30–120 second `Start-Sleep` before execution to evade sandbox auto-analysis timeouts. |
| **Payload techniques** | AMSI bypass, ETW patch, String break, Ntdll unhook, DLL mitigation, Fileless execution | Individual flags that add bypass stubs, replace detectable cmdlet names, copy on-disk ntdll `.text` over hooked sections, apply child-process binary signing policy, or enable fileless cloudflared execution. |
| **Difficulty** | Normal / Hard / Extra-hard | Hard strips comments; extra-hard compresses headers and script body together into a gzip+base64+IEX one-liner. |

Toggles can be combined, but some combinations exceed the supported launch budget described below. The jitter delay toggle adds a random 30–120 second sleep before execution; this is expected behavior, not a hang. Changes apply immediately to the next script download; a file already on the participant VM keeps its prior version.

The default participant instructions target the **Windows Run dialog** (Win+R). When the TermFix delivery method is selected, the participant page switches to a **TermFix** workflow that instructs the user to open Windows Terminal via Win+X → Terminal instead. TermFix uses `-EncodedCommand` and has no character limit. The dashboard reports the generated clipboard command length and warns when it exceeds the conservative 259-character Run budget. This is a length check, not a launch or success check. With the LOLBin delivery method, it measures the short `mshta` clipboard value, not the PowerShell command inside the downloaded HTA. Command Prompt, Windows PowerShell, and PowerShell 7 have different parsing behavior and are not validated paste targets. Treat a length warning as an unsupported Run configuration; validate any within-budget configuration on the exercise's Windows version.

### 6. Rehearse on the Windows VM

Take a VM snapshot first. Open the participant URL shown in the logs or dashboard and follow the exercise prompt. The selected module determines what happens after the first stage:

- **RustDesk:** a silent host installation. In the supported Run-dialog workflow, use **Ctrl+Shift+Enter** after pasting to request elevation; the permanent password requires it. Use the reported connection ID and the password from `.env` in your RustDesk client. Verify an actual connection; a successful password command alone does not prove access. A separate Windows sign-in may still be required to unlock the console, especially if the VM is also accessed through RDP.
- **Splashtop:** a visible MSI wizard and organization connection approval.
- **Beaconator:** a PowerShell beacon checks in with the configured [BeaconatorC2](https://github.com/CroodSolutions/BeaconatorC2) server.
- **Cloudflared:** a silent cloudflared tunnel pointed at the victim's RDP listener (port 3389). If RDP is disabled, the script attempts to enable it via registry (requires elevation). The tunnel URL is beaconed home and shown in the dashboard event timeline. Connect from your machine with `cloudflared access rdp --hostname <tunnel-url> --url localhost:LOCAL_PORT`, then point your RDP client at `localhost:LOCAL_PORT`. No `.env` configuration is needed; the tunnel uses a Cloudflare quick tunnel (unauthenticated — anyone with the URL and valid Windows credentials can connect).

Watch **Machine progress** and **Event timeline** in the dashboard. `stage1-start` means the first script reached its beacon call and the request arrived at the server. A clipboard copy in the browser does not prove execution. Selected pre-execution headers can run before that beacon; an absent event does not identify which earlier step failed. The dashboard reports observed steps, not guaranteed remote access.

For RustDesk, look for `rustdesk-installed` and `rustdesk-id-<ID>`. `rustdesk-password-set` means RustDesk printed confirmation; `rustdesk-password-unverified` means it returned without confirmation; `rustdesk-password-failed` means the command failed. Check the connection with your client in all cases. The ID is also available in `docker logs ttx-lab`; keep IDs and passwords away from participants.

For Cloudflared (RDP), look for `cloudflared-tunnel-active` and `cloudflared-url-<URL>`. The URL is also available in `docker logs ttx-lab`. `cloudflared-rdp-unavailable` means RDP was not listening when the module started; `cloudflared-rdp-enabled` means the script successfully enabled it. The tunnel URL changes on each run. Connect from your machine with `cloudflared access rdp --hostname <URL> --url localhost:LOCAL_PORT`, then point your RDP client at `localhost:LOCAL_PORT`. Requires cloudflared on the operator machine and valid Windows credentials.

For Cloudflared Web Shell, look for the same `cloudflared-tunnel-active` and `cloudflared-url-<URL>` events. Open the tunnel URL directly in any browser — no additional software or credentials needed. You get a PowerShell prompt running as the user who executed the payload. Works without admin privileges on the victim.

### 7. Export and reset

Use **Export CSV** in the dashboard for the debrief. The export contains machine and user names, so handle it according to your work policy.

Restore the Windows VM snapshot before another run. If you need to clean a VM without restoring a snapshot, copy [Remove-ClickFixTTX.ps1](cleanup-scripts/Remove-ClickFixTTX.ps1) to the VM. Run it from an elevated PowerShell window, then use `-VerifyOnly` to confirm it reports `CLEAN`:

```powershell
powershell -ExecutionPolicy Bypass -File .\Remove-ClickFixTTX.ps1
powershell -ExecutionPolicy Bypass -File .\Remove-ClickFixTTX.ps1 -VerifyOnly
```

See the [Windows cleanup guide](cleanup-scripts/README.md) for the dry run, optional switches, and output meanings.

## Changing the configuration

Run `bash setup.sh` again to switch modules, or edit `.env` and place a new installer file. Then recreate the container:

```sh
docker compose down
docker compose up -d --build
```

The dashboard's **Settings** tab can change the active module and deployment values during a running session. Those changes do not write to `.env`; recreating the container restores the choices in `.env`.

The container generates the served scripts from the selected module and settings; it does not rewrite module files in your checkout. Installer files remain on the Docker host across rebuilds. Recreating the container also gives the participant page a new URL.

## Event and module reference

The first-stage event sequence is `stage1-start` → `dropped` → `first-exec` → `persist` → `done`. When **fileless execution** is enabled, the `persist` event and scheduled task registration are skipped (the sequence becomes `stage1-start` → `dropped` → `first-exec` → `done`). The loader may emit `rmm-start-<tool>` before or after the last first-stage events because it runs in another process. Later events come from the selected installer. Examples include `rustdesk-installed`, `splashtop-wizard-launch`, `simplebeacon-running`, and `cloudflared-tunnel-active`. The web shell variant also emits `cloudflared-shell-launch`. `rmm-download-failed`, `rmm-installer-fetch-failed`, and `<tool>-notready` signal setup or execution problems. Events are recorded from requests to `/beacon`; that endpoint intentionally returns 404.

Each folder under `ttx/rmm/` has a `manifest` and `install.ps1`, plus any required payload file. `setup.sh` and preflight discover modules from these folders. See [EXTENDING.md](EXTENDING.md) for the module format, customization, and testing guidance. See [cleanup-scripts/README.md](cleanup-scripts/README.md) for reset details.

## License and use

The project is Apache-2.0 licensed; see [LICENSE](LICENSE). Operator supplied third-party binaries retain their own licenses. This is a training aid for cybersecurity education and tabletop exercises. Run it only against systems you own or are explicitly authorized to test, and share the participant URL only with consenting participants.
