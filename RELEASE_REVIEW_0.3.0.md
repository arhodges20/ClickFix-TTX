# Proposed 0.3.0 release review

This is a preparation note for merging `weaponization` into `main`. It is not a release announcement or a claim that every setting has been validated on Windows. The branch adds facilitator difficulty, evasion, and weaponization settings, live regeneration of served scripts, participant page changes, and launch length diagnostics. See the [README](README.md) for setup and the [facilitator overview](FACILITATOR_OVERVIEW.md) for event meanings.

## What the branch review establishes

- The documented settings correspond to controls in the facilitator dashboard and handlers in `facilitator/server.py`.
- The participant page instructs use of Windows Run. The facilitator measures the clipboard value against a conservative 259-character budget and warns on longer values.
- The budget does not validate Windows parsing or execution. With LOLBin selected, it measures the short `mshta` clipboard value, not the command embedded in the HTA.
- The event timeline reflects requests observed by the server. It does not prove installation, a successful connection, or that a mitigation policy took effect.
- Source module files remain in the checkout. The running container prepares served copies; dashboard selections reset after container recreation.

## Validation before merging and tagging

- [ ] Run `python -m unittest discover -s tests` and record the tested commit. These tests exercise transforms and API behavior; they do not drive Windows Run.
- [ ] Run `bash preflight.sh` with the selected module's real payload and settings on the intended Docker host.
- [ ] On a resettable Windows VM, test the exact participant URL and selected settings through the Run dialog. Confirm whether the first-stage request arrives and record any failure before it.
- [ ] Check the selected module's own client or console for its real outcome; compare that result with dashboard events.
- [ ] Restore the VM snapshot or follow the [cleanup guide](cleanup-scripts/README.md), then verify no known artifacts remain.
- [ ] Review the `main...weaponization` diff and merge it when the above checks meet the release criteria. Tag `v0.3.0` only after merging and validating the intended commit.

Known coverage limit: this repository does not include an automated Windows Run, CMD, Windows PowerShell 5.1, or PowerShell 7 launch matrix. The Run length indicator is a diagnostic, not a compatibility certification.
