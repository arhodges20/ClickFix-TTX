"""Facilitator dashboard and API for the nginx beacon log."""
import csv
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
from urllib.parse import parse_qs, urlsplit

from . import state
from . import transforms


# ── Event parsing ───────────────────────────────────────────────────────
def parse_event(line):
    match = state.REQUEST.search(line)
    if not match:
        return None
    when, target, _status = match.groups()
    url = urlsplit(target)
    if url.path != '/beacon':
        return None
    fields = parse_qs(url.query, keep_blank_values=True)
    stage = fields.get('s', [''])[0]
    if not stage:
        return None
    try:
        timestamp = datetime.strptime(when, '%d/%b/%Y:%H:%M:%S %z').isoformat()
    except ValueError:
        timestamp = when
    return {
        'time': timestamp,
        'stage': stage,
        'host': fields.get('h', [''])[0],
        'user': fields.get('u', [''])[0],
    }


def events():
    if not state.ACCESS_LOG.exists():
        return []
    from collections import deque
    with state.ACCESS_LOG.open(errors='replace') as log:
        lines = deque(log, maxlen=10000)
    return [event for line in lines if (event := parse_event(line))][-5000:]


# ── Module discovery ────────────────────────────────────────────────────
def _parse_manifest(path):
    fields = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        key, _, value = line.partition('=')
        fields[key.strip()] = value.strip().strip('"')
    return fields


def available_tools():
    """Discover every RMM module from rmm/*/manifest under ROOT."""
    tools = []
    rmm_dir = state.ROOT / 'rmm'
    if not rmm_dir.is_dir():
        return tools
    for manifest in sorted(rmm_dir.glob('*/manifest')):
        fields = _parse_manifest(manifest)
        tool_id = fields.get('TOOL_ID', '')
        if not tool_id:
            continue
        payload_file = fields.get('PAYLOAD_FILE', '')
        payload_present = bool(
            payload_file and (rmm_dir / tool_id / payload_file).is_file()
        )
        tools.append({
            'id': tool_id,
            'name': fields.get('DISPLAY_NAME', tool_id),
            'payload_file': payload_file,
            'payload_present': payload_present,
            'readme': fields.get('README', ''),
        })
    return tools


def status():
    active = (state.ROOT / '.active-rmm')
    current = (state.ROOT / '.current-url')
    tool = active.read_text().strip() if active.exists() else 'Starting'
    url = current.read_text().strip() + '/ttx/' if current.exists() else ''
    tool_id = tool.split(' ', 1)[0]
    manifest = state.ROOT / 'rmm' / tool_id / 'manifest'
    payload = ''
    if manifest.exists():
        for line in manifest.read_text().splitlines():
            if line.startswith('PAYLOAD_FILE='):
                payload = line.partition('=')[2].strip('"')
                break
    ready = bool(payload and (state.ROOT / 'rmm' / tool_id / payload).is_file())
    return {'tool': tool, 'tool_id': tool_id, 'url': url, 'payload_ready': ready}


def credentials():
    """Return the connection credentials for the active tool from env vars."""
    st = status()
    tool_id = st.get('tool_id', '')
    creds = {'tool_id': tool_id, 'fields': []}
    if tool_id == 'rustdesk':
        creds['fields'].append({
            'label': 'Unattended password',
            'value': os.getenv('RUSTDESK_PASSWORD', ''),
        })
    elif tool_id == 'splashtop':
        creds['fields'].append({
            'label': 'Deployment code',
            'value': os.getenv('SPLASHTOP_DCODE', ''),
        })
    elif tool_id == 'simplebeacon':
        creds['fields'].append({
            'label': 'C2 server',
            'value': os.getenv('BEACONATOR_SERVER', ''),
        })
        creds['fields'].append({
            'label': 'C2 port',
            'value': os.getenv('BEACONATOR_PORT', '5074'),
        })
    return creds


# ── Config management ───────────────────────────────────────────────────
def get_config():
    return [
        {'env': v['env'], 'label': v['label'], 'tool': v['tool'],
         'value': os.getenv(v['env'], '')}
        for v in state._CONFIG_VARS
    ]


