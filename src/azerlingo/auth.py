from azerlingo.error_text import text as errors


class APIKeyRequired(ValueError):
    pass


class APIError(Exception):
    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        code: str | None = None,
        request_id: str | None = None,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.request_id = request_id


class APIKeyRejected(APIError):
    pass


def validate_api_key(value: str | None) -> str:
    key = value.strip() if value is not None else ""
    if not key or not all("!" <= character <= "~" for character in key):
        raise APIKeyRequired(errors.KEY_REQUIRED)
    return key
