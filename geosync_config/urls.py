"""Root URL configuration for GeoSync (Intelligent Geospatial Data Harmonization System)."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

admin.site.site_header = 'GeoSync Administration Console'
admin.site.site_title = 'GeoSync Admin | SIH26013'
admin.site.index_title = 'Geospatial Data Harmonization & Registry Management'

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('dashboard.urls')),
    path('accounts/', include('accounts.urls')),
    path('datasets/', include('datasets.urls')),
    path('parcels/', include('landrecords.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
