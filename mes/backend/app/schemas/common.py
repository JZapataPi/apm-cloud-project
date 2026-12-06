# No `from __future__ import annotations` here: FastAPI must evaluate the
# PageParams.__init__ annotations at runtime (classes have no __globals__).
from decimal import Decimal
from typing import Annotated, Any, Generic, TypeVar

from fastapi import Query
from pydantic import BaseModel, BeforeValidator

T = TypeVar("T")


def _to_float(value: Any) -> Any:
    # NUMERIC columns come back as Decimal; expose them as JSON numbers.
    if isinstance(value, Decimal):
        return float(value)
    return value


Num = Annotated[float, BeforeValidator(_to_float)]
NumOpt = Annotated[float | None, BeforeValidator(_to_float)]


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class Message(BaseModel):
    detail: str


class PageParams:
    """Pagination query params shared by every list endpoint."""

    def __init__(
        self,
        page: Annotated[int, Query(ge=1, description="Página (desde 1)")] = 1,
        page_size: Annotated[
            int, Query(ge=1, le=100, description="Tamaño de página (1 a 100)")
        ] = 20,
    ) -> None:
        self.page = page
        self.page_size = page_size

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


def like_pattern(q: str) -> str:
    """ILIKE pattern for a user search term; % and _ are matched literally (escape '\\')."""
    escaped = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"
