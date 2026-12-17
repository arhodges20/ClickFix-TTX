# TTX Lab — ClickFix → Modular RMM Deployment

<p align="center">
  <img src="https://github.com/user-attachments/assets/206f4512-f775-4e4d-bb35-044194a32997" alt="ClickFix training scenario: a victim at a laptop being lured by a fake CAPTCHA hook" width="500">
</p>

One-command ClickFix training scenario. Victim pastes a command from a
fake CAPTCHA page → stage1 drops rmm.ps1 with logon persistence → the
loader fetches the selected tool's installer → the RMM agent lands and the
machine joins your RMM console.

Which RMM tool victims get is chosen interactively at setup time
(`./setup.sh`) from whatever tool modules exist in `ttx/rmm/`.
Ships with **Splashtop Streamer** (visible install wizard),
**RustDesk** (silent install), and a **Beaconator C2 beacon** (silent
PowerShell beacon that checks in with your own Beaconator C2 server); see
**EXTENDING.md** for a full
fork-and-customize guide (adding tools, changing the lure, conventions).

## Test this branch

Use a separate Docker host for this branch while `main` remains your known
working version. You need Docker Compose on the host and a Windows test VM
you can reset. Only use systems and participants authorized for the exercise.

### 1. Get the test branch

```sh
git clone --branch feature/extensibility --single-branch https://github.com/arhodges20/ClickFix-TTX.git
cd ClickFix-TTX
cp .env.example .env
bash setup.sh
```

The menu selects one module and saves `RMM_TOOL` in `.env`. It preserves other
values already in that file. Select **RustDesk**, **Splashtop**, or
**Beaconator**.

### 2. Add the selected module's requirements

| Module | File or setting needed on the Docker host |
|---|---|
| RustDesk | Save the official Windows executable as `ttx/rmm/rustdesk/rustdesk-host.exe`; set `RUSTDESK_PASSWORD` in `.env`. |
| Splashtop | Save your deployment MSI as `ttx/rmm/splashtop/streamer.msi`; set `SPLASHTOP_DCODE` in `.env`. |
| Beaconator | The PowerShell payload is included; set `BEACONATOR_SERVER` in `.env` and adjust its optional port, encoding, and interval if needed. |

Get RustDesk from the [official releases](https://github.com/rustdesk/rustdesk/releases).
The installer filename in the repo is fixed, regardless of the release
filename you download. Get Splashtop's deployment MSI from your own console.
Edit the selected module's setting with `nano .env` (or your preferred
editor). Do not commit `.env` or deployment binaries. The `PAYLOAD MISSING`
menu label means the expected file is not yet in its module folder.

For a rehearsal using RustDesk, the Windows PowerShell that runs the copied
command must be **elevated** to set the permanent password. The RustDesk
password connects the remote session; a separate Windows sign-in may still
be needed to unlock the console. A Windows RDP sign-in can leave the console
session locked even while the RDP session is active.

### 3. Check and start

```sh
bash preflight.sh
docker compose up -d --build
docker logs ttx-lab | tail -20
```

Resolve every `FAIL` from preflight before starting the full exercise. The
first build can take a few minutes. If the URL is not yet in the logs,
repeat the log command after 30 seconds. The participant URL changes when
the container is recreated. The dashboard is at
`http://localhost:3000` **on the Docker host**.

### 4. Open the dashboard from a browser VM

The dashboard listens on the Docker host's localhost only. From a VM with a
browser and SSH access to the Docker host, run:

```sh
ssh -N -L 3000:127.0.0.1:3000 <user>@<docker-host>
```

Keep that SSH session open, then visit `http://localhost:3000` in that VM's
browser. Repeat the tunnel from any other facilitator VM that needs the view.
The participant URL uses a separate Cloudflare quick tunnel; do not use it
for the facilitator dashboard.

### 5. Rehearse and reset

Take a snapshot of the Windows test VM. Open the participant URL there and
follow the exercise. The dashboard shows server-side stage events; a browser
clipboard copy alone does not prove that the Windows command ran. For a
RustDesk rehearsal, check `rustdesk-installed`, `rustdesk-password-set`, and
`rustdesk-id-…`, then verify the remote connection with your own client.
The connection ID is an identifier, while the password is stored locally in
`.env`; do not share either with participants.

Export the dashboard CSV for the debrief. Restore the Windows VM snapshot
before another run, or use the elevated cleanup script described in
[cleanup-scripts/README.md](cleanup-scripts/README.md). See the
[facilitator runbook](RUNBOOK.md) for more details.

### Changing settings or modules

Edit `.env` or place a new payload file, then recreate the container:

```sh
docker compose down
docker compose up -d --build
```

Run `bash setup.sh` again to choose a different module. Recreate the
container after switching. The served scripts are generated inside the
container; the module files in your checkout are not rewritten.

## Victim flow

1. Victim opens https://<tunnel-url>/ttx/ (fake CAPTCHA lure)
2. Copies the command and pastes it into PowerShell (elevated for RustDesk's
   permanent password setting)
3. stage1 drops rmm.ps1 (logon persistence) → loader downloads the
   selected tool's `install.ps1` → payload downloads and installs
   - **splashtop**: visible MSI wizard; user clicks through + approves the
     org connection (dcode is pre-filled)
   - **rustdesk**: fully silent (`--silent-install`); nothing to click
   - **simplebeacon**: fully silent; a hidden PowerShell beacon checks in
     with your Beaconator C2 server — run commands from its console
