from asgiref.sync import iscoroutinefunction, markcoroutinefunction
from django.conf import settings
from django.http import HttpResponse


class CorsMiddleware:
    """Adds the CORS header (dashboard on :3000, API on :8080). Async-native: no thread hop per request."""
    async_capable, sync_capable = True, False

    def __init__(self, get_response):
        self.get_response = get_response
        if iscoroutinefunction(get_response):
            markcoroutinefunction(self)

    async def __call__(self, request):
        response = HttpResponse(status=204) if request.method == "OPTIONS" else await self.get_response(request)
        response["Access-Control-Allow-Origin"] = settings.CORS_ALLOW_ORIGIN
        if request.method == "OPTIONS":
            response["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
            response["Access-Control-Allow-Headers"] = "Content-Type"
        return response
