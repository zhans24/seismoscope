"""Application errors carry a stable code; the interface translates it."""
class AppError(Exception):
    status_code = 500
    code = "internal_error"

    def __init__(self, message: str = "", *, code: str | None = None) -> None:
        super().__init__(message or self.__class__.__name__)
        if code:
            self.code = code


class InvalidRequest(AppError):
    status_code = 422
    code = "invalid_request"


class NotFound(AppError):
    status_code = 404
    code = "not_found"


class UpstreamUnavailable(AppError):
    """An external data provider failed or timed out."""

    status_code = 502
    code = "upstream_unavailable"
