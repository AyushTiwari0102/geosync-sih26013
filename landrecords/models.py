"""Models for consolidated urban land parcel records and detected data conflicts."""

from django.contrib.auth.models import User
from django.db import models

from datasets.models import Dataset, HarmonizationJob


class LandParcel(models.Model):
    """Represents a standardized, consolidated urban land parcel demonstration record."""

    LAND_USE_CHOICES = [
        ('Residential', 'Residential'),
        ('Commercial', 'Commercial'),
        ('Industrial', 'Industrial'),
        ('Agricultural', 'Agricultural'),
        ('Mixed Use', 'Mixed Use'),
        ('Public Utility', 'Public Utility'),
        ('Institutional', 'Institutional'),
        ('Unknown', 'Unknown'),
    ]

    VERIFICATION_STATUS_CHOICES = [
        ('Harmonized', 'Harmonized'),
        ('Pending Review', 'Pending Review'),
        ('Conflict Flagged', 'Conflict Flagged'),
        ('Manually Verified', 'Manually Verified'),
    ]

    parcel_id = models.CharField(max_length=64, db_index=True)
    survey_number = models.CharField(max_length=64, blank=True)
    land_area_sqm = models.FloatField(null=True, blank=True)
    land_use_type = models.CharField(max_length=50, choices=LAND_USE_CHOICES, default='Unknown')
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    geojson_geometry = models.JSONField(null=True, blank=True)
    ward_or_zone = models.CharField(max_length=100, blank=True)
    owner_reference = models.CharField(
        max_length=120,
        blank=True,
        help_text='Synthetic demonstration reference ID only (not an official legal title).',
    )
    source_dataset = models.ForeignKey(
        Dataset,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='parcels',
    )
    harmonization_job = models.ForeignKey(
        HarmonizationJob,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='consolidated_parcels',
    )
    verification_status = models.CharField(
        max_length=30,
        choices=VERIFICATION_STATUS_CHOICES,
        default='Pending Review',
    )
    is_consolidated = models.BooleanField(default=True)
    is_sample_data = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['parcel_id', '-updated_at']
        verbose_name = 'Land Parcel'
        verbose_name_plural = 'Land Parcels'

    def __str__(self):
        return f"{self.parcel_id} ({self.land_use_type} - {self.verification_status})"

    @property
    def has_valid_coordinates(self):
        if self.latitude is None or self.longitude is None:
            return False
        return -90.0 <= self.latitude <= 90.0 and -180.0 <= self.longitude <= 180.0 and not (
            self.latitude == 0.0 and self.longitude == 0.0
        )


class DataConflict(models.Model):
    """Represents a data inconsistency, duplicate, missing field, or spatial anomaly."""

    CONFLICT_TYPE_CHOICES = [
        ('DUPLICATE_ID', 'Duplicate Parcel ID'),
        ('MISSING_VALUE', 'Missing Required Field'),
        ('INVALID_COORDINATE', 'Invalid Geographic Coordinate'),
        ('AREA_MISMATCH', 'Inconsistent Land Area'),
        ('SOURCE_CONFLICT', 'Conflicting Multi-Source Record'),
        ('MISSING_BOUNDARY', 'Missing Geographic Boundary'),
    ]

    SEVERITY_CHOICES = [
        ('LOW', 'Low'),
        ('MEDIUM', 'Medium'),
        ('HIGH', 'High'),
        ('CRITICAL', 'Critical'),
    ]

    STATUS_CHOICES = [
        ('OPEN', 'Open'),
        ('UNDER_REVIEW', 'Under Review'),
        ('RESOLVED', 'Resolved'),
        ('DISMISSED', 'Dismissed'),
    ]

    parcel = models.ForeignKey(
        LandParcel,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='conflicts',
    )
    harmonization_job = models.ForeignKey(
        HarmonizationJob,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='conflicts',
    )
    dataset = models.ForeignKey(
        Dataset,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='conflicts',
    )
    parcel_identifier = models.CharField(max_length=64, db_index=True)
    conflict_type = models.CharField(max_length=30, choices=CONFLICT_TYPE_CHOICES)
    severity = models.CharField(max_length=15, choices=SEVERITY_CHOICES, default='MEDIUM')
    description = models.TextField()
    source_values_json = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='OPEN')
    resolution_notes = models.TextField(blank=True)
    resolved_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='resolved_conflicts',
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Data Conflict'
        verbose_name_plural = 'Data Conflicts'

    def __str__(self):
        return f"{self.parcel_identifier} - {self.get_conflict_type_display()} ({self.status})"
