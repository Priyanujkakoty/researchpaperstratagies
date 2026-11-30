"""Extract every PDF in the research folder into papers/*.txt."""
import re
from pathlib import Path

from pypdf import PdfReader

SRC = Path(r"C:\Users\Administrator\Desktop\researchpapers")
OUT = Path("papers")
OUT.mkdir(exist_ok=True)

for path in sorted(SRC.glob("*.pdf")):
    dest = OUT / (path.stem.replace(" ", "_") + ".txt")
    if dest.exists() and dest.stat().st_size > 1000:
        print(f"skip {path.name} (already extracted)")
        continue
    try:
        reader = PdfReader(str(path))
    except Exception as exc:  # noqa: BLE001
        print(f"OPEN FAILED {path.name}: {exc}")
        continue
    pages = []
    for i, page in enumerate(reader.pages):
        try:
            pages.append(page.extract_text() or "")
        except Exception as exc:  # noqa: BLE001
            pages.append(f"\n[[page {i+1} extract failed: {exc}]]\n")
    text = "\n\n".join(pages)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    dest.write_text(text, encoding="utf-8")
    print(f"{path.name}: {len(reader.pages)} pages, {len(text):,} chars -> {dest.name}")
