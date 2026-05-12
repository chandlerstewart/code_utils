class BackendKitError(Exception):
    pass


class EndpointConfigError(BackendKitError):
    pass


class EndpointCallError(BackendKitError):
    """Raised client-side when a remote/local call returns an error response."""

    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"Endpoint call failed [{status_code}]: {detail}")


class EndpointError(BackendKitError):
    """Raise from handle() to return a specific HTTP error to the caller."""

    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


class NotFoundError(EndpointError):
    def __init__(self, detail: str = "Not found") -> None:
        super().__init__(404, detail)


class BadRequestError(EndpointError):
    def __init__(self, detail: str = "Bad request") -> None:
        super().__init__(400, detail)


class UnauthorizedError(EndpointError):
    def __init__(self, detail: str = "Unauthorized") -> None:
        super().__init__(401, detail)


class ForbiddenError(EndpointError):
    def __init__(self, detail: str = "Forbidden") -> None:
        super().__init__(403, detail)


class ConflictError(EndpointError):
    def __init__(self, detail: str = "Conflict") -> None:
        super().__init__(409, detail)


class UnprocessableError(EndpointError):
    def __init__(self, detail: str = "Unprocessable entity") -> None:
        super().__init__(422, detail)


class TooManyRequestsError(EndpointError):
    def __init__(self, detail: str = "Too many requests") -> None:
        super().__init__(429, detail)