4. Machine appears in your RMM console → connect

## Connecting to a RustDesk victim

RustDesk (on the public servers) has no team console like Splashtop —
you connect peer-to-peer with the machine's **connection ID + permanent
password**. Both are handled by the dropper:

1. **Password** — the victim-side script sets the permanent unattended
   password from `RUSTDESK_PASSWORD` in `.env` right after install.
   Preflight requires a deployment value. `rustdesk-password-set` means
   RustDesk printed confirmation. `rustdesk-password-unverified` means it
   returned silently; verify an actual connection in either case.
2. **ID** — the script then reads the machine's connection ID and beacons
   it home. Grab it from the logs:

       docker logs ttx-lab | grep rustdesk-id

       .../beacon?s=rustdesk-id-<ID>&h=<HOST>&u=<USER>

3. **Connect** — open your RustDesk client, enter the ID, enter the
   password. Your client must be on the same servers the victims use:
   the public RustDesk servers by default, or your self-hosted server if
   you set `$ConfigString` in `install.ps1` (machines with a Pro config
   string also show up in the RustDesk Server Pro web console).

## Beacon sequence (in docker logs)

Common (all tools):

    stage1-start → dropped → first-exec → persist → done →
    rmm-start-<tool> → <tool>-installed

Tool-specific extras: `splashtop-wizard-launch`, `splashtop-installed`,
`rustdesk-password-set`, `rustdesk-password-unverified`,
`rustdesk-password-failed`, `rustdesk-id-<ID>`,
`rustdesk-id-unknown`, `rustdesk-installed`,
`simplebeacon-launch`, `simplebeacon-running`,
`simplebeacon-unconfigured` (no C2 server set in `.env`),
`<tool>-already-running`, `rmm-download-failed` (payload missing on the
server), `rmm-installer-fetch-failed` (install.ps1 unreachable),
`<tool>-notready` (didn't come up within 6 min).

## How tool modules work

Each folder in `ttx/rmm/<tool>/` is a self-contained module:

    ttx/rmm/<tool>/manifest     # TOOL_ID, DISPLAY_NAME, PAYLOAD_FILE,
                                # CHECK_PROCESS, README (read by setup.sh
                                # and select-rmm.sh)
    ttx/rmm/<tool>/install.ps1  # victim-side logic; dot-sourced by rmm.ps1
                                # with $Base/$BeaconUrl/$Log/Beacon() in scope
    ttx/rmm/<tool>/<payload>    # the binary the operator places

`rmm.ps1` is a thin, tool-agnostic loader: it reads the tool id injected
by `select-rmm.sh` at container start, downloads that tool's
`install.ps1` over the tunnel, and dot-sources it. Nothing in the core
pipeline (lure page, stage1.ps1, set-url.sh) knows anything about a
specific tool.

### Adding a new RMM tool (short version)

1. `mkdir ttx/rmm/<newtool>`
2. Write `ttx/rmm/<newtool>/manifest` (copy an existing one and edit)
3. Write `ttx/rmm/<newtool>/install.ps1` — copy an existing one as a
   template; keep the `$Base`-relative download URL, the `Beacon()` calls
   (prefix your beacon names with the tool id), and a process-name check
4. Add `cleanup-scripts/tools/<newtool>.ps1` so victims can be reset
5. Place the tool's payload binary and note where to get it in the
   manifest's README line

The menu, preflight check, and served-copy step discover the module folder.
No core-script edits are needed for a module without extra settings. Full walkthrough with
field-by-field notes and testing steps: **EXTENDING.md**.

## Victim cleanup (reset a machine for a re-run)

`cleanup-scripts/cleanup-victim.ps1` removes everything this attack chain
drops on a victim: the `WindowsVerification` scheduled task, the dropped
loader + cached installer scripts, and the installed RMM agent (Splashtop
and RustDesk cleanups ship in `cleanup-scripts/tools/`). Run it elevated on
the victim:

    powershell -ExecutionPolicy Bypass -File cleanup-scripts\cleanup-victim.ps1

It is idempotent, auto-relaunches elevated if needed, and **verifies every
removal** — items that survive are flagged `[STILL ON]` and the script
exits non-zero (reboot the victim and re-run to confirm). See
`cleanup-scripts/README.md` for details and for adding cleanups for new tools.

## Session lifecycle
- New URL every launch: `docker compose down && docker compose up -d --build`
- The participant page uses a cloudflared quick tunnel. The facilitator
  dashboard publishes only on the Docker host's localhost port 3000.
- Payloads persist on the host across rebuilds — you only place them once
  per deployment (not once per session)
- Reused victims: run `cleanup-scripts/cleanup-victim.ps1` first (kills the
  persistence task, uninstalls the RMM agent, clears Public files) — proven
  to produce a working re-run.

## License

Apache-2.0; see [LICENSE](LICENSE). Third-party RMM binaries are supplied
separately by the operator and retain their own licenses.

## Authorized use only

This project is a **training aid for cybersecurity education and tabletop
exercises** — a simulated ClickFix scenario for teaching and demonstration.
Run it only against systems you own or are explicitly authorized to test,
and hand the lure URL only to consenting participants. If you fork or
adapt it, you are responsible for complying with the policies of any
environment you run it in and with applicable law. The authors accept no
liability for misuse. See **EXTENDING.md** for guidance on making the lab
your own.
