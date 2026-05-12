from math import ceil
from typing import Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PageRequest(BaseModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=200)


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int

    @classmethod
    def of(cls, items: list[T], total: int, request: PageRequest) -> "Page[T]":
        return cls(
            items=items,
            total=total,
            page=request.page,
            page_size=request.page_size,
            pages=ceil(total / request.page_size) if total > 0 else 0,
        )


class CursorRequest(BaseModel):
    cursor: str | None = None
    limit: int = Field(default=20, ge=1, le=200)


class CursorPage(BaseModel, Generic[T]):
    items: list[T]
    next_cursor: str | None
    has_more: bool

    @classmethod
    def of(cls, items: list[T], next_cursor: str | None) -> "CursorPage[T]":
        return cls(
            items=items,
            next_cursor=next_cursor,
            has_more=next_cursor is not None,
        )
