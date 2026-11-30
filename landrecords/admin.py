"""Django Admin configuration for LandParcel and DataConflict."""

from django.contrib import admin
from .models import DataConflict, LandParcel


@admin.register(LandParcel)
class LandParcelAdmin(admin.ModelAdmin):
    list_display = (
        'parcel_id', 'survey_number', 'land_area_sqm', 'land_use_type',
        'ward_or_zone', 'source_dataset', 'verification_status', 'updated_at',
    )
    list_filter = ('land_use_type', 'verification_status', 'is_sample_data', 'source_dataset')
    search_fields = ('parcel_id', 'survey_number', 'ward_or_zone', 'owner_reference')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(DataConflict)
class DataConflictAdmin(admin.ModelAdmin):
    list_display = (
        'parcel_identifier', 'conflict_type', 'severity', 'status',
        'dataset', 'resolved_by', 'created_at',
    )
    list_filter = ('conflict_type', 'severity', 'status')
    search_fields = ('parcel_identifier', 'description', 'resolution_notes')
    readonly_fields = ('created_at', 'resolved_at')
