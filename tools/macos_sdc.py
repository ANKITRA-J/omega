"""Optional macOS workaround for OpenSTA report output in a private venv."""
import sys
from pathlib import Path
from importlib.metadata import version
import librelane

path = Path(librelane.__file__).resolve().parent / 'scripts/openroad/common/io.tcl'
if sys.prefix == sys.base_prefix or not path.is_relative_to(Path(sys.prefix).resolve()):
    sys.exit('Use a dedicated virtual environment')
if version('librelane') != '3.1.0':
    sys.exit('This workaround was tested with LibreLane 3.1.0 only')
original = path.read_text()
old = 'write_sdc /dev/stdout'
if original.count(old) != 1:
    sys.exit('Expected a single original write_sdc command')
with path.with_suffix('.tcl.orig').open('x') as backup:
    backup.write(original)
path.write_text(original.replace(old, '''set sdc_dump [file join $::env(STEP_DIR) "export-[pid].sdc"]
    write_sdc $sdc_dump
    set dump [open $sdc_dump r]
    puts -nonewline [read $dump]
    close $dump
    file delete $sdc_dump'''))
