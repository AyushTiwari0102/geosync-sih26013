"""Views for the GeoSync public landing page, operational dashboard, and analytics reports."""

import csv
import json

from django.contrib.auth.decorators import login_required
from django.db.models import Count, Sum
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone

from datasets.models import Dataset, HarmonizationJob, ProcessingLog
from landrecords.models import DataConflict, LandParcel


def home_view(request):
    """Render the public GeoSync landing page showcasing SIH26013 overview and workflow."""
    stats = {
        'datasets_count': Dataset.objects.count(),
        'parcels_count': LandParcel.objects.count(),
        'jobs_count': HarmonizationJob.objects.filter(status='COMPLETED').count(),
        'conflicts_resolved': DataConflict.objects.filter(status='RESOLVED').count(),
    }
    return render(request, 'dashboard/home.html', {'stats': stats})


@login_required
def dashboard_index(request):
    """Render the main GIS operations dashboard with real DB metrics, Chart.js data, and map preview."""
    total_datasets = Dataset.objects.count()
    total_parcels = LandParcel.objects.count()
    processed_records = HarmonizationJob.objects.filter(status='COMPLETED').aggregate(
        total=Sum('total_original_records')
    )['total'] or 0
    open_conflicts = DataConflict.objects.filter(status__in=['OPEN', 'UNDER_REVIEW']).count()
    total_conflicts = DataConflict.objects.count()
    harmonized_clean = LandParcel.objects.filter(
        verification_status__in=['Harmonized', 'Manually Verified']
    ).count()

    latest_job = HarmonizationJob.objects.filter(status='COMPLETED').first()
    recent_logs = ProcessingLog.objects.select_related('dataset', 'job').all()[:8]
    recent_datasets = Dataset.objects.all()[:5]

    # Chart 1: Land Use Breakdown
    land_use_qs = (
        LandParcel.objects.values('land_use_type')
        .annotate(count=Count('id'))
        .order_by('-count')
    )
    land_use_labels = [item['land_use_type'] for item in land_use_qs]
    land_use_counts = [item['count'] for item in land_use_qs]

    # Chart 2: Dataset Records by Source
    datasets_all = Dataset.objects.all()[:8]
    source_labels = [d.source_name for d in datasets_all]
    source_counts = [d.record_count for d in datasets_all]

    # Map preview parcels (up to 60 valid coordinates)
    map_features = []
    for p in LandParcel.objects.select_related('source_dataset').all()[:60]:
        if p.has_valid_coordinates:
            map_features.append({
                'parcel_id': p.parcel_id,
                'survey_number': p.survey_number or 'N/A',
                'land_use_type': p.land_use_type,
                'land_area_sqm': p.land_area_sqm,
                'status': p.verification_status,
                'lat': p.latitude,
                'lon': p.longitude,
                'geometry': p.geojson_geometry,
            })

    context = {
        'total_datasets': total_datasets,
        'total_parcels': total_parcels,
        'processed_records': processed_records,
        'open_conflicts': open_conflicts,
        'total_conflicts': total_conflicts,
        'harmonized_clean': harmonized_clean,
        'latest_job': latest_job,
        'recent_logs': recent_logs,
        'recent_datasets': recent_datasets,
        'land_use_labels_json': json.dumps(land_use_labels),
        'land_use_counts_json': json.dumps(land_use_counts),
        'source_labels_json': json.dumps(source_labels),
        'source_counts_json': json.dumps(source_counts),
        'map_features_json': json.dumps(map_features),
    }
    return render(request, 'dashboard/index.html', context)


