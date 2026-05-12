import pytest
from pydantic import BaseModel

from backendkit import (
    BackendKit,
    CursorPage,
    CursorRequest,
    Endpoint,
    Page,
    PageRequest,
)

kit = BackendKit()

ITEMS = list(range(1, 101))  # 100 items


class ListRequest(PageRequest):
    pass


class ListResponse(Page[int]):
    pass


@kit.endpoint("/items", method="GET")
class ListItemsEndpoint(Endpoint[ListRequest, ListResponse]):
    async def handle(self, request: ListRequest) -> ListResponse:
        start = (request.page - 1) * request.page_size
        end = start + request.page_size
        return ListResponse.of(ITEMS[start:end], total=len(ITEMS), request=request)


class CursorListRequest(CursorRequest):
    pass


class CursorListResponse(CursorPage[int]):
    pass


@kit.endpoint("/items-cursor", method="GET")
class CursorItemsEndpoint(Endpoint[CursorListRequest, CursorListResponse]):
    async def handle(self, request: CursorListRequest) -> CursorListResponse:
        start = int(request.cursor) if request.cursor else 0
        end = start + request.limit
        page_items = ITEMS[start:end]
        next_cursor = str(end) if end < len(ITEMS) else None
        return CursorListResponse.of(page_items, next_cursor=next_cursor)


# --- Page tests ---

async def test_page_first_page():
    result = await ListItemsEndpoint.call(ListRequest(page=1, page_size=10))
    assert result.items == list(range(1, 11))
    assert result.total == 100
    assert result.page == 1
    assert result.page_size == 10
    assert result.pages == 10


async def test_page_second_page():
    result = await ListItemsEndpoint.call(ListRequest(page=2, page_size=10))
    assert result.items == list(range(11, 21))
    assert result.page == 2


async def test_page_last_page():
    result = await ListItemsEndpoint.call(ListRequest(page=10, page_size=10))
    assert result.items == list(range(91, 101))
    assert result.pages == 10


async def test_page_default_values():
    req = PageRequest()
    assert req.page == 1
    assert req.page_size == 20


async def test_page_of_empty_result():
    page = Page[int].of([], total=0, request=PageRequest())
    assert page.items == []
    assert page.total == 0
    assert page.pages == 0


async def test_page_partial_last_page():
    page = Page[int].of([1, 2, 3], total=23, request=PageRequest(page=2, page_size=20))
    assert page.pages == 2


async def test_page_size_validation():
    with pytest.raises(Exception):
        PageRequest(page_size=0)

    with pytest.raises(Exception):
        PageRequest(page_size=201)


# --- CursorPage tests ---

async def test_cursor_first_page():
    result = await CursorItemsEndpoint.call(CursorListRequest(limit=10))
    assert result.items == list(range(1, 11))
    assert result.next_cursor == "10"
    assert result.has_more is True


async def test_cursor_second_page():
    result = await CursorItemsEndpoint.call(CursorListRequest(cursor="10", limit=10))
    assert result.items == list(range(11, 21))
    assert result.next_cursor == "20"


async def test_cursor_last_page():
    result = await CursorItemsEndpoint.call(CursorListRequest(cursor="90", limit=10))
    assert result.items == list(range(91, 101))
    assert result.next_cursor is None
    assert result.has_more is False


async def test_cursor_of_no_next():
    page = CursorPage[int].of([1, 2, 3], next_cursor=None)
    assert page.has_more is False
    assert page.next_cursor is None


async def test_cursor_of_with_next():
    page = CursorPage[int].of([1, 2, 3], next_cursor="abc123")
    assert page.has_more is True
    assert page.next_cursor == "abc123"
