from rest_framework.response import Response
from rest_framework.views import exception_handler


class TripError(Exception):
    """A problem the user should be told about."""

    status = 400

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


class ServiceError(TripError):
    """An outside service failed or is not set up."""

    status = 502


class RateLimited(ServiceError):
    def __init__(self, service, seconds):
        super().__init__("rate_limited", f"{service} is busy. Try again shortly.")
        self.seconds = seconds


class TripNotFound(TripError):
    status = 404

    def __init__(self):
        super().__init__("trip_not_found", "This trip has expired. Please plan it again.")


def api_exception_handler(exc, context):
    if isinstance(exc, TripError):
        body = {"error": {"code": exc.code, "message": exc.message}}
        return Response(body, status=exc.status)

    response = exception_handler(exc, context)
    if response is None:
        return None
    if response.status_code == 400:
        error = {
            "code": "invalid_input",
            "message": "Please check the highlighted fields.",
            "fields": response.data,
        }
    else:
        message = response.data.get("detail", "Request failed.")
        error = {"code": getattr(exc, "default_code", "error"), "message": str(message)}
    response.data = {"error": error}
    return response
