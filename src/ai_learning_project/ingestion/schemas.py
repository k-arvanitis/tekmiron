from pydantic import BaseModel


class FigureMetadata(BaseModel):
    figure_id: str
    picture_ref: str
    document: str
    page: int | None
    image_path: str
    caption: str | None
    description: str | None


class ExcelSheetMetadata(BaseModel):
    metadata_rows: list[int]
    header_rows: list[int]
    units_row: int | None
    data_start_row: int
    notes: list[str]
    table_description: str
