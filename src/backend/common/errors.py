from rest_framework import exceptions
from rest_framework_simplejwt.exceptions import InvalidToken


class ApiError(exceptions.APIException):
    """Raise from any app: ApiError("LIMIT_REACHED", "You already have 2 books.", 409)."""

    def __init__(self, code, message, status=400):
        self.code, self.message, self.status_code = code, message, status
        super().__init__(message)


def exception_handler(exc, context):
    from rest_framework.views import exception_handler as drf_handler

    response = drf_handler(exc, context)
    if response is None:
        return None
    fields = {}
    if isinstance(exc, ApiError):
        code, message = exc.code, exc.message
    elif isinstance(exc, exceptions.ValidationError):
        code, message, fields = "VALIDATION_ERROR", "Check the highlighted fields.", response.data
    else:
        if isinstance(exc, InvalidToken):
            code = "TOKEN_EXPIRED"
        else:
            code = {401: "INVALID_CREDENTIALS", 403: "FORBIDDEN", 404: "NOT_FOUND"}.get(
                response.status_code, "ERROR"
            )
        message = str(getattr(exc, "detail", "Request failed."))
    response.data = {"code": code, "message": message, "fields": fields}
    return response
