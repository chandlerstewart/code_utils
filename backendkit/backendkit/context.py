from starlette.requests import Request


class RequestContext:
    """Populated by the framework before handle() is called. Do not instantiate directly."""

    def __init__(self, raw: Request) -> None:
        self.raw = raw
        self.headers = raw.headers        # case-insensitive Headers
        self.method = raw.method
        self.url = raw.url
        self.query_params = raw.query_params
        self.path_params = raw.path_params
