"""URL routes for dataset upload, validation, preview, harmonization, and exports."""

from django.urls import path
from . import views

app_name = 'datasets'

urlpatterns = [
    path('', views.dataset_list, name='list'),
    path('upload/', views.dataset_upload, name='upload'),
    path('<int:pk>/preview/', views.dataset_preview, name='preview'),
    path('<int:pk>/delete/', views.dataset_delete, name='delete'),
    path('harmonize/', views.harmonize_workspace, name='harmonize'),
    path('export/csv/', views.export_harmonized_csv, name='export_csv'),
    path('export/geojson/', views.export_harmonized_geojson, name='export_geojson'),
]
