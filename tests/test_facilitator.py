import os
from pathlib import Path
import tempfile
import threading
from urllib.request import urlopen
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


if __name__ == '__main__':
    unittest.main()
