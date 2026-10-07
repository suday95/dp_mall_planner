from asgiref.sync import iscoroutinefunction, markcoroutinefunction
from django.conf import settings
from django.http import HttpResponse


class CorsMiddleware:
    """Adds CORS + `Connection: close` headers. Async-native: no thread hop per request."""
    async_capable, sync_capable = True, False

    def __init__(self, get_response):
        self.get_response = get_response
        if iscoroutinefunction(get_response):
            markcoroutinefunction(self)

    async def __call__(self, request):
        response = HttpResponse(status=204) if request.method == "OPTIONS" else await self.get_response(request)
        response["Access-Control-Allow-Origin"] = settings.CORS_ALLOW_ORIGIN
        # The harness opens a new TCP connection per event. Closing from the server side puts TIME_WAIT on the
        # server, not on the harness, so the harness never runs out of ephemeral ports at max rate.
        response["Connection"] = "close"
        if request.method == "OPTIONS":
            response["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
            response["Access-Control-Allow-Headers"] = "Content-Type"
        return response
