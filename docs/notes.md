# SETUP

uv run ruff check src/

shortcuts

ss -ltn | grep :6335

Notes: production habits applied to ocr.py
Tooling

# UNDERSTAND LOGGING AND VLAUE ERRORS
ruff as dev dependency (uv add --dev ruff) + VSCode extension, format-on-save + auto-fix (source.fixAll.ruff, source.organizeImports.ruff)
Formatter/linter normalizes: import order (stdlib → third-party → local, blank line between groups), unused imports (auto-deleted), whitespace, trailing commas, quote style, line wrapping — never hand-format, let it run on save
ruff check src/ from terminal = full-project sweep (editor only checks open files)
Pyright/Pylance catches real type mismatches editor tools alone won't (e.g. reassigning a str-typed param to a Path)
Naming

ocr_document → ingest_pdf — function name should describe what it does, not one incidental step inside it
Docstrings should name actual outputs ("writes markdown, figures, and retrieval chunks"), not vague phrasing
_leading_underscore for functions only used inside the module (checked via grep across the project — only the true public entry point stays unprefixed)
Module name (ocr.py) can stay narrower than its contents if the package path (ingestion.ocr) already gives context — don't over-rename
Type hygiene

Never reassign a variable to a different type than its declared annotation — rename instead (path = Path(input_path), not input_path = Path(input_path))
Convert types once, at the boundary (str → Path right where external input enters), then trust the richer type everywhere downstream — don't re-declare "raw" types on internal functions that always receive the converted type
Logging — replaced verbose: bool + print() entirely

logger = logging.getLogger(__name__) — one per module, auto-named by module path
logging.basicConfig(level=..., format=...) — called once, only in main(), never inside library functions
%s/%d/%.1f placeholders (not f-strings) — lazy formatting, only builds the string if that level is enabled
Levels used, by purpose:
.debug() — fine detail, off by default
.info() — routine progress (saves, start/end, summary counts)
.warning() — unexpected but recoverable (image is None)
.exception() — inside except, auto-attaches traceback
Start/end markers with time.monotonic() (immune to clock changes) for timing slow operations
Summary log (counts) at the end of a batch-style function — scannable without opening output files
Don't log every branch — only rare/unexpected skips get logged; high-frequency, purely-routine continues stay silent (would flood output otherwise)
Exceptions

try/except only at real boundaries you don't control (network/API call — converter.convert) — not around internal logic you've already verified
except Exception: logger.exception(...); raise — log with context, then re-raise (bare raise = rethrow same exception, doesn't swallow it)
Catching-and-continuing (for batch resilience) belongs at the orchestration layer (pipeline.py, looping over files) — not inside the single-document function itself
Other Python fundamentals reinforced

Tuple unpacking in for x, y in ...: (document.iterate_items() yields (element, level)) — _ prefix for the deliberately-unused half
**kwargs for pass-through compatibility when overriding a method whose full signature you don't need to know
List/generator comprehensions with zip() to pair parallel lists (prose_blocks filtering by word count)
str.join() over manual += string concatenation in a loop
Ternary/conditional expressions (x if cond else y) for concise div-by-zero guards
Subclass + override (super().serialize(...)) as Docling's documented extension pattern — narrow overrides, fallback to parent for the default case

# CHUNK METADATA IN QDRANT (detecting tables in retrieved chunks)

indexer.py upserts each chunk with payload=chunk (whole enriched chunk dict) into rag-chunks; retrieve() uses with_payload=True, so every hit already carries it
Payload keys: content, context, vector_text, content_kinds, has_figure, figure_ids, picture_refs, meta
content_kinds is only ["text"] or ["text", "figure"] — it does NOT mark tables
Table marker: payload["meta"]["doc_items"][i]["label"] == "table" (labels seen: text, paragraph, list_item, picture, table, page_header, page_footer, caption, formula, footnote)
chunk has_table = any(i.get("label") == "table" for i in payload["meta"]["doc_items"])
Only says a table is in the chunk, not that it is the table the question asks about
Payload is a copy: changing chunking/labels needs a re-index (indexer main resets both collections)
Not checked: whether meta.doc_items also holds page number/file (needed for citations) — print one payload["meta"] to see
Tables inside PDFs are NOT in DuckDB — only Excel sheets are; PDF tables are answered from chunk text
Use in eval: for table_lookup questions with table_region evidence (KB path), report whether any retrieved chunk has a table item — separates "retrieval missed the table" from "model misread it"