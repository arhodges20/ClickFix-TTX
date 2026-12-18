# Facilitator overview

Use this page during a tabletop or lab session to orient the team. It explains the scenario's stages and the evidence the dashboard records. For host setup and reset instructions, use the [README](README.md) and [Windows cleanup guide](cleanup-scripts/README.md).

## The scenario at a glance

| Phase | What the participant or lab observes | Where to look |
| --- | --- | --- |
| Lure | The participant sees a fake CAPTCHA page and may copy its suggested command. Copying is local to the browser. | Participant page; no server event proves a copy. |
| First stage | If the command runs and reaches the lab server, the first stage reports in. It attempts to save and launch a loader and register a logon task. | `stage1-*` and other first-stage events in Event Timeline. |
| Loader | The loader retrieves the selected module's installer logic and starts it. | `rmm-start-<tool>` or an installer fetch failure. |
| Module | The selected module reports its own progress. RustDesk, Splashtop Streamer, and Beaconator have different completion signals. | Module events, Machine Progress, and the product's own client or console. |
| Debrief and reset | The facilitator records the observed timeline, then restores the VM snapshot or uses the cleanup script and verifies the result. | Export CSV; VM snapshot or cleanup verification. |

The participant page uses a Cloudflare quick tunnel. The facilitator dashboard is a separate service on the Docker host's port 3000. The dashboard reads requests to `/beacon` from the web server log; the endpoint returns 404 by design. An event means that request reached the lab server, not that a later action succeeded.

## Event legend

Events from one machine normally appear in this order, but concurrent processes and repeat runs can interleave them. The timestamp is when the server recorded a request.

| Event | What it means | What it does **not** prove |
| --- | --- | --- |
| `stage1-start` | The first script ran far enough to contact the server. | That the loader was saved or started. |
| `dropped` | The loader file was present after a download attempt. | That its contents were correct or executed. |
| `first-exec` | The first stage was about to launch the loader. | That the new process actually started. |
| `persist` | The first stage was about to register a logon task. | That the task was registered successfully. |
| `done` | The first-stage script reached its end. | That the module installed or remote access works. |
| `rmm-start-<tool>` | The loader fetched the module installer file and began its module step. | That the module completed. |
| `rmm-installer-fetch-failed` | The loader could not find the installer file after its fetch attempt. | Any module outcome. |

### Module signals

| Module | Events to recognize | Interpretation |
| --- | --- | --- |
| RustDesk | `rustdesk-install-launch`, `rustdesk-installed`, `rustdesk-already-running` | An install was launched, or a RustDesk process was observed. An already-running report can be from a repeat run. |
| RustDesk credentials | `rustdesk-password-set`, `rustdesk-password-unverified`, `rustdesk-password-failed`, `rustdesk-id-<ID>`, `rustdesk-id-unknown` | Password events report the command's result; “unverified” needs a connection check. The ID event reports an identifier, not a password. A real client connection is the access check. |
| Splashtop Streamer | `splashtop-wizard-launch`, `splashtop-installed`, `splashtop-already-running`, `splashtop-notready` | The wizard was launched or a Streamer process was observed. The facilitator must verify organization enrollment and access separately. |
| Beaconator | `simplebeacon-launch`, `simplebeacon-running`, `simplebeacon-already-running`, `simplebeacon-unconfigured`, `simplebeacon-notready` | A beacon process was launched or observed, or configuration/startup did not reach that state. A running process alone does not prove a check-in to the Beaconator server. |
| Any module | `*-download-failed`, `*-notready` | A payload was missing after download, or the expected process was not observed within that module's wait period. Check the participant VM and lab logs before drawing a conclusion. |

## Reading the dashboard

- **Machine Progress** groups events by reported machine name. “Reached” means `stage1-start` was recorded. “Installed” is derived from `*-installed` or `*-already-running`; it is a progress label, not proof of access.
- **Available Hosts** shows connection IDs when reported and a computed Ready/Partial/In progress/Error label. For RustDesk, Ready requires an observed module and ID; it still requires an actual connection check. Other modules can show Ready without proof that their separate console received a check-in.
- **Event Timeline** is the raw stage history. Use its machine filter to separate repeat runs and **Export CSV** for the debrief. Machine and user names appear in exports.
- **Settings** controls the active module and deployment values for subsequent downloads, plus script difficulty and evasion level. Record the chosen settings before an exercise so the timeline can be interpreted in context. Changes made in the web UI affect the running container; a restart can restore values from `.env`.

The dashboard currently has no login or HTTPS, and its API can return deployment values. Restrict port 3000 to the intended lab network and treat exported data and connection details as exercise records.

## Facilitator checkpoints

1. **Before participants join:** confirm the intended module, payload status, settings, and a resettable VM. Agree on what counts as success for that module.
2. **After the lure:** distinguish a browser copy from `stage1-start`. If no event appears, do not infer that the command ran.
3. **After first-stage events:** look for `rmm-start-<tool>` and module-specific signals. Treat `done` as the end of the first stage only.
4. **Before declaring success:** verify the outcome in the selected product's client or console. Record any mismatch between that view and the dashboard.
5. **After the session:** export the timeline, restore the VM snapshot or run the [cleanup and verification flow](cleanup-scripts/README.md), and record unresolved artifacts or access issues.

For technical extension points, see [EXTENDING.md](EXTENDING.md). The event legend above describes the current lab behavior; it is not a guarantee that every participant machine will reach every stage.
