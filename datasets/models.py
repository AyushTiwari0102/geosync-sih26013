"""Models for dataset ingestion, harmonization jobs, and processing audit logs."""

from django.contrib.auth.models import User
from django.db import models


class Dataset(models.Model):
    """Represents an uploaded CSV or GeoJSON geospatial land-record source."""

    SOURCE_TYPE_CHOICES = [
        ('CSV', 'CSV Tabular Dataset'),
        ('GEOJSON', 'GeoJSON Spatial Dataset'),
    ]

    STATUS_CHOICES = [
        ('UPLOADED', 'Uploaded'),
        ('VALIDATED', 'Validated'),
        ('PROCESSING', 'Processing'),
        ('HARMONIZED', 'Harmonized'),
        ('FAILED', 'Failed'),
    ]

    name = models.CharField(max_length=150)
    source_name = models.CharField(
        max_length=150,
        help_text='Originating department or dataset provider (e.g., Municipal Survey, Revenue Cadastre)',
    )
    source_type = models.CharField(max_length=20, choices=SOURCE_TYPE_CHOICES)
    file = models.FileField(upload_to='datasets/')
    description = models.TextField(blank=True)
    uploaded_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='uploaded_datasets')
    uploaded_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='UPLOADED')
    record_count = models.PositiveIntegerField(default=0)
    column_mapping_json = models.JSONField(default=dict, blank=True)
    validation_notes = models.TextField(blank=True)

    class Meta:
        ordering = ['-uploaded_at']
        verbose_name = 'Dataset'
        verbose_name_plural = 'Datasets'

    def __str__(self):
        return f"{self.name} [{self.source_type} - {self.source_name}]"


class HarmonizationJob(models.Model):
    """Tracks execution metrics and outcomes of a multi-source harmonization run."""

    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('RUNNING', 'Running'),
        ('COMPLETED', 'Completed'),
        ('FAILED', 'Failed'),
    ]

    job_code = models.CharField(max_length=40, unique=True)
    initiated_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='harmonization_jobs',
    )
    datasets = models.ManyToManyField(Dataset, related_name='harmonization_jobs')
    started_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING')

    total_original_records = models.PositiveIntegerField(default=0)
    valid_records = models.PositiveIntegerField(default=0)
    duplicate_records = models.PositiveIntegerField(default=0)
    invalid_records = models.PositiveIntegerField(default=0)
    conflicting_records = models.PositiveIntegerField(default=0)
    consolidated_records = models.PositiveIntegerField(default=0)
    summary_notes = models.TextField(blank=True)

    class Meta:
        ordering = ['-started_at']
        verbose_name = 'Harmonization Job'
        verbose_name_plural = 'Harmonization Jobs'

    def __str__(self):
        return f"{self.job_code} ({self.status})"

    @property
    def success_rate(self):
        if self.total_original_records == 0:
            return 0.0
        return round((self.valid_records / self.total_original_records) * 100, 1)


class ProcessingLog(models.Model):
    """Step-level execution and anomaly log recorded during dataset validation and harmonization."""

    LEVEL_CHOICES = [
        ('INFO', 'Info'),
        ('WARNING', 'Warning'),
        ('ERROR', 'Error'),
        ('SUCCESS', 'Success'),
    ]

    job = models.ForeignKey(
        HarmonizationJob,
        on_delete=models.CASCADE,
        related_name='logs',
        null=True,
        blank=True,
    )
    dataset = models.ForeignKey(
        Dataset,
        on_delete=models.CASCADE,
        related_name='logs',
        null=True,
        blank=True,
    )
    level = models.CharField(max_length=15, choices=LEVEL_CHOICES, default='INFO')
    step_name = models.CharField(max_length=100)
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Processing Log'
        verbose_name_plural = 'Processing Logs'

    def __str__(self):
        return f"[{self.level}] {self.step_name}: {self.message[:60]}"