def set_config(changes):
    """Apply config changes: update env vars and rebake served scripts."""
    allowed = {v['env'] for v in state._CONFIG_VARS}
    bad = set(changes) - allowed
    if bad:
        return False, f'Unknown config keys: {", ".join(sorted(bad))}'

    for key, value in changes.items():
        os.environ[key] = str(value)

    st = status()
    tool_id = st.get('tool_id', 'splashtop')
    with state._switch_lock:
        try:
            env = {**os.environ, 'RMM_TOOL': tool_id}
            subprocess.run(
                ['python3', str(Path(__file__).with_name('prepare.py'))],
                env=env, check=True, capture_output=True, text=True,
            )
            select_script = state.ROOT / 'select-rmm.sh'
            subprocess.run(
                ['bash', str(select_script), tool_id],
                check=True, capture_output=True, text=True,
            )
            current_url_file = state.ROOT / '.current-url'
            if current_url_file.exists():
                url = current_url_file.read_text().strip()
                set_url_script = state.ROOT / 'set-url.sh'
                subprocess.run(
                    ['bash', str(set_url_script), url],
                    check=True, capture_output=True, text=True,
                )
            transforms._clear_orig_files()
            if state._difficulty != 'normal' or any(state._payload_flags.values()) or any(state._staging_flags.values()) or state._delivery_method != 'clickfix':
                transforms._apply_all_transforms()
            return True, 'Configuration updated and scripts rebaked'
        except subprocess.CalledProcessError as exc:
            detail = (exc.stderr or exc.stdout or str(exc)).strip()
            return False, f'Rebake failed: {detail}'


def switch_tool(new_tool_id):
    """Switch the active RMM module at runtime."""
    known_ids = {t['id'] for t in available_tools()}
    if new_tool_id not in known_ids:
        return False, f'Unknown tool "{new_tool_id}". Available: {", ".join(sorted(known_ids))}'

    with state._switch_lock:
        try:
            env = {**os.environ, 'RMM_TOOL': new_tool_id}
            subprocess.run(
                ['python3', str(Path(__file__).with_name('prepare.py'))],
                env=env, check=True, capture_output=True, text=True,
            )
            select_script = state.ROOT / 'select-rmm.sh'
            subprocess.run(
                ['bash', str(select_script), new_tool_id],
                check=True, capture_output=True, text=True,
            )
            current_url_file = state.ROOT / '.current-url'
            if current_url_file.exists():
                url = current_url_file.read_text().strip()
                set_url_script = state.ROOT / 'set-url.sh'
                subprocess.run(
                    ['bash', str(set_url_script), url],
                    check=True, capture_output=True, text=True,
                )
            transforms._clear_orig_files()
            if state._difficulty != 'normal' or any(state._payload_flags.values()) or any(state._staging_flags.values()) or state._delivery_method != 'clickfix':
                transforms._apply_all_transforms()
            return True, f'Switched to {new_tool_id}'
        except subprocess.CalledProcessError as exc:
            detail = (exc.stderr or exc.stdout or str(exc)).strip()
            return False, f'Switch failed: {detail}'


