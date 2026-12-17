"""Local-only facilitator dashboard for the nginx beacon log."""
import csv
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import StringIO
import json
import os
from pathlib import Path
import re
from urllib.parse import parse_qs, urlsplit

ROOT = Path(os.getenv('TTX_ROOT', '/var/www/html/ttx'))
ACCESS_LOG = Path(os.getenv('TTX_ACCESS_LOG', '/var/log/nginx/ttx-access.log'))
PAGE = Path(__file__).with_name('index.html')
REQUEST = re.compile(r'\[([^]]+)\] "GET ([^ ]+) HTTP/[^"]+" (\d+)')


def parse_event(line):
    match = REQUEST.search(line)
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
    if not ACCESS_LOG.exists():
        return []
    # Bound memory for long workshops; the export contains the most recent 5000.
    from collections import deque
    with ACCESS_LOG.open(errors='replace') as log:
        lines = deque(log, maxlen=10000)
    return [event for line in lines if (event := parse_event(line))][-5000:]


def status():
    active = (ROOT / '.active-rmm')
    current = (ROOT / '.current-url')
    tool = active.read_text().strip() if active.exists() else 'Starting'
    url = current.read_text().strip() + '/ttx/' if current.exists() else ''
    tool_id = tool.split(' ', 1)[0]
    manifest = ROOT / 'rmm' / tool_id / 'manifest'
    payload = ''
    if manifest.exists():
        for line in manifest.read_text().splitlines():
            if line.startswith('PAYLOAD_FILE='):
                payload = line.partition('=')[2].strip('"')
                break
    ready = bool(payload and (ROOT / 'rmm' / tool_id / payload).is_file())
    return {'tool': tool, 'url': url, 'payload_ready': ready}


class Handler(BaseHTTPRequestHandler):
    def send(self, content, content_type, filename=None):
        self.send_response(200)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(content)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'")
        if filename:
            self.send_header('Content-Disposition', f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        route = urlsplit(self.path).path
        if route == '/':
            self.send(PAGE.read_bytes(), 'text/html; charset=utf-8')
        elif route == '/api/status':
            self.send(json.dumps(status()).encode(), 'application/json')
        elif route == '/api/events':
            self.send(json.dumps(events()).encode(), 'application/json')
        elif route == '/api/export.csv':
            output = StringIO()
            writer = csv.DictWriter(output, fieldnames=['time', 'host', 'user', 'stage'])
            writer.writeheader()
            writer.writerows(events())
            self.send(output.getvalue().encode(), 'text/csv; charset=utf-8', 'ttx-events.csv')
        else:
            self.send_error(404)


def main():
    server = ThreadingHTTPServer(('0.0.0.0', 3000), Handler)
    server.serve_forever()


if __name__ == '__main__':
    main()
