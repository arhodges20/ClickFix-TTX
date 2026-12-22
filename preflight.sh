#!/usr/bin/env bash
# Check a deployment before starting a participant session.
set -u
cd "$(dirname "$0")"
errors=0
fail() { printf 'FAIL  %s\n' "$*"; errors=$((errors + 1)); }
ok() { printf 'OK    %s\n' "$*"; }

if command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
  ok 'Docker Compose is available'
  docker info >/dev/null 2>&1 && ok 'Docker daemon is reachable' || fail 'Docker daemon is not reachable'
else
  fail 'Docker Compose is unavailable'
fi

if [ -f .env ]; then
  # .env is an operator-owned shell-compatible file; values may be quoted.
  set -a
  # shellcheck disable=SC1091
  . ./.env
  set +a
  ok '.env is present'
  docker compose config --quiet >/dev/null 2>&1 && ok 'Compose configuration is valid' || fail 'Compose configuration is invalid'
else
  fail 'Missing .env: copy .env.example to .env, then run ./setup.sh'
fi

TOOL="${RMM_TOOL:-}"
if [ -z "$TOOL" ]; then
  fail 'RMM_TOOL is not set (run ./setup.sh)'
elif [[ ! "$TOOL" =~ ^[a-z0-9_-]+$ ]]; then
  fail 'RMM_TOOL must be a simple lowercase id'
else
  dir="ttx/rmm/$TOOL"
  if [ ! -f "$dir/manifest" ]; then
    fail "No manifest for $TOOL"
  else
    TOOL_ID=; DISPLAY_NAME=; PAYLOAD_FILE=; CHECK_PROCESS=; README=
    # shellcheck disable=SC1090
    . "$dir/manifest"
    [ "$TOOL_ID" = "$TOOL" ] && ok "Module id: $TOOL" || fail "Manifest TOOL_ID must match $TOOL"
    [ -n "$DISPLAY_NAME" ] || fail 'Manifest DISPLAY_NAME is empty'
    [ -n "$CHECK_PROCESS" ] || fail 'Manifest CHECK_PROCESS is empty'
    [ -f "$dir/install.ps1" ] && ok 'Installer script is present' || fail 'Installer script is missing'
    if [ -z "$PAYLOAD_FILE" ] || [ "$(basename "$PAYLOAD_FILE")" != "$PAYLOAD_FILE" ]; then
      fail 'Manifest PAYLOAD_FILE must be a filename'
    elif [ ! -s "$dir/$PAYLOAD_FILE" ]; then
      fail "Payload is missing: $dir/$PAYLOAD_FILE"
    elif [[ "$PAYLOAD_FILE" == *.exe ]] && [ "$(head -c 2 "$dir/$PAYLOAD_FILE")" != 'MZ' ]; then
      fail "Payload does not look like a Windows executable: $dir/$PAYLOAD_FILE"
    elif [[ "$PAYLOAD_FILE" == *.msi ]] && [ "$(od -An -tx1 -N8 "$dir/$PAYLOAD_FILE" | tr -d ' \n')" != 'd0cf11e0a1b11ae1' ]; then
      fail "Payload does not look like an MSI: $dir/$PAYLOAD_FILE"
    else
      ok "Payload is present: $dir/$PAYLOAD_FILE"
    fi
  fi
fi

case "$TOOL" in
  rustdesk)
    [ -n "${RUSTDESK_PASSWORD:-}" ] && ok 'RustDesk password is configured' || fail 'Set RUSTDESK_PASSWORD in .env'
    ;;
  splashtop)
    [ -n "${SPLASHTOP_DCODE:-}" ] && ok 'Splashtop deployment code is configured' || fail 'Set SPLASHTOP_DCODE in .env'
    ;;
  simplebeacon)
    [ -n "${BEACONATOR_SERVER:-}" ] && ok 'Beaconator server is configured' || fail 'Set BEACONATOR_SERVER in .env'
    [[ "${BEACONATOR_PORT:-5074}" =~ ^[0-9]+$ ]] &&
      [ "${BEACONATOR_PORT:-5074}" -ge 1 ] &&
      [ "${BEACONATOR_PORT:-5074}" -le 65535 ] || fail 'BEACONATOR_PORT must be 1–65535'
    [[ "${BEACONATOR_INTERVAL:-15}" =~ ^[0-9]+$ ]] &&
      [ "${BEACONATOR_INTERVAL:-15}" -ge 1 ] || fail 'BEACONATOR_INTERVAL must be a positive number'
    case "${BEACONATOR_ENCODING:-plaintext}" in
      plaintext|base64) ;;
      *) fail 'BEACONATOR_ENCODING must be plaintext or base64' ;;
    esac
    ;;
  cloudflared)
    ok 'Cloudflared module has no .env settings to configure'
    ;;
  cloudflared-webshell)
    ok 'Cloudflared web shell module has no .env settings to configure'
    ;;
esac

if [ "$errors" -gt 0 ]; then
  printf '\nPreflight failed: %s issue(s).\n' "$errors"
  exit 1
fi
printf '\nPreflight passed. Start with: docker compose up -d --build\n'
