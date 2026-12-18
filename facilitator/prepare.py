"""Prepare served module copies from read-only operator files."""
import os
from pathlib import Path
import re
import shutil

SOURCE = Path('/opt/ttx/rmm')
DEST = Path('/var/www/html/ttx/rmm')


def ps_string(value):
    return "'" + value.replace("'", "''") + "'"


def setting(path, variable, value):
    if not value:
        return
    content = path.read_text()
    pattern = rf'(?m)^(\${re.escape(variable)}\s*=\s*)([^\r\n]+)'
    changed, count = re.subn(pattern, lambda match: match.group(1) + ps_string(value), content, count=1)
    if count != 1:
        raise ValueError(f'{variable} assignment missing from {path}')
    path.write_text(changed)


def main():
    shutil.copytree(SOURCE, DEST, dirs_exist_ok=True)
    tool = os.getenv('RMM_TOOL', 'splashtop')
    if tool == 'rustdesk':
        setting(DEST / tool / 'install.ps1', 'Password', os.getenv('RUSTDESK_PASSWORD'))
    elif tool == 'splashtop':
        setting(DEST / tool / 'install.ps1', 'DeploymentCode', os.getenv('SPLASHTOP_DCODE'))
    elif tool == 'simplebeacon':
        path = DEST / tool / 'install.ps1'
        setting(path, 'C2Server', os.getenv('BEACONATOR_SERVER'))
        for variable, field in [('BEACONATOR_PORT', 'C2Port'), ('BEACONATOR_ENCODING', 'C2Encoding'), ('BEACONATOR_INTERVAL', 'C2Interval')]:
            value = os.getenv(variable)
            if value:
                content = path.read_text()
                pattern = rf'(?m)^(\${field}\s*=\s*)([^\r\n]+)'
                replacement = ps_string(value) if field == 'C2Encoding' else str(int(value))
                changed, count = re.subn(pattern, lambda match: match.group(1) + replacement, content, count=1)
                if count != 1:
                    raise ValueError(f'{field} assignment missing from {path}')
                path.write_text(changed)

if __name__ == '__main__':
    main()
