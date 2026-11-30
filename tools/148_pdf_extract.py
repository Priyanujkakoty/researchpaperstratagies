"""Extract text from the four attached SSRN PDFs into plain .txt files."""
import re
import sys
from pathlib import Path

from pypdf import PdfReader

OUT = Path("papers")
OUT.mkdir(exist_ok=True)

FILES = [
    "ssrn-4879527.pdf",
    "ssrn-4824172.pdf",
    "ssrn-4631351.pdf",
    "ssrn-4729284.pdf",
]

SRC = Path(r"C:\Users\Administrator\Downloads")

for name in FILES:
    path = SRC / name
    if not path.exists():
        print(f"MISSING {path}")
        continue
    reader = PdfReader(str(path))
    pages = []
    for i, page in enumerate(reader.pages):
        try:
            pages.append(page.extract_text() or "")
        except Exception as exc:  # noqa: BLE001 - report and continue
            pages.append(f"\n[[page {i+1} extract failed: {exc}]]\n")
    text = "\n\n".join(pages)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    dest = OUT / (path.stem + ".txt")
    dest.write_text(text, encoding="utf-8")
    print(f"{name}: {len(reader.pages)} pages, {len(text):,} chars -> {dest}")
