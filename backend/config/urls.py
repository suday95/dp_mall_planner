from django.urls import include, path

urlpatterns = [path("", include("mall.api.urls"))]
handler404 = "mall.api.views.not_found"
handler500 = "mall.api.views.server_error"
