# Extending the ClickFix TTX lab

This guide is for contributors changing the exercise content, facilitator view, or supported modules. Start with the [README](README.md) for a working lab and the [facilitator overview](FACILITATOR_OVERVIEW.md) for the scenario and event legend. Keep changes in an authorized, resettable lab.

## Choose the part you are changing

| Goal | Main files | Other places to review |
| --- | --- | --- |
| Change the participant page or exercise wording | `ttx/index.html` | [Facilitator overview](FACILITATOR_OVERVIEW.md), screenshots and participant instructions |
| Change what the dashboard displays | `facilitator/index.html`, `facilitator/server.py` | `tests/test_facilitator.py`, event legend |
| Add or change a module | `ttx/rmm/<id>/manifest`, `ttx/rmm/<id>/install.ps1` | `facilitator/prepare.py`, `preflight.sh`, dashboard status logic, cleanup script |
| Add a deployment setting | `.env.example`, `docker-compose.yml`, `facilitator/prepare.py` | `facilitator/server.py` configuration fields, `preflight.sh`, README |
| Change reset coverage | `cleanup-scripts/Remove-ClickFixTTX.ps1` | `Get-TTXArtifacts` in that same script, [cleanup guide](cleanup-scripts/README.md) |

The repository keeps exercise delivery, facilitator display, and Windows reset separate. A change to one can still require matching updates elsewhere; use the checklist below before treating a new module or setting as complete.

## How the current build fits together

| Component | Current responsibility |
| --- | --- |
| `setup.sh` | Lists module manifests and writes the chosen `RMM_TOOL` into `.env`. It preserves the other settings in that file. |
| `preflight.sh` | Checks Docker, the selected manifest and installer script, the expected payload file, and the built-in modules' required settings. It does not know custom setting requirements automatically. |
| `docker-compose.yml` | Passes `.env` values into the container, mounts operator module files read-only, and publishes the facilitator dashboard on host port 3000. |
| `entrypoint.sh` | Prepares served copies, starts the web services and participant tunnel, activates the selected module, and applies the session URL. |
| `facilitator/prepare.py` | Copies module source files into the served tree and replaces deployment values for the built-in modules. A new module's settings need an explicit mapping here. |
| `ttx/select-rmm.sh` and `ttx/set-url.sh` | Set the active module in the served loader and update session URLs in served scripts. Module `install.ps1` files are included in URL rewriting. |
| `facilitator/server.py` | Reads event requests from the web log, supplies dashboard data, and handles live module, configuration, difficulty, delivery, staging, and payload settings. |
| `cleanup-scripts/Remove-ClickFixTTX.ps1` | Resets known Windows artifacts and checks for survivors through `Get-TTXArtifacts`. New modules are not covered automatically. |

Module source files in the checkout remain unchanged when the container prepares a session. The container serves prepared copies. Settings changed in the dashboard update the running container and served copies; they do **not** write back to `.env`. After a container restart, `.env` supplies the initial deployment values and selected module again. Difficulty, delivery, staging, and payload settings reset to Normal / ClickFix / Off.

## Adding a module: integration checklist

The built-in module folders under `ttx/rmm/` show the current format. Keep a new module in its own `ttx/rmm/<id>/` folder and review each integration point below. This checklist describes repository wiring; it does not replace testing the selected product on a resettable VM.

1. **Metadata:** provide a `manifest` with the fields below. The ID must match the folder name and use a simple lowercase identifier. The manifest is sourced by shell scripts, so treat it as trusted repository code rather than untrusted data.
2. **Module behavior:** keep module-specific behavior in that folder's `install.ps1`. The shared loader supplies its common context, including the lab base URL, log, and event helper. Preserve Windows PowerShell 5.1 compatibility and ASCII text for scripts delivered to stock Windows PowerShell.
3. **Deployment inputs:** if the module needs configuration beyond its payload file, add the setting to `.env.example` and Compose, map it in `facilitator/prepare.py`, decide whether it belongs in the dashboard's editable configuration, and add a relevant preflight check. Manifest discovery alone does none of this.
4. **Observability:** define clear module event names and update dashboard interpretation only where the new events need a new status rule. Add the meanings and limits of those events to the [facilitator overview](FACILITATOR_OVERVIEW.md). An event should describe an observation, not claim verified access.
5. **Reset:** add a clearly marked cleanup section to `cleanup-scripts/Remove-ClickFixTTX.ps1`. Include the new module's processes, services, paths, and Add/Remove Programs names in `Get-TTXArtifacts` so `-VerifyOnly` can detect what remains. Keep the cleanup guide current.
6. **Validation:** check the manifest, payload presence, served-copy preparation, dashboard status, and reset behavior in an isolated lab. Run `python -m unittest discover -s tests` (the tests use the standard library) and add focused tests for any new preparation, API, or status behavior. Validate the exact participant launch configuration separately on Windows; the repository tests do not exercise the Run dialog.

### Manifest fields

| Field | Meaning |
| --- | --- |
| `TOOL_ID` | Folder-matching identifier used by the selection logic. |
| `DISPLAY_NAME` | Name shown in the setup menu and facilitator view. |
| `PAYLOAD_FILE` | Filename expected in the module folder. Preflight requires it to be nonempty and checks `.exe`/`.msi` file signatures. |
| `CHECK_PROCESS` | Process name used as module metadata and required by preflight. |
| `README` | Short operator note shown when setup finds the payload missing. |

The menu and dashboard discover manifests automatically. A visible menu entry or a “payload present” label is **not** a complete integration check: configuration mapping, event interpretation, tests, and cleanup may still be missing. Keep deployment binaries and `.env` out of Git; the existing `.gitignore` covers `.msi` and `.exe` files under `ttx/rmm/*/`.

## Changing the facilitator view or scenario

The dashboard's **Dashboard** tab shows status, available hosts, machine progress, and the event timeline. Its **Settings** tab contains module selection, deployment values, delivery method, staging, payload technique toggles, and script difficulty. The participant page in `ttx/index.html` is a separate surface. Update the appropriate surface and its explanatory text together; do not assume that a dashboard label proves a product connection. The [facilitator overview](FACILITATOR_OVERVIEW.md) documents what the current events actually establish.

For new event types, review both the server parser in `facilitator/server.py` and the client-side progress rules in `facilitator/index.html`. The server reads `/beacon` requests from the web log; the dashboard groups them by reported machine name. The displayed Ready/Installed labels are computed from event names and may need adjustment for a new module. Exported CSV contains the event timeline, not a separate confirmation from the RMM product.

The dashboard has no login or HTTPS and can return deployment values through its API. Keep port 3000 within the intended lab network when adding controls or data to this surface.

The dashboard's Run budget reports only clipboard command length. When the TermFix delivery method is selected, the participant page switches to a TermFix workflow and the Run budget does not apply. Keep documentation current when a branch changes launch behavior, test coverage, or cleanup expectations.

## Review before sharing a change

- Does the README still describe how to start and reach the lab?
- Does the facilitator overview explain the new scenario or event without overstating what was verified?
- Are any new deployment inputs represented consistently in `.env.example`, Compose, preparation, preflight, and the dashboard?
- Does a reset on a test VM end with `-VerifyOnly` reporting `CLEAN`?
- Do the automated tests pass, and do all relative Markdown links point to files that exist?

See [LICENSE](LICENSE) for the project license. Operator-supplied third-party software retains its own license.
