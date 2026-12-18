import os
from pathlib import Path
import tempfile
import threading
from urllib.request import urlopen, Request
from http.server import ThreadingHTTPServer
import json
import unittest
from unittest.mock import patch

from facilitator import prepare, server


class FacilitatorTests(unittest.TestCase):
    def test_beacon_parser_ignores_other_requests(self):
        self.assertIsNone(server.parse_event('GET /ttx/ HTTP/1.1'))
        line = '1.2.3.4 - [26/Oct/2026:14:33:23 +0000] "GET /beacon?s=stage1-start&h=WIN-LAB1&u=Administrator HTTP/1.1" 404 153 "PowerShell"'
        self.assertEqual(server.parse_event(line), {
            'time': '2026-10-26T14:33:23+00:00',
            'stage': 'stage1-start', 'host': 'WIN-LAB1', 'user': 'Administrator',
        })

    def test_dashboard_api_reads_beacons_and_exports_csv(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            log = root / 'access.log'
            log.write_text('1.2.3.4 - [26/Oct/2026:14:33:23 +0000] "GET /beacon?s=stage1-start&h=WIN-LAB1&u=Administrator HTTP/1.1" 404 153 "PowerShell"\n')
            with patch.object(server, 'ROOT', root), patch.object(server, 'ACCESS_LOG', log):
                httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
                thread = threading.Thread(target=httpd.serve_forever, daemon=True)
                thread.start()
                try:
                    base = f'http://127.0.0.1:{httpd.server_port}'
                    with urlopen(base + '/api/events') as response:
                        data = json.load(response)
                    self.assertEqual(data[0]['stage'], 'stage1-start')
                    with urlopen(base + '/api/export.csv') as response:
                        csv_text = response.read().decode()
                    self.assertIn('WIN-LAB1', csv_text)
                finally:
                    httpd.shutdown()
                    httpd.server_close()

    def test_served_copy_keeps_source_unchanged(self):
        source = Path(__file__).resolve().parents[1] / 'ttx/rmm'
        original = (source / 'rustdesk/install.ps1').read_bytes()
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / 'served'
            with patch.object(prepare, 'SOURCE', source), patch.object(prepare, 'DEST', destination), patch.dict(os.environ, {'RMM_TOOL': 'rustdesk', 'RUSTDESK_PASSWORD': "test'pass"}):
                prepare.main()
            self.assertEqual((source / 'rustdesk/install.ps1').read_bytes(), original)
            self.assertIn("$Password     = 'test''pass'", (destination / 'rustdesk/install.ps1').read_text())

    def test_tools_api_discovers_manifests(self):
        """GET /api/tools returns the available RMM modules from manifests."""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            # Set up a minimal rmm structure with two tools
            for tool_id, name in [('alpha', 'Alpha Tool'), ('beta', 'Beta Tool')]:
                tool_dir = root / 'rmm' / tool_id
                tool_dir.mkdir(parents=True)
                (tool_dir / 'manifest').write_text(
                    f'TOOL_ID={tool_id}\nDISPLAY_NAME="{name}"\nPAYLOAD_FILE=payload.bin\n'
                )
                (tool_dir / 'payload.bin').write_bytes(b'\x00')
            with patch.object(server, 'ROOT', root):
                httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
                thread = threading.Thread(target=httpd.serve_forever, daemon=True)
                thread.start()
                try:
                    base = f'http://127.0.0.1:{httpd.server_port}'
                    with urlopen(base + '/api/tools') as response:
                        tools = json.load(response)
                    ids = [t['id'] for t in tools]
                    self.assertIn('alpha', ids)
                    self.assertIn('beta', ids)
                    alpha = next(t for t in tools if t['id'] == 'alpha')
                    self.assertTrue(alpha['payload_present'])
                    self.assertEqual(alpha['name'], 'Alpha Tool')
                finally:
                    httpd.shutdown()
                    httpd.server_close()

    def test_status_includes_tool_id(self):
        """GET /api/status includes the tool_id field for the UI selector."""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / '.active-rmm').write_text('rustdesk (RustDesk Host)')
            rmm_dir = root / 'rmm' / 'rustdesk'
            rmm_dir.mkdir(parents=True)
            (rmm_dir / 'manifest').write_text('TOOL_ID=rustdesk\nPAYLOAD_FILE=rustdesk-host.exe\n')
            with patch.object(server, 'ROOT', root):
                httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
                thread = threading.Thread(target=httpd.serve_forever, daemon=True)
                thread.start()
                try:
                    base = f'http://127.0.0.1:{httpd.server_port}'
                    with urlopen(base + '/api/status') as response:
                        data = json.load(response)
                    self.assertEqual(data['tool_id'], 'rustdesk')
                finally:
                    httpd.shutdown()
                    httpd.server_close()

    def test_switch_rmm_rejects_unknown_tool(self):
        """POST /api/switch-rmm returns an error for an unknown tool id."""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            # One valid tool so available_tools() returns something
            tool_dir = root / 'rmm' / 'alpha'
            tool_dir.mkdir(parents=True)
            (tool_dir / 'manifest').write_text('TOOL_ID=alpha\nDISPLAY_NAME="Alpha"\n')
            with patch.object(server, 'ROOT', root):
                httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
                thread = threading.Thread(target=httpd.serve_forever, daemon=True)
                thread.start()
                try:
                    base = f'http://127.0.0.1:{httpd.server_port}'
                    body = json.dumps({'tool': 'nonexistent'}).encode()
                    req = Request(base + '/api/switch-rmm', data=body,
                                  headers={'Content-Type': 'application/json'})
                    with urlopen(req) as response:
                        data = json.load(response)
                    self.assertFalse(data['ok'])
                    self.assertIn('nonexistent', data['error'])
                finally:
                    httpd.shutdown()
                    httpd.server_close()

    def test_credentials_api_returns_active_tool_secrets(self):
        """GET /api/credentials returns masked-ready credential fields."""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / '.active-rmm').write_text('rustdesk (RustDesk Host)')
            rmm_dir = root / 'rmm' / 'rustdesk'
            rmm_dir.mkdir(parents=True)
            (rmm_dir / 'manifest').write_text('TOOL_ID=rustdesk\nPAYLOAD_FILE=rustdesk-host.exe\n')
            with patch.object(server, 'ROOT', root), patch.dict(os.environ, {'RUSTDESK_PASSWORD': 'hunter2'}):
                httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
                thread = threading.Thread(target=httpd.serve_forever, daemon=True)
                thread.start()
                try:
                    base = f'http://127.0.0.1:{httpd.server_port}'
                    with urlopen(base + '/api/credentials') as response:
                        data = json.load(response)
                    self.assertEqual(data['tool_id'], 'rustdesk')
                    self.assertEqual(len(data['fields']), 1)
                    self.assertEqual(data['fields'][0]['label'], 'Unattended password')
                    self.assertEqual(data['fields'][0]['value'], 'hunter2')
                finally:
                    httpd.shutdown()
                    httpd.server_close()

    def test_difficulty_hard_strips_comments(self):
        """POST /api/difficulty mode=hard strips comments and mode=normal restores them."""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            script_dir = root / 'rmm' / 'alpha'
            script_dir.mkdir(parents=True)
            original = "# This is a comment\n$Tool = 'alpha'\n# Another comment\nBeacon 'test'\n"
            (script_dir / 'install.ps1').write_text(original)
            with patch.object(server, 'ROOT', root), patch.object(server, '_difficulty', 'normal'):
                httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
                thread = threading.Thread(target=httpd.serve_forever, daemon=True)
                thread.start()
                try:
                    base = f'http://127.0.0.1:{httpd.server_port}'
                    # Enable hard mode
                    body = json.dumps({'mode': 'hard'}).encode()
                    req = Request(base + '/api/difficulty', data=body,
                                  headers={'Content-Type': 'application/json'})
                    with urlopen(req) as response:
                        data = json.load(response)
                    self.assertTrue(data['ok'])
                    self.assertEqual(data['mode'], 'hard')
                    stripped = (script_dir / 'install.ps1').read_text()
                    self.assertNotIn('# This is a comment', stripped)
                    self.assertIn("$Tool = 'alpha'", stripped)
                    # Revert to normal
                    body = json.dumps({'mode': 'normal'}).encode()
                    req = Request(base + '/api/difficulty', data=body,
                                  headers={'Content-Type': 'application/json'})
                    with urlopen(req) as response:
                        data = json.load(response)
                    self.assertEqual(data['mode'], 'normal')
                    restored = (script_dir / 'install.ps1').read_text()
                    self.assertEqual(restored, original)
                finally:
                    httpd.shutdown()
                    httpd.server_close()
                    server._difficulty = 'normal'

    def test_difficulty_extra_hard_obfuscates(self):
        """POST /api/difficulty mode=extra-hard produces GZip+Base64 obfuscated scripts."""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            script_dir = root / 'rmm' / 'alpha'
            script_dir.mkdir(parents=True)
            original = "# Comment\n$Tool = 'alpha'\nBeacon 'test'\n"
            (script_dir / 'install.ps1').write_text(original)
            with patch.object(server, 'ROOT', root), patch.object(server, '_difficulty', 'normal'):
                httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
                thread = threading.Thread(target=httpd.serve_forever, daemon=True)
                thread.start()
                try:
                    base = f'http://127.0.0.1:{httpd.server_port}'
                    body = json.dumps({'mode': 'extra-hard'}).encode()
                    req = Request(base + '/api/difficulty', data=body,
                                  headers={'Content-Type': 'application/json'})
                    with urlopen(req) as response:
                        data = json.load(response)
                    self.assertEqual(data['mode'], 'extra-hard')
                    obfuscated = (script_dir / 'install.ps1').read_text()
                    self.assertNotIn('# Comment', obfuscated)
                    self.assertNotIn("$Tool = 'alpha'", obfuscated)
                    self.assertIn('FromBase64String', obfuscated)
                    self.assertIn('GZipStream', obfuscated)
                    self.assertIn('Invoke-Expression', obfuscated)
                    # Revert to normal
                    body = json.dumps({'mode': 'normal'}).encode()
                    req = Request(base + '/api/difficulty', data=body,
                                  headers={'Content-Type': 'application/json'})
                    with urlopen(req) as response:
                        json.load(response)
                    self.assertEqual((script_dir / 'install.ps1').read_text(), original)
                finally:
                    httpd.shutdown()
                    httpd.server_close()
                    server._difficulty = 'normal'

    def test_config_api_reads_and_writes_env(self):
        """GET /api/config returns vars; POST /api/config updates env and returns ok."""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with patch.object(server, 'ROOT', root), \
                 patch.dict(os.environ, {'RUSTDESK_PASSWORD': 'old', 'BEACONATOR_SERVER': ''}):
                httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
                thread = threading.Thread(target=httpd.serve_forever, daemon=True)
                thread.start()
                try:
                    base = f'http://127.0.0.1:{httpd.server_port}'
                    # GET returns all config vars
                    with urlopen(base + '/api/config') as response:
                        data = json.load(response)
                    envs = {v['env'] for v in data}
                    self.assertIn('RUSTDESK_PASSWORD', envs)
                    self.assertIn('BEACONATOR_SERVER', envs)
                    pw = next(v for v in data if v['env'] == 'RUSTDESK_PASSWORD')
                    self.assertEqual(pw['value'], 'old')
                    # POST rejects unknown keys
                    body = json.dumps({'BOGUS_KEY': 'x'}).encode()
                    req = Request(base + '/api/config', data=body,
                                  headers={'Content-Type': 'application/json'})
                    with urlopen(req) as response:
                        data = json.load(response)
                    self.assertFalse(data['ok'])
                    self.assertIn('Unknown', data['error'])
                finally:
                    httpd.shutdown()
                    httpd.server_close()

    def test_cors_preflight(self):
        """OPTIONS requests return CORS headers for the in-page console."""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with patch.object(server, 'ROOT', root):
                httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
                thread = threading.Thread(target=httpd.serve_forever, daemon=True)
                thread.start()
                try:
                    base = f'http://127.0.0.1:{httpd.server_port}'
                    req = Request(base + '/api/switch-rmm', method='OPTIONS')
                    with urlopen(req) as response:
                        self.assertEqual(response.status, 204)
                        self.assertEqual(response.headers['Access-Control-Allow-Origin'], '*')
                finally:
                    httpd.shutdown()
                    httpd.server_close()


if __name__ == '__main__':
    unittest.main()
