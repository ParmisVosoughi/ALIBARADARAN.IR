from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

from webui.views import robots_txt, sitemap_xml

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("api.urls")),
    path("robots.txt", robots_txt, name="robots_txt"),
    path("sitemap.xml", sitemap_xml, name="sitemap_xml"),
    path("conference/", include("conference.urls")),
    path("", include("webui.urls")),
    path("favicon.ico", RedirectView.as_view(url="/static/favicon.ico", permanent=False)),
]

handler400 = "webui.views.error_400"
handler403 = "webui.views.error_403"
handler404 = "webui.views.error_404"
handler500 = "webui.views.error_500"
