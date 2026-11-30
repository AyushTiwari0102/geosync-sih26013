"""Django Admin configuration for Dataset, HarmonizationJob, and ProcessingLog."""

from django.contrib import admin
from .models import Dataset, HarmonizationJob, ProcessingLog


@admin.register(Dataset)
class DatasetAdmin(admin.ModelAdmin):
    list_display = ('name', 'source_name', 'source_type', 'status', 'record_count', 'uploaded_by', 'uploaded_at')
    list_filter = ('source_type', 'status', 'source_name')
    search_fields = ('name', 'source_name', 'description')
    readonly_fields = ('uploaded_at', 'column_mapping_json')


@admin.register(HarmonizationJob)
class HarmonizationJobAdmin(admin.ModelAdmin):
    list_display = (
        'job_code', 'status', 'total_original_records', 'valid_records',
        'duplicate_records', 'conflicting_records', 'consolidated_records', 'started_at',
    )
    list_filter = ('status', 'started_at')
    search_fields = ('job_code', 'summary_notes')
    readonly_fields = ('started_at', 'completed_at')


@admin.register(ProcessingLog)
class ProcessingLogAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'level', 'step_name', 'job', 'dataset', 'message')
    list_filter = ('level', 'step_name')
    search_fields = ('step_name', 'message')
    readonly_fields = ('created_at',)
