from django.urls import re_path

from mall.api import views

urlpatterns = [
    re_path(r"^api/v1/health$", views.health),
    re_path(r"^api/v1/day/load$", views.day_load),
    re_path(r"^api/v1/day/events$", views.day_events),
    re_path(r"^api/v1/days$", views.days),
    re_path(r"^api/v1/day/(?P<day_id>.+)/summary$", views.day_summary),
    re_path(r"^api/v1/day/(?P<day_id>.+)/events$", views.day_ledger),
    re_path(r"^api/v1/day/(?P<day_id>.+)/series$", views.day_series),
]
