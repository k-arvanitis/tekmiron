from pydantic import BaseModel


class FigureMetadata(BaseModel):
    figure_id: str
    picture_ref: str
    document: str
    page: int | None
    image_path: str
    caption: str | None
    description: str | None
