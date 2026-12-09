"""URL configuration for the vueda.info app."""

__all__ = (
    "info_patterns",
    "urlpatterns",
)

from django.conf import settings
from django.urls import include
from django.urls import path

from vueda.core.installed_apps import is_installed
from vueda.info.views import server_info_view


info_patterns = [
    path("", include("vueda.info.routers")),
    path("server_info/", server_info_view),
]

urlpatterns = [
    path("vueda.info/", include(info_patterns)),
]

if settings.DEBUG:
    from vueda.info.views import InfoOverviewView

    urlpatterns += [
        path("vueda.info/overview/", InfoOverviewView.as_view(), name="info-overview"),
    ]

    if is_installed("drf_spectacular"):
        from drf_spectacular.views import SpectacularAPIView

        urlpatterns += [
            path("vueda.info/schema/", SpectacularAPIView.as_view(), name="info-schema"),
        ]