@login_required
def reports_analytics(request):
    """Render analytics charts, dataset comparison stats, and downloadable processing reports."""
    datasets = Dataset.objects.all()
    jobs = HarmonizationJob.objects.prefetch_related('datasets').all()

    # Conflict distribution by conflict_type
    conflict_type_map = dict(DataConflict.CONFLICT_TYPE_CHOICES)
    conflict_dist_qs = (
        DataConflict.objects.values('conflict_type')
        .annotate(count=Count('id'))
        .order_by('-count')
    )
    conflict_labels = [conflict_type_map.get(c['conflict_type'], c['conflict_type']) for c in conflict_dist_qs]
    conflict_counts = [c['count'] for c in conflict_dist_qs]

    # Conflict status distribution
    status_qs = DataConflict.objects.values('status').annotate(count=Count('id'))
    status_labels = [s['status'].replace('_', ' ').title() for s in status_qs]
    status_counts = [s['count'] for s in status_qs]

    # Verification status across LandParcels
    parcel_status_qs = LandParcel.objects.values('verification_status').annotate(count=Count('id'))
    parcel_status_labels = [p['verification_status'] for p in parcel_status_qs]
    parcel_status_counts = [p['count'] for p in parcel_status_qs]

    # Source comparison: record count vs consolidated parcel count
    ds_names = [d.name for d in datasets]
    ds_raw_counts = [d.record_count for d in datasets]
    ds_consolidated_counts = [d.parcels.count() for d in datasets]
    ds_conflict_counts = [d.conflicts.count() for d in datasets]

    # Overall processing stats
    agg = jobs.filter(status='COMPLETED').aggregate(
        orig=Sum('total_original_records'),
        valid=Sum('valid_records'),
        dup=Sum('duplicate_records'),
        inv=Sum('invalid_records'),
        cons=Sum('consolidated_records'),
    )

    context = {
        'datasets': datasets,
        'jobs': jobs,
        'agg': agg,
        'conflict_labels_json': json.dumps(conflict_labels),
        'conflict_counts_json': json.dumps(conflict_counts),
        'status_labels_json': json.dumps(status_labels),
        'status_counts_json': json.dumps(status_counts),
        'parcel_status_labels_json': json.dumps(parcel_status_labels),
        'parcel_status_counts_json': json.dumps(parcel_status_counts),
        'ds_names_json': json.dumps(ds_names),
        'ds_raw_counts_json': json.dumps(ds_raw_counts),
        'ds_consolidated_counts_json': json.dumps(ds_consolidated_counts),
        'ds_conflict_counts_json': json.dumps(ds_conflict_counts),
    }
    return render(request, 'dashboard/reports.html', context)


@login_required
def download_processing_report(request):
    """Generate and download a comprehensive CSV processing & conflict summary report."""
    timestamp = timezone.now().strftime('%Y%m%d_%H%M%S')
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="geosync_processing_report_{timestamp}.csv"'

    writer = csv.writer(response)
    writer.writerow(['GeoSync - Intelligent Geospatial Data Harmonization System (SIH26013)'])
    writer.writerow(['Generated At', timezone.now().strftime('%Y-%m-%d %H:%M:%S %Z')])
    writer.writerow(['Disclaimer', 'Academic prototype using synthetic demonstration data only.'])
    writer.writerow([])

    writer.writerow(['SECTION 1: HARMONIZATION JOBS SUMMARY'])
    writer.writerow([
        'Job Code', 'Status', 'Total Original', 'Valid', 'Duplicates',
        'Invalid', 'Conflicting Parcels', 'Consolidated', 'Success Rate (%)', 'Completed At',
    ])
    for job in HarmonizationJob.objects.all():
        writer.writerow([
            job.job_code,
            job.status,
            job.total_original_records,
            job.valid_records,
            job.duplicate_records,
            job.invalid_records,
            job.conflicting_records,
            job.consolidated_records,
            job.success_rate,
            job.completed_at.strftime('%Y-%m-%d %H:%M:%S') if job.completed_at else 'In Progress',
        ])

    writer.writerow([])
    writer.writerow(['SECTION 2: SOURCE DATASET METRICS'])
    writer.writerow(['Dataset Name', 'Source Provider', 'Format', 'Status', 'Raw Records', 'Consolidated Parcels', 'Conflicts'])
    for ds in Dataset.objects.all():
        writer.writerow([
            ds.name,
            ds.source_name,
            ds.source_type,
            ds.status,
            ds.record_count,
            ds.parcels.count(),
            ds.conflicts.count(),
        ])

    writer.writerow([])
    writer.writerow(['SECTION 3: CONFLICT AUDIT LOG'])
    writer.writerow(['Parcel ID', 'Conflict Type', 'Severity', 'Status', 'Description', 'Resolution Notes'])
    for c in DataConflict.objects.all():
        writer.writerow([
            c.parcel_identifier,
            c.get_conflict_type_display(),
            c.severity,
            c.get_status_display(),
            c.description,
            c.resolution_notes,
        ])

    return response
