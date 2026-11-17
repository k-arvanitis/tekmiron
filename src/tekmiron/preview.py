"""A PDF copy of Word and PowerPoint originals, so the browser can draw their pages."""

import logging
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)

OFFICE_EXTENSIONS = {".doc", ".docx", ".ppt", ".pptx"}


def preview_path(original: Path) -> Path:
    return original.with_name(original.stem + ".preview.pdf")


def make_preview(original: Path) -> None:
    """Render original to <name>.preview.pdf with LibreOffice; a failure is logged, never raised."""
    if original.suffix.lower() not in OFFICE_EXTENSIONS:
        return
    try:
        subprocess.run(
            [
                "soffice",
                "-env:UserInstallation=file:///tmp/libreoffice-profile",  # own profile: no clash with a running LibreOffice
                "--headless",
                "--convert-to",
                "pdf",
                "--outdir",
                str(original.parent),
                str(original),
            ],
            check=True,
            timeout=180,
            capture_output=True,
        )
        original.with_suffix(".pdf").rename(preview_path(original))
    except Exception:
        logger.exception("Could not make a preview of %s", original.name)
