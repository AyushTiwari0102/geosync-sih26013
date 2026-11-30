"""Views for land parcel CRUD, search/filter, conflict resolution, and interactive GIS mapping."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from datasets.models import Dataset, ProcessingLog
from .forms import ConflictResolutionForm, LandParcelForm
from .models import DataConflict, LandParcel


@login_required
def parcel_list(request):
    """Display searchable, filterable, paginated consolidated land parcel records."""
    queryset = LandParcel.objects.select_related('source_dataset', 'harmonization_job').all()

    query = request.GET.get('q', '').strip()
    land_use = request.GET.get('land_use', '').strip()
    status = request.GET.get('status', '').strip()
    source_id = request.GET.get('source', '').strip()

    if query:
        queryset = queryset.filter(
            Q(parcel_id__icontains=query)
            | Q(survey_number__icontains=query)
            | Q(ward_or_zone__icontains=query)
            | Q(owner_reference__icontains=query)
        )
    if land_use:
        queryset = queryset.filter(land_use_type=land_use)
    if status:
        queryset = queryset.filter(verification_status=status)
    if source_id:
        queryset = queryset.filter(source_dataset_id=source_id)

    paginator = Paginator(queryset, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'page_obj': page_obj,
        'query': query,
        'selected_land_use': land_use,
        'selected_status': status,
        'selected_source': source_id,
        'land_use_choices': LandParcel.LAND_USE_CHOICES,
        'status_choices': LandParcel.VERIFICATION_STATUS_CHOICES,
        'datasets': Dataset.objects.all(),
        'total_matching': queryset.count(),
    }
    return render(request, 'landrecords/parcel_list.html', context)


@login_required
def parcel_detail(request, pk):
    """Display detailed attributes, spatial preview, and linked conflicts for a parcel."""
    parcel = get_object_or_404(LandParcel.objects.select_related('source_dataset', 'harmonization_job'), pk=pk)
    conflicts = parcel.conflicts.all()
    return render(request, 'landrecords/parcel_detail.html', {
        'parcel': parcel,
        'conflicts': conflicts,
    })


@login_required
def parcel_create(request):
    """Create a new synthetic demonstration land parcel record."""
    if request.method == 'POST':
        form = LandParcelForm(request.POST)
        if form.is_valid():
            parcel = form.save()
            messages.success(request, f"Land parcel '{parcel.parcel_id}' created successfully.")
            return redirect('landrecords:detail', pk=parcel.pk)
        messages.error(request, 'Please correct the form errors before saving.')
    else:
        form = LandParcelForm()

    return render(request, 'landrecords/parcel_form.html', {
        'form': form,
        'page_title': 'Add New Land Parcel',
        'submit_label': 'Create Parcel Record',
    })


@login_required
def parcel_update(request, pk):
    """Update an existing land parcel record."""
    parcel = get_object_or_404(LandParcel, pk=pk)
    if request.method == 'POST':
        form = LandParcelForm(request.POST, instance=parcel)
        if form.is_valid():
            parcel = form.save()
            messages.success(request, f"Land parcel '{parcel.parcel_id}' updated.")
            return redirect('landrecords:detail', pk=parcel.pk)
        messages.error(request, 'Unable to update parcel. Please inspect the errors.')
    else:
        form = LandParcelForm(instance=parcel)

    return render(request, 'landrecords/parcel_form.html', {
        'form': form,
        'parcel': parcel,
        'page_title': f'Edit Parcel: {parcel.parcel_id}',
        'submit_label': 'Save Changes',
    })


@login_required
def parcel_delete(request, pk):
    """Delete a land parcel record."""
    parcel = get_object_or_404(LandParcel, pk=pk)
    if request.method == 'POST':
        pid = parcel.parcel_id
        parcel.delete()
        messages.success(request, f"Parcel '{pid}' deleted from registry.")
        return redirect('landrecords:list')
    return redirect('landrecords:list')


@login_required
def conflict_list(request):
    """List and filter detected harmonization conflicts."""
    queryset = DataConflict.objects.select_related('parcel', 'dataset', 'harmonization_job', 'resolved_by').all()

    conflict_type = request.GET.get('type', '').strip()
    status = request.GET.get('status', '').strip()
    severity = request.GET.get('severity', '').strip()
    query = request.GET.get('q', '').strip()

    if conflict_type:
        queryset = queryset.filter(conflict_type=conflict_type)
    if status:
        queryset = queryset.filter(status=status)
    if severity:
        queryset = queryset.filter(severity=severity)
    if query:
        queryset = queryset.filter(
            Q(parcel_identifier__icontains=query) | Q(description__icontains=query)
        )

    paginator = Paginator(queryset, 12)
    page_obj = paginator.get_page(request.GET.get('page'))

    summary = {
        'total': DataConflict.objects.count(),
        'open': DataConflict.objects.filter(status='OPEN').count(),
        'resolved': DataConflict.objects.filter(status='RESOLVED').count(),
        'critical_high': DataConflict.objects.filter(severity__in=['HIGH', 'CRITICAL'], status='OPEN').count(),
    }

    return render(request, 'landrecords/conflict_list.html', {
        'page_obj': page_obj,
        'summary': summary,
        'conflict_type_choices': DataConflict.CONFLICT_TYPE_CHOICES,
        'status_choices': DataConflict.STATUS_CHOICES,
        'severity_choices': DataConflict.SEVERITY_CHOICES,
        'selected_type': conflict_type,
        'selected_status': status,
        'selected_severity': severity,
        'query': query,
    })


@login_required
def conflict_resolve(request, pk):
    """Review source discrepancy details and update conflict resolution status."""
    conflict = get_object_or_404(
        DataConflict.objects.select_related('parcel', 'dataset', 'harmonization_job'),
        pk=pk,
    )

    if request.method == 'POST':
        form = ConflictResolutionForm(request.POST, instance=conflict)
        if form.is_valid():
            updated = form.save(commit=False)
            if updated.status in ('RESOLVED', 'DISMISSED'):
                updated.resolved_by = request.user
                updated.resolved_at = timezone.now()
            updated.save()

            # Update parent parcel status if all medium/high/critical conflicts are resolved
            if updated.parcel:
                remaining = updated.parcel.conflicts.filter(
                    status__in=['OPEN', 'UNDER_REVIEW'],
                    severity__in=['MEDIUM', 'HIGH', 'CRITICAL'],
                ).exists()
                if not remaining and updated.status == 'RESOLVED':
                    updated.parcel.verification_status = 'Manually Verified'
                    updated.parcel.save(update_fields=['verification_status'])

            ProcessingLog.objects.create(
                job=updated.harmonization_job,
                dataset=updated.dataset,
                level='INFO',
                step_name='Conflict Review',
                message=(
                    f"Conflict #{updated.id} ({updated.parcel_identifier}) marked "
                    f"{updated.get_status_display()} by {request.user.username}."
                ),
            )

            messages.success(
                request,
                f"Conflict for '{conflict.parcel_identifier}' updated to {updated.get_status_display()}.",
            )
            return redirect('landrecords:conflicts')
        messages.error(request, 'Could not save conflict resolution.')
    else:
        form = ConflictResolutionForm(instance=conflict)

    return render(request, 'landrecords/conflict_resolve.html', {
        'conflict': conflict,
        'form': form,
    })


@login_required
def gis_map_view(request):
    """Interactive Leaflet.js + OpenStreetMap GIS visualization view."""
    datasets = Dataset.objects.all()
    total_mapped = LandParcel.objects.filter(latitude__isnull=False, longitude__isnull=False).count()
    polygon_count = LandParcel.objects.exclude(geojson_geometry__isnull=True).count()
    conflict_count = LandParcel.objects.filter(verification_status='Conflict Flagged').count()

    return render(request, 'landrecords/gis_map.html', {
        'datasets': datasets,
        'total_mapped': total_mapped,
        'polygon_count': polygon_count,
        'conflict_count': conflict_count,
    })


@login_required
def parcel_geojson_api(request):
    """Return all valid mapped LandParcel features as GeoJSON for Leaflet.js layers."""
    parcels = LandParcel.objects.select_related('source_dataset').all()
    features = []

    for p in parcels:
        geom = p.geojson_geometry
        if not geom and p.has_valid_coordinates:
            geom = {
                'type': 'Point',
                'coordinates': [p.longitude, p.latitude],
            }
        if not geom:
            continue

        features.append({
            'type': 'Feature',
            'geometry': geom,
            'properties': {
                'id': p.id,
                'parcel_id': p.parcel_id,
                'survey_number': p.survey_number or 'N/A',
                'land_area_sqm': p.land_area_sqm,
                'land_use_type': p.land_use_type,
                'ward_or_zone': p.ward_or_zone or 'Unassigned',
                'source_name': p.source_dataset.source_name if p.source_dataset else 'Manual Entry',
                'source_id': p.source_dataset_id or 0,
                'verification_status': p.verification_status,
                'latitude': p.latitude,
                'longitude': p.longitude,
                'is_polygon': geom.get('type') in ('Polygon', 'MultiPolygon'),
            },
        })

    return JsonResponse({
        'type': 'FeatureCollection',
        'disclaimer': 'Synthetic demonstration geospatial coordinates for academic SIH26013 prototype.',
        'features': features,
    })
