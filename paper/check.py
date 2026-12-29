"""Check archived claims and compare the released PDF with a separate rebuild."""
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import sys

from pypdf import PdfReader

here = Path(__file__).resolve().parent
path = here / "Omega.pdf"
subprocess.run([sys.executable, str(here / "audit.py")], check=True)
subprocess.run([sys.executable, str(here / "render.py"), "--compare"], check=True)
doc = PdfReader(path)
source = (here / "text.md").read_text()
parts = re.split("^# ", source, flags=re.M)[1:]
if len(doc.pages) != len(doc.outline) or len(doc.pages) != len(parts) or not 18 <= len(parts) <= 25:
    raise ValueError("missing page or outline entry")

uris = []
internal = 0
for i, (page, section, bookmark) in enumerate(zip(doc.pages, parts, doc.outline), 1):
    body = page.extract_text()
    title, evidence = section.splitlines()[:2]
    if len(body) < 1000 or title not in body or bookmark.title != title:
        raise ValueError(f"section missing on page {i}")
    if doc.get_destination_page_number(bookmark) != i-1 or f"{i:02}    /    {len(parts)}" not in body:
        raise ValueError(f"pagination or bookmark mismatch on page {i}")
    primary = evidence[2:].split()[0]
    prefix = sha256((here.parent / primary).read_bytes()).hexdigest()[:16]
    if prefix not in body or primary not in body:
        raise ValueError(f"missing evidence footer on page {i}")
    for ref in page.get("/Annots", []):
        annot = ref.get_object()
        if "/Dest" in annot:
            if annot["/Dest"][0].idnum != doc.pages[-1].indirect_reference.idnum:
                raise ValueError(f"citation off target on page {i}")
            internal += 1
        else:
            uris.append(annot["/A"]["/URI"])

cited = re.findall(r"\[(\d+)\]", "".join(parts[:-1]))
listed = re.findall(r"^\[(\d+)\]", parts[-1], re.M)
if set(cited) != set(listed) or len(cited) != internal or len(listed) != len(uris):
    raise ValueError("citation and reference counts differ")
if uris != re.findall(r" \| (https://\S+)$", parts[-1], re.M):
    raise ValueError("PDF links disagree with source")
print(f"PASS {len(parts)} pages, {len(uris)} references, {internal} citation links, "
      "bookmarks, page labels, evidence footers and deterministic rebuild")
