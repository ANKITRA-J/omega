"""Check rendered text, section navigation, digests on each page and rebuild stability."""
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import sys

from pypdf import PdfReader

here = Path(__file__).resolve().parent
path = here/"Omega.pdf"
first = sha256(path.read_bytes()).digest()
subprocess.run([sys.executable, str(here/"build.py")],check=True)
if sha256(path.read_bytes()).digest()!=first:
    raise ValueError("PDF changed during rebuild")
doc = PdfReader(path)
parts = re.split("^# ",(here/"text.md").read_text(),flags=re.M)[1:]
if len(doc.pages)!=len(doc.outline) or len(doc.pages)!=len(parts) or not 18<=len(parts)<=25:
    raise ValueError("missing page or outline entry")
for i,(page,section) in enumerate(zip(doc.pages,parts),1):
    body = page.extract_text()
    if len(body)<1000 or section.splitlines()[0] not in body:
        raise ValueError(f"section missing on page {i}")
    for relative in section.splitlines()[1][2:].split():
        if sha256((here.parent/relative).read_bytes()).hexdigest()[:16] not in body:
            raise ValueError(f"missing digest on page {i}")
print(f"PASS {len(parts)} pages, section titles, bookmarks, page-level hashes and deterministic rebuild")
