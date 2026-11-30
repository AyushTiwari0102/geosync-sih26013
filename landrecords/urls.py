"""URL patterns for land parcels, conflict resolution, and interactive GIS map."""

from django.urls import path
from . import views

app_name = 'landrecords'

urlpatterns = [
    path('', views.parcel_list, name='list'),
    path('create/', views.parcel_create, name='create'),
    path('<int:pk>/', views.parcel_detail, name='detail'),
    path('<int:pk>/edit/', views.parcel_update, name='edit'),
    path('<int:pk>/delete/', views.parcel_delete, name='delete'),
    path('conflicts/', views.conflict_list, name='conflicts'),
    path('conflicts/<int:pk>/resolve/', views.conflict_resolve, name='conflict_resolve'),
    path('map/', views.gis_map_view, name='map'),
    path('api/geojson/', views.parcel_geojson_api, name='geojson_api'),
]
