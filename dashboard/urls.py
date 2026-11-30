"""URL routing for landing page, operational dashboard, and analytics reports."""

from django.urls import path
from . import views

app_name = 'dashboard'

urlpatterns = [
    path('', views.home_view, name='home'),
    path('dashboard/', views.dashboard_index, name='index'),
    path('reports/', views.reports_analytics, name='reports'),
    path('reports/download/', views.download_processing_report, name='download_report'),
]
