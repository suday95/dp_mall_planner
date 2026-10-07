"""Thin HTTP layer: method check, JSON parse, call service, JSON out. No business logic here."""
import functools
import json
import logging

from django.core.exceptions import RequestDataTooBig
from django.http import JsonResponse

from mall import service
from mall.api.errors import ApiError, err
from mall.api.validation import query_int

log = logging.getLogger(__name__)


def api(*methods):
    def wrap(view):
        @functools.wraps(view)
        async def inner(request, *args, **kwargs):
            if request.method not in methods:
                return err(405, "method_not_allowed", f"use {', '.join(methods)}")
            try:
                return JsonResponse(await view(request, *args, **kwargs), safe=False)
            except ApiError as e:
                return err(e.status, e.code, e.message, **e.extra)
            except RequestDataTooBig:
                return err(413, "payload_too_large", "request body too large")
            except Exception:
                log.exception("unhandled error in %s", view.__name__)
                return err(500, "internal_error", "unexpected server error")
        return inner
    return wrap


def body_json(request):
    try:
        return json.loads(request.body)
    except (ValueError, UnicodeDecodeError):
        raise ApiError(400, "invalid_json", "body is not valid JSON") from None


@api("GET")
async def health(request):
    return await service.health()


@api("POST")
async def day_load(request):
    return await service.load_day(body_json(request))


@api("POST")
async def day_events(request):
    return await service.process_event(body_json(request))


@api("GET")
async def days(request):
    return await service.list_days()


@api("GET")
async def day_summary(request, day_id):
    return await service.get_summary(day_id)


@api("GET")
async def day_ledger(request, day_id):
    q = request.GET
    tail = query_int(q, "tail", None, 1, 1000)
    return await service.get_events(day_id, query_int(q, "after_seq", 0, 0, 10**9),
                                    query_int(q, "limit", 100_000, 1, 100_000), tail)


@api("GET")
async def day_series(request, day_id):
    return await service.get_series(day_id)


def not_found(request, exception=None):
    return err(404, "not_found", "no such route")


def server_error(request):
    return err(500, "internal_error", "unexpected server error")
