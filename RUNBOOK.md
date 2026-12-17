# Facilitator runbook

Use this branch on a separate Docker host or VM from the known working
`main` deployment. It uses the fixed container name `ttx-lab` and a local
port 3000, so do not run both versions on the same Docker host.

```sh
git clone --branch feature/extensibility --single-branch https://github.com/arhodges20/ClickFix-TTX.git
cd ClickFix-TTX
```

## Prepare

1. Copy `.env.example` to `.env`.
2. Run `bash setup.sh` to choose the module. It preserves other `.env` values.
3. Set the selected module's values in `.env`:
   - RustDesk: `RUSTDESK_PASSWORD`.
   - Splashtop: `SPLASHTOP_DCODE`.
   - Beaconator: `BEACONATOR_SERVER` (and optional port, encoding, interval).
   Quote values containing shell characters, for example
   `RUSTDESK_PASSWORD='your-value-here'`.
4. Place the selected binary in `ttx/rmm/<tool>/` if needed. The Beaconator
   script is already included.
5. Run `bash preflight.sh`. Resolve every `FAIL` before proceeding.

The Docker container copies module files into its served directory on startup.
It applies `.env` settings and the temporary tunnel URL to those copies.
Your checked out module files remain unchanged. Restart with a new container
after changing `.env` or a module payload:

```sh
docker compose down
docker compose up -d --build
```

## Rehearse

1. Launch with `docker compose up -d --build`.
2. Read `docker logs ttx-lab | tail -20` for the participant URL, module and
   facilitator address.
3. On the Docker host, open `http://localhost:3000`. If operating remotely,
   forward the port with `ssh -N -L 3000:127.0.0.1:3000 <user>@<docker-host>`.
4. Use a resettable Windows test VM and a consenting participant. For
   RustDesk's permanent password command, run the exercise from an elevated
   Windows PowerShell. Confirm the expected stage events in the dashboard.
   A clipboard copy is not proof that a command ran; the first server-side
   signal is `stage1-start`. A `rustdesk-password-set` event means RustDesk
   printed confirmation. `rustdesk-password-unverified` means the command
   returned silently. Test an actual connection before relying on either
   result.
5. Export the CSV for the debrief and run
   `cleanup-scripts/cleanup-victim.ps1` on the test VM. Confirm it reports no
   `[STILL ON]` items. Restore the VM snapshot before another rehearsal.

The dashboard is available only through the Docker host's localhost binding.
The participant URL remains on the Cloudflare tunnel. Event records contain
machine and user names, so handle exported CSV files according to your work
policy.
