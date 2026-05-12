from pydantic import BaseModel

from backendkit import BackendKit, Endpoint, NotFoundError

kit = BackendKit()


# --- GET with single path param only ---

class GetUserRequest(BaseModel):
    user_id: int


class GetUserResponse(BaseModel):
    user_id: int


@kit.endpoint("/users/{user_id}", method="GET")
class GetUserEndpoint(Endpoint[GetUserRequest, GetUserResponse]):
    async def handle(self, request: GetUserRequest) -> GetUserResponse:
        if request.user_id == 0:
            raise NotFoundError("User not found")
        return GetUserResponse(user_id=request.user_id)


# --- GET with path param + query param ---

class SearchRequest(BaseModel):
    user_id: int
    include_deleted: bool = False


class SearchResponse(BaseModel):
    user_id: int
    include_deleted: bool


@kit.endpoint("/users/{user_id}/search", method="GET")
class SearchEndpoint(Endpoint[SearchRequest, SearchResponse]):
    async def handle(self, request: SearchRequest) -> SearchResponse:
        return SearchResponse(
            user_id=request.user_id,
            include_deleted=request.include_deleted,
        )


# --- POST with path param + body fields ---

class CreatePostRequest(BaseModel):
    user_id: int
    title: str


class CreatePostResponse(BaseModel):
    user_id: int
    title: str


@kit.endpoint("/users/{user_id}/posts", method="POST")
class CreatePostEndpoint(Endpoint[CreatePostRequest, CreatePostResponse]):
    async def handle(self, request: CreatePostRequest) -> CreatePostResponse:
        return CreatePostResponse(user_id=request.user_id, title=request.title)


# --- Nested path params ---

class NestedRequest(BaseModel):
    user_id: int
    post_id: int


class NestedResponse(BaseModel):
    user_id: int
    post_id: int


@kit.endpoint("/users/{user_id}/posts/{post_id}", method="GET")
class NestedEndpoint(Endpoint[NestedRequest, NestedResponse]):
    async def handle(self, request: NestedRequest) -> NestedResponse:
        return NestedResponse(user_id=request.user_id, post_id=request.post_id)


# --- Tests ---

async def test_get_path_param_basic():
    result = await GetUserEndpoint.call(GetUserRequest(user_id=42))
    assert result.user_id == 42


async def test_get_path_param_url_interpolated():
    result = await GetUserEndpoint.call(GetUserRequest(user_id=99))
    assert result.user_id == 99


async def test_get_path_param_with_error():
    from backendkit import EndpointCallError
    import pytest

    with pytest.raises(EndpointCallError) as exc_info:
        await GetUserEndpoint.call(GetUserRequest(user_id=0))
    assert exc_info.value.status_code == 404


async def test_get_path_param_and_query_param_defaults():
    result = await SearchEndpoint.call(SearchRequest(user_id=7))
    assert result.user_id == 7
    assert result.include_deleted is False


async def test_get_path_param_and_query_param_explicit():
    result = await SearchEndpoint.call(SearchRequest(user_id=7, include_deleted=True))
    assert result.user_id == 7
    assert result.include_deleted is True


async def test_post_path_param_and_body():
    result = await CreatePostEndpoint.call(CreatePostRequest(user_id=1, title="Hello"))
    assert result.user_id == 1
    assert result.title == "Hello"


async def test_nested_path_params():
    result = await NestedEndpoint.call(NestedRequest(user_id=5, post_id=10))
    assert result.user_id == 5
    assert result.post_id == 10
