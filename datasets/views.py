"""Views for dataset management, preview, harmonization execution, and data export."""

import csv
import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from landrecords.models import LandParcel
from .forms import DatasetUploadForm
from .harmonizer import load_dataset_dataframe, run_harmonization_pipeline, validate_dataset_file
from .models import Dataset, HarmonizationJob, ProcessingLog


@login_required
def dataset_list(request):
    """Display all uploaded datasets with upload history and processing status."""
    datasets = Dataset.objects.select_related('uploaded_by').all()
    return render(request, 'datasets/dataset_list.html', {'datasets': datasets})


@login_required
def dataset_upload(request):
    """Handle CSV/GeoJSON dataset upload and automatic schema validation."""
    if request.method == 'POST':
        form = DatasetUploadForm(request.POST, request.FILES)
        if form.is_valid():
            dataset = form.save(commit=False)
            dataset.uploaded_by = request.user
            dataset.save()

            validation = validate_dataset_file(dataset)
            if validation['valid']:
                messages.success(
                    request,
                    f"Dataset '{dataset.name}' uploaded and validated ({validation['record_count']} records detected).",
                )
            else:
                messages.warning(
                    request,
                    f"Dataset '{dataset.name}' uploaded with validation warnings: {validation['notes']}",
                )
            return redirect('datasets:preview', pk=dataset.pk)
        messages.error(request, 'Dataset upload failed. Please check the form fields.')
    else:
        form = DatasetUploadForm()

    recent_datasets = Dataset.objects.all()[:5]
    return render(request, 'datasets/dataset_upload.html', {
        'form': form,
        'recent_datasets': recent_datasets,
    })


@login_required
def dataset_preview(request, pk):
    """Preview uploaded dataset rows, detected schema mapping, and validation logs."""
    dataset = get_object_or_404(Dataset, pk=pk)
    preview_data = {'columns': [], 'rows': [], 'error': ''}

    try:
        df, mapping, _ = load_dataset_dataframe(dataset)
        if not df.empty:
            cols = [c for c in df.columns if c != '_geojson_geometry']
            preview_data['columns'] = cols
            preview_data['rows'] = df[cols].head(25).fillna('').to_dict(orient='records')
            preview_data['mapping'] = mapping
    except Exception as exc:
        preview_data['error'] = str(exc)

    logs = dataset.logs.all()[:10]
    return render(request, 'datasets/dataset_preview.html', {
        'dataset': dataset,
        'preview': preview_data,
        'logs': logs,
    })


@login_required
def dataset_delete(request, pk):
    """Delete an uploaded dataset and its stored file."""
    dataset = get_object_or_404(Dataset, pk=pk)
    if request.method == 'POST':
        name = dataset.name
        if dataset.file:
            dataset.file.delete(save=False)
        dataset.delete()
        messages.success(request, f"Dataset '{name}' has been removed.")
        return redirect('datasets:list')
    return redirect('datasets:list')


@login_required
def harmonize_workspace(request):
    """Run the multi-source harmonization engine and view job results."""
    datasets = Dataset.objects.exclude(status='FAILED')
    jobs = HarmonizationJob.objects.prefetch_related('datasets').all()[:10]
    latest_job = jobs[0] if jobs else None
    recent_logs = ProcessingLog.objects.select_related('job', 'dataset').all()[:20]

    if request.method == 'POST':
        selected_ids = request.POST.getlist('dataset_ids')
        if not selected_ids:
            messages.warning(request, 'Select at least one validated dataset to execute harmonization.')
            return redirect('datasets:harmonize')

        selected_datasets = Dataset.objects.filter(id__in=selected_ids)
        try:
            job = run_harmonization_pipeline(selected_datasets, initiated_by=request.user)
            messages.success(
                request,
                f"Harmonization {job.job_code} completed: {job.consolidated_records} consolidated parcels generated, "
                f"{job.conflicting_records} parcels flagged for review.",
            )
            return redirect(f"{request.path}?job_id={job.id}")
        except Exception as exc:
            messages.error(request, f"Harmonization failed: {exc}")
            return redirect('datasets:harmonize')

    selected_job_id = request.GET.get('job_id')
    active_job = latest_job
    if selected_job_id:
        active_job = HarmonizationJob.objects.filter(id=selected_job_id).first() or latest_job

    return render(request, 'datasets/harmonize.html', {
        'datasets': datasets,
        'jobs': jobs,
        'active_job': active_job,
        'recent_logs': recent_logs,
    })


@login_required
def export_harmonized_csv(request):
    """Export consolidated LandParcel records as a standardized CSV file."""
    job_id = request.GET.get('job_id')
    parcels = LandParcel.objects.select_related('source_dataset', 'harmonization_job').all()
    if job_id:
        parcels = parcels.filter(harmonization_job_id=job_id)

    timestamp = timezone.now().strftime('%Y%m%d_%H%M%S')
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="geosync_harmonized_parcels_{timestamp}.csv"'

    writer = csv.writer(response)
    writer.writerow([
        'parcel_id',
        'survey_number',
        'land_area_sqm',
        'land_use_type',
        'latitude',
        'longitude',
        'ward_or_zone',
        'owner_reference_synthetic',
        'source_dataset',
        'verification_status',
        'is_sample_data',
    ])

    for p in parcels:
        writer.writerow([
            p.parcel_id,
            p.survey_number,
            p.land_area_sqm if p.land_area_sqm is not None else '',
            p.land_use_type,
            p.latitude if p.latitude is not None else '',
            p.longitude if p.longitude is not None else '',
            p.ward_or_zone,
            p.owner_reference,
            p.source_dataset.source_name if p.source_dataset else '',
            p.verification_status,
            p.is_sample_data,
        ])
    return response


@login_required
def export_harmonized_geojson(request):
    """Export consolidated LandParcel records as a standard GeoJSON FeatureCollection."""
    job_id = request.GET.get('job_id')
    parcels = LandParcel.objects.select_related('source_dataset').all()
    if job_id:
        parcels = parcels.filter(harmonization_job_id=job_id)

    features = []
    for p in parcels:
        geometry = p.geojson_geometry
        if not geometry and p.has_valid_coordinates:
            geometry = {
                'type': 'Point',
                'coordinates': [p.longitude, p.latitude],
            }
        if not geometry:
            continue

        features.append({
            'type': 'Feature',
            'geometry': geometry,
            'properties': {
                'parcel_id': p.parcel_id,
                'survey_number': p.survey_number,
                'land_area_sqm': p.land_area_sqm,
                'land_use_type': p.land_use_type,
                'ward_or_zone': p.ward_or_zone,
                'source_dataset': p.source_dataset.source_name if p.source_dataset else '',
                'verification_status': p.verification_status,
                'is_sample_data': p.is_sample_data,
            },
        })

    geojson_payload = {
        'type': 'FeatureCollection',
        'name': 'GeoSync_Harmonized_Urban_Parcels_Sample',
        'features': features,
    }
    timestamp = timezone.now().strftime('%Y%m%d_%H%M%S')
    response = HttpResponse(
        json.dumps(geojson_payload, indent=2),
        content_type='application/geo+json',
    )
    response['Content-Disposition'] = f'attachment; filename="geosync_harmonized_parcels_{timestamp}.geojson"'
    return response
