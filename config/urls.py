from api import views
from django.conf import settings
from django.http import HttpRequest, JsonResponse
from django.urls import path


def health_check(request: HttpRequest) -> JsonResponse:
    return JsonResponse({"service": settings.SERVICE})


urlpatterns = [
    path("health/", health_check),
    path("sites/<uuid:site>/evaluate/", views.optimize_dispatch),
]