# ── HTTP handler ────────────────────────────────────────────────────────
class Handler(BaseHTTPRequestHandler):

    def _send(self, content, content_type, filename=None):
        self.send_response(200)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(content)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        if content_type.startswith('text/html'):
            self.send_header('Content-Security-Policy', "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'")
        if filename:
            self.send_header('Content-Disposition', f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(content)

    # Keep the old name as an alias so any external code that calls handler.send() still works.
    send = _send

    def _read_json_body(self):
        length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(length) if length else b'{}'
        return json.loads(body)

    def _json_error(self, message):
        self._send(json.dumps({'ok': False, 'error': message}).encode(), 'application/json')

    def _json_ok(self, payload):
        self._send(json.dumps(payload).encode(), 'application/json')

    # ── GET routes ───────────────────────────────────────────────────
    def _get_root(self):
        self._send(state.PAGE.read_bytes(), 'text/html; charset=utf-8')

    def _get_theme(self):
        self._send(state.THEME.read_bytes(), 'text/css; charset=utf-8')

    def _get_app_js(self):
        self._send(state.APP_JS.read_bytes(), 'application/javascript; charset=utf-8')

    def _get_mascot(self):
        self._send(state.MASCOT.read_bytes(), 'image/png')

    def _get_favicon(self):
        self._send(state.FAVICON.read_bytes(), 'image/png')

    def _get_status(self):
        self._json_ok(status())

    def _get_events(self):
        self._json_ok(events())

    def _get_tools(self):
        self._json_ok(available_tools())

    def _get_credentials(self):
        self._json_ok(credentials())

    def _get_difficulty(self):
        self._json_ok({'mode': state._difficulty})

    def _get_delivery(self):
        self._json_ok({
            'method': state._delivery_method,
            'launch': transforms._current_launch_diagnostics(),
        })

    def _get_staging(self):
        self._json_ok({
            'flags': dict(state._staging_flags),
            'launch': transforms._current_launch_diagnostics(),
        })

    def _get_payload(self):
        self._json_ok({
            'flags': dict(state._payload_flags),
        })

    def _get_lure(self):
        templates = []
        for tid, meta in state.LURE_TEMPLATES.items():
            templates.append({
                'id': tid,
                'name': meta['name'],
                'description': meta['description'],
                'active': tid == state._lure_template,
            })
        self._json_ok({
            'active': state._lure_template,
            'templates': templates,
        })

    def _get_config(self):
        self._json_ok(get_config())

    def _get_export_csv(self):
        output = StringIO()
        writer = csv.DictWriter(output, fieldnames=['time', 'host', 'user', 'stage'])
        writer.writeheader()
        writer.writerows(events())
        self._send(output.getvalue().encode(), 'text/csv; charset=utf-8', 'ttx-events.csv')

    _GET_ROUTES = {
        '/': '_get_root',
        '/theme.css': '_get_theme',
        '/app.js': '_get_app_js',
        '/mascot.png': '_get_mascot',
        '/favicon.png': '_get_favicon',
        '/api/status': '_get_status',
        '/api/events': '_get_events',
        '/api/tools': '_get_tools',
        '/api/credentials': '_get_credentials',
        '/api/difficulty': '_get_difficulty',
        '/api/delivery': '_get_delivery',
        '/api/staging': '_get_staging',
        '/api/payload': '_get_payload',
        '/api/lure': '_get_lure',
        '/api/config': '_get_config',
        '/api/export.csv': '_get_export_csv',
    }

    # ── POST routes ──────────────────────────────────────────────────
    def _post_switch_rmm(self):
        try:
            data = self._read_json_body()
        except (json.JSONDecodeError, ValueError):
            return self._json_error('Invalid JSON')
        tool_id = data.get('tool', '').strip()
        if not tool_id:
            return self._json_error('Missing "tool" field')
        ok, message = switch_tool(tool_id)
        self._json_ok({'ok': ok, 'error': '' if ok else message, 'message': message})

    def _post_config(self):
        try:
            data = self._read_json_body()
        except (json.JSONDecodeError, ValueError):
            return self._json_error('Invalid JSON')
        if not isinstance(data, dict):
            return self._json_error('Expected object of env-var changes')
        ok, message = set_config(data)
        self._json_ok({'ok': ok, 'error': '' if ok else message, 'message': message})

    def _post_lure(self):
        try:
            data = self._read_json_body()
        except (json.JSONDecodeError, ValueError):
            return self._json_error('Invalid JSON')
        template_id = data.get('template', '').strip()
        if not template_id:
            return self._json_error('Missing "template" field')
        with state._switch_lock:
            ok, message = transforms.switch_lure(template_id)
        self._json_ok({
            'ok': ok,
            'error': '' if ok else message,
            'message': message,
            'active': state._lure_template,
        })

    def _post_events_clear(self):
        try:
            state.ACCESS_LOG.write_text('')
        except OSError as exc:
            return self._json_error(str(exc))
        self._json_ok({'ok': True})

    def _post_difficulty(self):
        try:
            data = self._read_json_body()
        except (json.JSONDecodeError, ValueError):
            return self._json_error('Invalid JSON')
        mode = data.get('mode', 'normal')
        if mode not in ('normal', 'hard', 'extra-hard'):
            return self._json_error(f'Unknown mode "{mode}"')
        if mode != state._difficulty:
            state._difficulty = mode
            transforms._apply_all_transforms()
        self._json_ok({'ok': True, 'mode': state._difficulty})

    def _post_delivery(self):
        try:
            data = self._read_json_body()
        except (json.JSONDecodeError, ValueError):
            return self._json_error('Invalid JSON')
        method = data.get('method', '').strip()
        if method not in ('clickfix', 'termfix', 'lolbin'):
            return self._json_error(f'Unknown delivery method "{method}". Use clickfix, termfix, or lolbin')
        if method != state._delivery_method:
            state._delivery_method = method
            transforms._apply_all_transforms()
        self._json_ok({
            'ok': True,
            'method': state._delivery_method,
            'flags': dict(state._payload_flags),
            'launch': transforms._current_launch_diagnostics(),
        })

    def _post_staging(self):
        try:
            data = self._read_json_body()
        except (json.JSONDecodeError, ValueError):
            return self._json_error('Invalid JSON')
        if 'flags' not in data or not isinstance(data['flags'], dict):
            return self._json_error('flags must be an object')
        flags = data['flags']
        bad = set(flags) - set(state._staging_flags)
        if bad:
            return self._json_error(f'Unknown flags: {", ".join(sorted(bad))}')
        new_flags = dict(state._staging_flags)
        for k, v in flags.items():
            new_flags[k] = bool(v)
        if new_flags != state._staging_flags:
            state._staging_flags = new_flags
            transforms._apply_all_transforms()
        self._json_ok({
            'ok': True,
            'flags': dict(state._staging_flags),
            'launch': transforms._current_launch_diagnostics(),
        })

    def _post_payload(self):
        try:
            data = self._read_json_body()
        except (json.JSONDecodeError, ValueError):
            return self._json_error('Invalid JSON')
        if 'flags' not in data or not isinstance(data['flags'], dict):
            return self._json_error('flags must be an object')
        flags = data['flags']
        bad = set(flags) - set(state._payload_flags)
        if bad:
            return self._json_error(f'Unknown flags: {", ".join(sorted(bad))}')
        new_flags = dict(state._payload_flags)
        for k, v in flags.items():
            new_flags[k] = bool(v)
        if new_flags != state._payload_flags:
            state._payload_flags = new_flags
            transforms._apply_all_transforms()
        self._json_ok({
            'ok': True,
            'flags': dict(state._payload_flags),
        })

    _POST_ROUTES = {
        '/api/switch-rmm': '_post_switch_rmm',
        '/api/config': '_post_config',
        '/api/lure': '_post_lure',
        '/api/events/clear': '_post_events_clear',
        '/api/difficulty': '_post_difficulty',
        '/api/delivery': '_post_delivery',
        '/api/staging': '_post_staging',
        '/api/payload': '_post_payload',
    }

    # ── Dispatch ─────────────────────────────────────────────────────
    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.send_header('Content-Length', '0')
        self.end_headers()

    def do_GET(self):
        route = urlsplit(self.path).path
        handler = self._GET_ROUTES.get(route)
        if handler:
            getattr(self, handler)()
        else:
            self.send_error(404)

    def do_POST(self):
        route = urlsplit(self.path).path
        handler = self._POST_ROUTES.get(route)
        if handler:
            getattr(self, handler)()
        else:
            self.send_error(404)


def main():
    server = ThreadingHTTPServer(('0.0.0.0', 3000), Handler)
    server.serve_forever()


if __name__ == '__main__':
    main()
