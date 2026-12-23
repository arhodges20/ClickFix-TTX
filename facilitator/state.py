"""Shared constants and mutable state for the facilitator server."""
import os
from pathlib import Path
import re
import threading

ROOT = Path(os.getenv('TTX_ROOT', '/var/www/html/ttx'))
SOURCE = Path(os.getenv('TTX_SOURCE', '/opt/ttx/rmm'))
ACCESS_LOG = Path(os.getenv('TTX_ACCESS_LOG', '/var/log/nginx/ttx-access.log'))
PAGE = Path(__file__).with_name('index.html')
THEME = Path(__file__).with_name('theme.css')
MASCOT = Path(__file__).with_name('mascot.png')
FAVICON = Path(__file__).with_name('favicon.png')
APP_JS = Path(__file__).with_name('app.js')
LURES = ROOT / 'lures'
REQUEST = re.compile(r'\[([^]]+)\] "GET ([^ ]+) HTTP/[^"]+" (\d+)')

LURE_TEMPLATES = {
    'captcha': {
        'name': 'Streaming CAPTCHA',
        'description': 'Fake video streaming site with a human-verification popup',
        'file': 'captcha.html',
    },
    'update': {
        'name': 'Windows Update',
        'description': 'Fake Windows Update screen requiring manual verification to install a security patch',
        'file': 'update.html',
    },
    'mfa': {
        'name': 'MFA Security Alert',
        'description': 'Fake Microsoft sign-in page with an identity verification prompt triggered by suspicious activity',
        'file': 'mfa.html',
    },
}

_lure_template = 'captcha'

_switch_lock = threading.Lock()

_difficulty = 'normal'

_delivery_method = 'clickfix'

_staging_flags = {
    'cradle': False,
    'jitter': False,
}

_payload_flags = {
    'amsi': False,
    'etw': False,
    'strings': False,
    'unhook': False,
    'mitigation': False,
    'fileless': False,
}

RUN_DIALOG_COMMAND_LIMIT = 259

_CONFIG_VARS = [
    {'env': 'RUSTDESK_PASSWORD',    'label': 'RustDesk password',       'tool': 'rustdesk'},
    {'env': 'SPLASHTOP_DCODE',      'label': 'Splashtop deploy code',   'tool': 'splashtop'},
    {'env': 'BEACONATOR_SERVER',    'label': 'Beaconator C2 server',    'tool': 'simplebeacon'},
    {'env': 'BEACONATOR_PORT',      'label': 'Beaconator C2 port',      'tool': 'simplebeacon'},
    {'env': 'BEACONATOR_ENCODING',  'label': 'Beaconator encoding',     'tool': 'simplebeacon'},
    {'env': 'BEACONATOR_INTERVAL',  'label': 'Beaconator interval (s)', 'tool': 'simplebeacon'},
]


