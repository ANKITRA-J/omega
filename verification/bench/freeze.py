"""Check the original release without touching the physical directory."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parents[2]
base = '554737d548d1ce9f98073ccb86909ce1a8aa3d44'
paths = ['src', 'spec', 'reports/final-checks.json']
subprocess.run(['git', 'diff', '--exit-code', base, '--', *paths], cwd=root, check=True)
extra = subprocess.check_output(['git', 'ls-files', '--others', '--exclude-standard', '--', *paths], cwd=root)
if extra:
    sys.exit(f'Unexpected files in frozen paths: {extra!r}')
report = json.loads((root/'reports/final-checks.json').read_text())
gds = root/'build/physical/final/gds/tt_um_ankitraj_interval.gds'
digest = hashlib.sha256(gds.read_bytes()).hexdigest()
if digest != report['inputs_sha256']['gds']:
    sys.exit('GDS mismatch')
print('Verified', base, *paths)
print('GDS SHA-256', digest)
print('Archived evidence (no sign-off rerun)')
for row in report['extracted']:
    print(*row)
print(report['checks'])
print(report['power_grid'])
