import logging
import os
from pathlib import Path

import dotenv
import pandas as pd
from openai import APIError, OpenAI
from pydantic import ValidationError

from ai_learning_project.config import (
    EXCEL_CLEANUP_MODEL,
    OPENROUTER_BASE_URL,
    OPENROUTER_MAX_RETRIES,
    OPENROUTER_TIMEOUT,
    PROCESSED_DIR,
)
from ai_learning_project.ingestion.schemas import ExcelSheetMetadata
from ai_learning_project.prompts import EXCEL_CLEANUP_PROMPT

logger = logging.getLogger(__name__)


def serialize_rows(raw: pd.DataFrame, limit: int = 20) -> str:
    lines = []
    for i, row in raw.head(limit).iterrows():
        values = ", ".join("" if pd.isna(v) else str(v) for v in row)
        lines.append(f"Row {i}: {values}")

    text = "\n".join(lines)
    return text


def read_csv_with_fallback(csv_path: Path) -> pd.DataFrame:
    for encoding in ("utf-8", "latin-1", "cp1252"):
        try:
            return pd.read_csv(csv_path, header=None, encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Could not decode {csv_path} with utf-8/latin-1/cp1252")


dotenv.load_dotenv()

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")

if not OPENROUTER_API_KEY:
    raise OSError("OPENAI_API_KEY is not set. Add it to .env")

client = OpenAI(
    base_url=OPENROUTER_BASE_URL,
    api_key=OPENROUTER_API_KEY,
    max_retries=OPENROUTER_MAX_RETRIES,
    timeout=OPENROUTER_TIMEOUT,
)


def _sheet_metadata(prompt: str, sheet_name: str, file_stem: str) -> ExcelSheetMetadata:
    # The cleanup model sometimes answers with an empty object: ask once more.
    for attempt in (1, 2):
        try:
            completion = client.chat.completions.create(
                model=EXCEL_CLEANUP_MODEL,
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
            )
        except APIError:
            logger.exception(
                "Excel cleanup failed for sheet %s of file %s", sheet_name, file_stem
            )
            raise
        answer = completion.choices[0].message.content
        try:
            return ExcelSheetMetadata.model_validate_json(answer)
        except ValidationError:
            logger.exception(
                "Invalid metadata JSON for sheet %s of file %s (attempt %d): %r",
                sheet_name,
                file_stem,
                attempt,
                answer,
            )
            if attempt == 2:
                raise


def read_sheets(path: Path) -> dict[str, pd.DataFrame]:
    """Every sheet exactly as in the file, no header row; a CSV is one sheet named after the file."""
    if path.suffix.lower() == ".csv":
        return {path.stem: read_csv_with_fallback(path)}
    return pd.read_excel(path, sheet_name=None, header=None)


def ingest_excel(excel_path: str | Path, output_dir: Path = PROCESSED_DIR) -> Path:
    excel_path = Path(excel_path)
    raw_by_sheet = read_sheets(excel_path)

    document_dir = output_dir / excel_path.stem
    document_dir.mkdir(parents=True, exist_ok=True)

    for sheet_name, raw in raw_by_sheet.items():
        sheet_dir = document_dir / sheet_name
        sheet_dir.mkdir(parents=True, exist_ok=True)

        serialized_rows = serialize_rows(raw)
        prompt = EXCEL_CLEANUP_PROMPT.format(
            source_file=excel_path,
            sheet_name=sheet_name,
            serialized_rows=serialized_rows,
        )
        metadata = _sheet_metadata(prompt, sheet_name, excel_path.stem)

        header_row_indices = sorted(
            metadata.header_rows
            + ([metadata.units_row] if metadata.units_row is not None else [])
        )
        columns = []
        for col_idx in range(raw.shape[1]):
            parts = [
                str(raw.iat[row_idx, col_idx])
                for row_idx in header_row_indices
                if pd.notna(raw.iat[row_idx, col_idx])
            ]
            columns.append(" ".join(parts).strip())

        cleaned = raw.iloc[metadata.data_start_row:].reset_index(drop=True)
        cleaned.columns = columns
        cleaned.to_csv(sheet_dir / "cleaned.csv", index=False)

        (sheet_dir / "metadata.json").write_text(metadata.model_dump_json(indent=2))

        logger.info("Cleaned sheet %s of file %s saved",
                    sheet_dir, excel_path.stem)

    return document_dir
