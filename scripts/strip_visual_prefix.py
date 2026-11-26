"""One-off: remove the "Visual description:" label and meta phrasing from processed artifacts.

The picture serializer used to write "Visual description: This is a bar chart ..." into
document.json / markdown.md / chunks / figures.jsonl. The serializer and VLM prompt are fixed
(src/tekmiron/ingestion/ocr.py, src/tekmiron/prompts.py); this script rewrites the already
processed files so no re-ingestion (docling/VLM/enrichment) is needed. Afterwards re-run:

    uv run --env-file .env python -m tekmiron.ingestion.indexer data/processed

to re-embed the changed chunks (point IDs are deterministic, upsert overwrites in place).

Run: uv run python scripts/strip_visual_prefix.py            # dry run, prints counts
     uv run python scripts/strip_visual_prefix.py --apply    # rewrites the files
Safe to re-run. Rewrites only data/processed (the backup folder is left alone).
"""

import argparse
import re
from pathlib import Path

PROCESSED = Path(__file__).resolve().parents[1] / "data" / "processed"

FILES = ["document.json", "markdown.md", "raw_chunks.jsonl", "enriched_chunks.jsonl", "figures/figures.jsonl"]

# "Visual description: This is a bar chart ..." / "...: The image displays a donut chart ..."
# -> "A bar chart ..." / "A donut chart ..." (article kept, capitalized).
META = r"(?:this is|this (?:figure|image|picture) (?:displays|shows|depicts)|the (?:image|figure|picture) (?:shows|displays|depicts))"
COMBINED = re.compile(rf"(?i)visual description: {META} (a|an|the) ")
PREFIX = re.compile(r"(?i)visual description: ")
# figures.jsonl stores the raw VLM text in the "description" field, and document.json in the
# picture's "description"/"text" fields, without the label. Only strings starting with meta
# phrasing are touched; no real prose in the corpus starts that way (checked 2026-11-24).
LEADING = re.compile(rf'(?i)("(?:description|text)":\s*"){META} (a|an|the) ')


def clean(text: str) -> tuple[str, int]:
    n = 0
    text, k = COMBINED.subn(lambda m: m.group(1).capitalize() + " ", text)
    n += k
    text, k = PREFIX.subn("", text)
    n += k
    text, k = LEADING.subn(lambda m: m.group(1) + m.group(2).capitalize() + " ", text)
    n += k
    return text, n


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="rewrite the files (default: dry run)")
    args = parser.parse_args()

    total = 0
    for doc_dir in sorted(p for p in PROCESSED.iterdir() if p.is_dir()):
        for rel in FILES:
            path = doc_dir / rel
            if not path.is_file():
                continue
            original = path.read_text(encoding="utf-8")
            cleaned, n = clean(original)
            if not n:
                continue
            total += n
            print(f"{path.relative_to(PROCESSED)}: {n} replacement(s)")
            if args.apply:
                path.write_text(cleaned, encoding="utf-8")
    print(f"{'applied' if args.apply else 'dry run'}: {total} replacement(s) in total")


if __name__ == "__main__":
    main()
