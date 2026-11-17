"""One-off: make the PDF preview of every kept Word/PowerPoint original that has none.

Run: uv run --env-file .env python scripts/make_previews.py
Reads the originals under data/uploads and writes <name>.preview.pdf next to each; safe to run twice.
Needs LibreOffice (soffice) on the PATH.
"""

from tekmiron.config import UPLOADS_DIR
from tekmiron.preview import OFFICE_EXTENSIONS, make_preview, preview_path

for original in sorted(UPLOADS_DIR.glob("*/*")):
    if original.suffix.lower() not in OFFICE_EXTENSIONS or preview_path(original).exists():
        continue
    make_preview(original)
    print(preview_path(original).relative_to(UPLOADS_DIR), "ok" if preview_path(original).exists() else "FAILED")
