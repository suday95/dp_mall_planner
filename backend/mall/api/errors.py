from django.http import JsonResponse


class ApiError(Exception):
    """Raised anywhere below the views; turned into `{"error": code, "message": ...}` by the @api decorator."""

    def __init__(self, status: int, code: str, message: str = "", **extra):
        super().__init__(message or code)
        self.status, self.code, self.message, self.extra = status, code, message or code, extra


def err(status: int, code: str, message: str = "", **extra) -> JsonResponse:
    return JsonResponse({"error": code, "message": message or code, **extra}, status=status)
