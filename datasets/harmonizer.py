"""
GeoSync Core Geospatial Data Harmonization Engine.

Implements multi-source CSV and GeoJSON ingestion, schema standardization,
coordinate validation, duplicate detection, cross-source conflict analysis,
and consolidated LandParcel generation using Python and Pandas.
"""

import json
import math
import uuid
from pathlib import Path

import pandas as pd
from django.db import transaction
from django.utils import timezone

from landrecords.models import DataConflict, LandParcel
from .models import Dataset, HarmonizationJob, ProcessingLog


# Canonical schema alias dictionary for heterogeneous geospatial land datasets
COLUMN_ALIASES = {
    'parcel_id': [
        'parcel_id', 'parcelid', 'plot_id', 'ulpin', 'pid', 'parcel_code',
        'khasra_parcel_id', 'id', 'record_id',
    ],
    'survey_number': [
        'survey_number', 'survey_no', 'khasra_no', 'plot_no', 'sy_no',
        'survey_id', 'cs_no', 'khasra',
    ],
    'land_area_sqm': [
        'land_area_sqm', 'area_sqm', 'area_sq_m', 'plot_area_sqm', 'area',
        'land_area', 'plot_area', 'sq_meters', 'area_sqft', 'area_sq_ft',
        'area_acres', 'area_hectares',
    ],
    'land_use_type': [
        'land_use_type', 'land_use', 'landuse', 'zone_type', 'category',
        'usage', 'plot_use', 'land_classification', 'zoning',
    ],
    'latitude': [
        'latitude', 'lat', 'y', 'coord_y', 'centroid_lat', 'geo_lat',
    ],
    'longitude': [
        'longitude', 'lon', 'lng', 'long', 'x', 'coord_x', 'centroid_lon', 'geo_lon',
    ],
    'ward_or_zone': [
        'ward_or_zone', 'ward', 'zone', 'sector', 'locality', 'block', 'ward_no',
    ],
    'owner_reference': [
        'owner_reference', 'owner_ref', 'holder_id', 'record_ref', 'ref_code',
    ],
}

LAND_USE_NORMALIZATION = {
    'res': 'Residential',
    'residential': 'Residential',
    'residential zone': 'Residential',
    'housing': 'Residential',
    'urban residential': 'Residential',
    'comm': 'Commercial',
    'commercial': 'Commercial',
    'commercial zone': 'Commercial',
    'retail': 'Commercial',
    'ind': 'Industrial',
    'industrial': 'Industrial',
    'manufacturing': 'Industrial',
    'agri': 'Agricultural',
    'agricultural': 'Agricultural',
    'agriculture': 'Agricultural',
    'farmland': 'Agricultural',
    'mixed': 'Mixed Use',
    'mixed use': 'Mixed Use',
    'mixed-use': 'Mixed Use',
    'mixed_use': 'Mixed Use',
    'govt': 'Public Utility',
    'public': 'Public Utility',
    'public utility': 'Public Utility',
    'utility': 'Public Utility',
    'civic': 'Public Utility',
    'inst': 'Institutional',
    'institutional': 'Institutional',
    'education': 'Institutional',
}


def _normalize_header(col_name):
    return str(col_name).strip().lower().replace('-', '_').replace(' ', '_')


def _compute_geometry_centroid(geometry):
    """Compute approximate (lat, lon) centroid from a GeoJSON Point, Polygon, or MultiPolygon."""
    if not isinstance(geometry, dict):
        return None, None

    geom_type = geometry.get('type')
    coords = geometry.get('coordinates')
    if not coords:
        return None, None

    points = []
    if geom_type == 'Point' and len(coords) >= 2:
        return _safe_float(coords[1]), _safe_float(coords[0])
    elif geom_type == 'Polygon' and len(coords) > 0:
        ring = coords[0]
        points = [(pt[1], pt[0]) for pt in ring if isinstance(pt, (list, tuple)) and len(pt) >= 2]
    elif geom_type == 'MultiPolygon' and len(coords) > 0 and len(coords[0]) > 0:
        ring = coords[0][0]
        points = [(pt[1], pt[0]) for pt in ring if isinstance(pt, (list, tuple)) and len(pt) >= 2]

    if not points:
        return None, None

    valid_pts = [
        ( _safe_float(lat), _safe_float(lon) )
        for lat, lon in points
        if _safe_float(lat) is not None and _safe_float(lon) is not None
    ]
    if not valid_pts:
        return None, None

    avg_lat = sum(p[0] for p in valid_pts) / len(valid_pts)
    avg_lon = sum(p[1] for p in valid_pts) / len(valid_pts)
    return round(avg_lat, 6), round(avg_lon, 6)


def _safe_float(val):
    """Safely convert numeric or string values to float, returning None if NaN or invalid."""
    if val is None:
        return None
    if isinstance(val, float) and math.isnan(val):
        return None
    text = str(val).strip()
    if text == '' or text.lower() in ('nan', 'none', 'null', 'na', 'n/a', '-'):
        return None
    try:
        num = float(text.replace(',', ''))
        if math.isnan(num) or math.isinf(num):
            return None
        return num
    except (ValueError, TypeError):
        return None


def _safe_str(val):
    if val is None:
        return ''
    if isinstance(val, float) and math.isnan(val):
        return ''
    text = str(val).strip()
    if text.lower() in ('nan', 'none', 'null', 'na', 'n/a'):
        return ''
    return text


def normalize_land_use(raw_value):
    cleaned = _safe_str(raw_value).lower().replace('_', ' ')
    if not cleaned:
        return 'Unknown'
    if cleaned in LAND_USE_NORMALIZATION:
        return LAND_USE_NORMALIZATION[cleaned]
    for key, canonical in LAND_USE_NORMALIZATION.items():
        if key in cleaned:
            return canonical
    return 'Unknown'


def normalize_parcel_id(raw_value):
    cleaned = _safe_str(raw_value).upper().replace(' ', '-')
    while '--' in cleaned:
        cleaned = cleaned.replace('--', '-')
    return cleaned


def is_valid_coordinate(lat, lon):
    if lat is None or lon is None:
        return False
    if lat == 0.0 and lon == 0.0:
        return False
    return -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0


def load_dataset_dataframe(dataset):
    """
    Read a Dataset's CSV or GeoJSON file into a Pandas DataFrame along with
    detected column mappings and optional GeoJSON geometries.
    """
    file_path = Path(dataset.file.path)
    if not file_path.exists():
        raise FileNotFoundError(f"Dataset file not found at {file_path}")

    geometries = []
    if dataset.source_type == 'CSV' or file_path.suffix.lower() == '.csv':
        df = pd.read_csv(file_path, dtype=str, keep_default_na=False)
        geometries = [None] * len(df)
    elif dataset.source_type == 'GEOJSON' or file_path.suffix.lower() in ('.geojson', '.json'):
        with open(file_path, 'r', encoding='utf-8') as f:
            payload = json.load(f)
        if not isinstance(payload, dict) or payload.get('type') != 'FeatureCollection':
            raise ValueError('GeoJSON file must be a valid FeatureCollection.')
        features = payload.get('features', [])
        rows = []
        for feat in features:
            props = dict(feat.get('properties') or {})
            geom = feat.get('geometry')
            cent_lat, cent_lon = _compute_geometry_centroid(geom)
            if 'latitude' not in props and 'lat' not in props and cent_lat is not None:
                props['latitude'] = cent_lat
            if 'longitude' not in props and 'lon' not in props and 'lng' not in props and cent_lon is not None:
                props['longitude'] = cent_lon
            rows.append(props)
            geometries.append(geom)
        df = pd.DataFrame(rows)
    else:
        raise ValueError(f"Unsupported dataset file format: {file_path.suffix}")

    if df.empty:
        return df, {}, geometries

    normalized_cols = {_normalize_header(col): col for col in df.columns}
    detected_mapping = {}
    for canonical_field, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in normalized_cols:
                detected_mapping[canonical_field] = normalized_cols[alias]
                break

    df['_geojson_geometry'] = geometries
    return df, detected_mapping, geometries


def validate_dataset_file(dataset):
    """
    Validate an uploaded dataset file, populate record_count and column_mapping_json,
    and return a preview dict containing headers and first 15 rows.
    """
    try:
        df, mapping, _ = load_dataset_dataframe(dataset)
        record_count = len(df)
        missing_core = [
            f for f in ('parcel_id', 'land_area_sqm', 'latitude', 'longitude')
            if f not in mapping
        ]
        notes = []
        if record_count == 0:
            notes.append('Dataset contains 0 records.')
            dataset.status = 'FAILED'
        else:
            notes.append(f'Successfully parsed {record_count} records.')
            if missing_core:
                notes.append(f"Missing direct alias for: {', '.join(missing_core)}.")
            else:
                notes.append('All core geospatial attributes detected.')
            dataset.status = 'VALIDATED'

        dataset.record_count = record_count
        dataset.column_mapping_json = mapping
        dataset.validation_notes = ' '.join(notes)
        dataset.save()

        ProcessingLog.objects.create(
            dataset=dataset,
            level='SUCCESS' if dataset.status == 'VALIDATED' else 'ERROR',
            step_name='Dataset Validation',
            message=dataset.validation_notes,
        )

        preview_cols = [c for c in df.columns if c != '_geojson_geometry']
        preview_rows = df[preview_cols].head(15).fillna('').to_dict(orient='records')
        return {
            'valid': dataset.status == 'VALIDATED',
            'columns': preview_cols,
            'rows': preview_rows,
            'mapping': mapping,
            'record_count': record_count,
            'notes': dataset.validation_notes,
        }
    except Exception as exc:
        dataset.status = 'FAILED'
        dataset.validation_notes = f'Validation failed: {exc}'
        dataset.save()
        ProcessingLog.objects.create(
            dataset=dataset,
            level='ERROR',
            step_name='Dataset Validation',
            message=str(exc),
        )
        return {
            'valid': False,
            'columns': [],
            'rows': [],
            'mapping': {},
            'record_count': 0,
            'notes': dataset.validation_notes,
        }


def _extract_standardized_records(dataset):
    """Convert raw dataset rows into standardized canonical record dicts using Pandas."""
    df, mapping, _ = load_dataset_dataframe(dataset)
    if df.empty:
        return []

    area_col = mapping.get('land_area_sqm', '')
    area_multiplier = 1.0
    if area_col:
        norm_area_col = _normalize_header(area_col)
        if 'sqft' in norm_area_col or 'sq_ft' in norm_area_col:
            area_multiplier = 0.092903
        elif 'acre' in norm_area_col:
            area_multiplier = 4046.8564
        elif 'hectare' in norm_area_col:
            area_multiplier = 10000.0

    # Check if dataset has an explicit area_unit column
    unit_col = None
    for col in df.columns:
        if _normalize_header(col) in ('area_unit', 'unit', 'units'):
            unit_col = col
            break

    standardized = []
    for idx, row in df.iterrows():
        raw_pid = row.get(mapping.get('parcel_id', ''), '') if mapping.get('parcel_id') else ''
        pid = normalize_parcel_id(raw_pid)
        survey_no = _safe_str(row.get(mapping.get('survey_number', ''), '')) if mapping.get('survey_number') else ''
        raw_area = _safe_float(row.get(area_col, None)) if area_col else None

        row_multiplier = area_multiplier
        if unit_col:
            unit_val = _safe_str(row.get(unit_col, '')).lower()
            if 'sqft' in unit_val or 'sq_ft' in unit_val or 'sq.ft' in unit_val:
                row_multiplier = 0.092903
            elif 'acre' in unit_val:
                row_multiplier = 4046.8564
            elif 'hectare' in unit_val or unit_val == 'ha':
                row_multiplier = 10000.0

        area_sqm = round(raw_area * row_multiplier, 2) if raw_area is not None else None
        raw_use = row.get(mapping.get('land_use_type', ''), '') if mapping.get('land_use_type') else ''
        land_use = normalize_land_use(raw_use)
        lat = _safe_float(row.get(mapping.get('latitude', ''), None)) if mapping.get('latitude') else None
        lon = _safe_float(row.get(mapping.get('longitude', ''), None)) if mapping.get('longitude') else None
        ward = _safe_str(row.get(mapping.get('ward_or_zone', ''), '')) if mapping.get('ward_or_zone') else ''
        owner_ref = _safe_str(row.get(mapping.get('owner_reference', ''), '')) if mapping.get('owner_reference') else ''
        geom = row.get('_geojson_geometry', None)

        standardized.append({
            'row_index': int(idx) + 1,
            'dataset': dataset,
            'source_name': dataset.source_name,
            'parcel_id': pid,
            'survey_number': survey_no,
            'land_area_sqm': area_sqm,
            'land_use_type': land_use,
            'latitude': round(lat, 6) if lat is not None else None,
            'longitude': round(lon, 6) if lon is not None else None,
            'ward_or_zone': ward,
            'owner_reference': owner_ref,
            'geojson_geometry': geom if isinstance(geom, dict) else None,
        })

    return standardized


@transaction.atomic
def run_harmonization_pipeline(datasets_qs, initiated_by=None):
    """
    Execute end-to-end geospatial data harmonization across one or more datasets.
    Detects duplicates, missing fields, invalid coordinates, missing boundaries,
    area mismatches, and cross-source attribute conflicts, then produces
    consolidated LandParcel records.
    """
    datasets = list(datasets_qs)
    if not datasets:
        raise ValueError('At least one dataset must be selected for harmonization.')

    job_code = f"JOB-{timezone.now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4].upper()}"
    job = HarmonizationJob.objects.create(
        job_code=job_code,
        initiated_by=initiated_by,
        status='RUNNING',
    )
    job.datasets.set(datasets)

    ProcessingLog.objects.create(
        job=job,
        level='INFO',
        step_name='Pipeline Initialized',
        message=f"Started harmonization across {len(datasets)} dataset(s): {', '.join(d.name for d in datasets)}.",
    )

    all_records = []
    for ds in datasets:
        ds.status = 'PROCESSING'
        ds.save(update_fields=['status'])
        try:
            records = _extract_standardized_records(ds)
            all_records.extend(records)
            ProcessingLog.objects.create(
                job=job,
                dataset=ds,
                level='INFO',
                step_name='Schema Standardization',
                message=f"Extracted and standardized {len(records)} records from '{ds.name}' ({ds.source_name}).",
            )
        except Exception as exc:
            ds.status = 'FAILED'
            ds.save(update_fields=['status'])
            ProcessingLog.objects.create(
                job=job,
                dataset=ds,
                level='ERROR',
                step_name='Ingestion Error',
                message=f"Failed to read '{ds.name}': {exc}",
            )
            job.status = 'FAILED'
            job.completed_at = timezone.now()
            job.summary_notes = f"Aborted due to error in dataset {ds.name}: {exc}"
            job.save()
            raise

    total_original = len(all_records)
    valid_count = 0
    invalid_count = 0
    duplicate_count = 0

    # Group records by parcel_id while tracking invalid/missing-ID rows
    grouped_by_pid = {}
    seen_in_dataset = set()
    conflicts_to_create = []

    for rec in all_records:
        ds = rec['dataset']
        pid = rec['parcel_id']
        row_invalid = False

        if not pid:
            invalid_count += 1
            row_invalid = True
            conflicts_to_create.append(DataConflict(
                harmonization_job=job,
                dataset=ds,
                parcel_identifier=f"ROW-{ds.id}-{rec['row_index']}",
                conflict_type='MISSING_VALUE',
                severity='HIGH',
                description=f"Missing parcel_id in row {rec['row_index']} of '{ds.name}'.",
                source_values_json={ds.source_name: {'row': rec['row_index'], 'survey_number': rec['survey_number']}},
            ))
            continue

        # Check intra-dataset duplicate
        ds_pid_key = (ds.id, pid)
        if ds_pid_key in seen_in_dataset:
            duplicate_count += 1
            conflicts_to_create.append(DataConflict(
                harmonization_job=job,
                dataset=ds,
                parcel_identifier=pid,
                conflict_type='DUPLICATE_ID',
                severity='HIGH',
                description=f"Duplicate parcel_id '{pid}' detected within dataset '{ds.name}' (row {rec['row_index']}).",
                source_values_json={ds.source_name: {'row': rec['row_index'], 'area_sqm': rec['land_area_sqm']}},
            ))
        else:
            seen_in_dataset.add(ds_pid_key)

        # Validate missing core fields
        missing_fields = []
        if not rec['survey_number']:
            missing_fields.append('survey_number')
        if rec['land_area_sqm'] is None or rec['land_area_sqm'] <= 0:
            missing_fields.append('land_area_sqm')
        if rec['land_use_type'] == 'Unknown':
            missing_fields.append('land_use_type')

        if missing_fields:
            conflicts_to_create.append(DataConflict(
                harmonization_job=job,
                dataset=ds,
                parcel_identifier=pid,
                conflict_type='MISSING_VALUE',
                severity='MEDIUM',
                description=f"Missing or invalid attribute(s) ({', '.join(missing_fields)}) for '{pid}' in '{ds.name}'.",
                source_values_json={ds.source_name: {'missing_fields': missing_fields, 'row': rec['row_index']}},
            ))

        # Validate coordinates
        if not is_valid_coordinate(rec['latitude'], rec['longitude']):
            invalid_count += 1
            row_invalid = True
            conflicts_to_create.append(DataConflict(
                harmonization_job=job,
                dataset=ds,
                parcel_identifier=pid,
                conflict_type='INVALID_COORDINATE',
                severity='CRITICAL',
                description=(
                    f"Invalid or missing geographic coordinates (lat={rec['latitude']}, lon={rec['longitude']}) "
                    f"for '{pid}' in '{ds.name}'."
                ),
                source_values_json={ds.source_name: {'latitude': rec['latitude'], 'longitude': rec['longitude']}},
            ))

        if not row_invalid:
            valid_count += 1

        grouped_by_pid.setdefault(pid, []).append(rec)

    # Clear previous consolidated parcels from the same selected datasets or update cleanly
    # Here we replace existing parcels linked to these source_datasets to keep the consolidated registry clean
    selected_ds_ids = [d.id for d in datasets]
    LandParcel.objects.filter(source_dataset_id__in=selected_ds_ids).delete()

    conflicting_parcel_ids = set()
    for conflict in conflicts_to_create:
        conflicting_parcel_ids.add(conflict.parcel_identifier)

    consolidated_parcels = []
    parcel_map = {}

    for pid, records in grouped_by_pid.items():
        # Cross-source comparison if multiple records exist for the same parcel_id
        sources_present = {r['source_name'] for r in records}
        if len(records) > 1 and len(sources_present) > 1:
            duplicate_count += len(records) - 1

            # Compare Land Area across sources
            areas = {r['source_name']: r['land_area_sqm'] for r in records if r['land_area_sqm'] is not None}
            if len(areas) >= 2:
                area_vals = list(areas.values())
                max_a, min_a = max(area_vals), min(area_vals)
                if max_a > 0 and ((max_a - min_a) / max_a) > 0.05 and (max_a - min_a) > 15:
                    conflicting_parcel_ids.add(pid)
                    conflicts_to_create.append(DataConflict(
                        harmonization_job=job,
                        dataset=records[0]['dataset'],
                        parcel_identifier=pid,
                        conflict_type='AREA_MISMATCH',
                        severity='HIGH',
                        description=(
                            f"Land area discrepancy for '{pid}' across sources: "
                            f"min={min_a} sqm vs max={max_a} sqm."
                        ),
                        source_values_json=areas,
                    ))

            # Compare Land Use or Survey Number across sources
            uses = {r['source_name']: r['land_use_type'] for r in records if r['land_use_type'] != 'Unknown'}
            surveys = {r['source_name']: r['survey_number'] for r in records if r['survey_number']}
            if len(set(uses.values())) > 1 or len(set(surveys.values())) > 1:
                conflicting_parcel_ids.add(pid)
                comparison_payload = {
                    r['source_name']: {
                        'survey_number': r['survey_number'],
                        'land_use_type': r['land_use_type'],
                        'land_area_sqm': r['land_area_sqm'],
                    }
                    for r in records
                }
                conflicts_to_create.append(DataConflict(
                    harmonization_job=job,
                    dataset=records[0]['dataset'],
                    parcel_identifier=pid,
                    conflict_type='SOURCE_CONFLICT',
                    severity='HIGH',
                    description=f"Conflicting survey number or land-use classification for '{pid}' across sources.",
                    source_values_json=comparison_payload,
                ))

            # Compare coordinate drift across sources (~220m threshold)
            valid_coords = [
                (r['source_name'], r['latitude'], r['longitude'])
                for r in records
                if is_valid_coordinate(r['latitude'], r['longitude'])
            ]
            if len(valid_coords) >= 2:
                lats = [c[1] for c in valid_coords]
                lons = [c[2] for c in valid_coords]
                if (max(lats) - min(lats) > 0.002) or (max(lons) - min(lons) > 0.002):
                    conflicting_parcel_ids.add(pid)
                    conflicts_to_create.append(DataConflict(
                        harmonization_job=job,
                        dataset=records[0]['dataset'],
                        parcel_identifier=pid,
                        conflict_type='SOURCE_CONFLICT',
                        severity='MEDIUM',
                        description=f"Spatial coordinate offset (>0.002 deg) detected for '{pid}' across data sources.",
                        source_values_json={c[0]: {'lat': c[1], 'lon': c[2]} for c in valid_coords},
                    ))

        # Check for missing polygon boundary across all records for this parcel
        geojson_geom = next(
            (r['geojson_geometry'] for r in records if r['geojson_geometry'] and r['geojson_geometry'].get('type') in ('Polygon', 'MultiPolygon')),
            None,
        )
        if geojson_geom is None:
            geojson_geom = next((r['geojson_geometry'] for r in records if r['geojson_geometry']), None)

        if geojson_geom is None or geojson_geom.get('type') not in ('Polygon', 'MultiPolygon'):
            conflicts_to_create.append(DataConflict(
                harmonization_job=job,
                dataset=records[0]['dataset'],
                parcel_identifier=pid,
                conflict_type='MISSING_BOUNDARY',
                severity='LOW',
                description=f"Parcel '{pid}' lacks a polygon boundary geometry (centroid/tabular coordinates only).",
                source_values_json={'sources': list(sources_present)},
            ))

        # Consolidate best available fields
        best_survey = next((r['survey_number'] for r in records if r['survey_number']), '')
        valid_areas = [r['land_area_sqm'] for r in records if r['land_area_sqm'] is not None and r['land_area_sqm'] > 0]
        best_area = round(sum(valid_areas) / len(valid_areas), 2) if valid_areas else None
        best_use = next((r['land_use_type'] for r in records if r['land_use_type'] != 'Unknown'), 'Unknown')
        best_coord = next(
            ((r['latitude'], r['longitude']) for r in records if is_valid_coordinate(r['latitude'], r['longitude'])),
            (None, None),
        )
        best_ward = next((r['ward_or_zone'] for r in records if r['ward_or_zone']), '')
        best_owner_ref = next((r['owner_reference'] for r in records if r['owner_reference']), '')

        # Prefer GeoJSON source dataset if available for mapping traceability
        primary_ds = next(
            (r['dataset'] for r in records if r['dataset'].source_type == 'GEOJSON'),
            records[0]['dataset'],
        )

        # Determine verification status
        has_high_conflict = any(
            c.parcel_identifier == pid and c.severity in ('MEDIUM', 'HIGH', 'CRITICAL')
            for c in conflicts_to_create
        )
        status = 'Conflict Flagged' if has_high_conflict else 'Harmonized'

        parcel = LandParcel(
            parcel_id=pid,
            survey_number=best_survey,
            land_area_sqm=best_area,
            land_use_type=best_use,
            latitude=best_coord[0],
            longitude=best_coord[1],
            geojson_geometry=geojson_geom,
            ward_or_zone=best_ward,
            owner_reference=best_owner_ref,
            source_dataset=primary_ds,
            harmonization_job=job,
            verification_status=status,
            is_consolidated=True,
            is_sample_data=True,
        )
        consolidated_parcels.append(parcel)

    created_parcels = LandParcel.objects.bulk_create(consolidated_parcels)
    for p in created_parcels:
        parcel_map[p.parcel_id] = p

    # Link conflicts to consolidated LandParcel instances
    for conflict in conflicts_to_create:
        conflict.parcel = parcel_map.get(conflict.parcel_identifier)

    DataConflict.objects.bulk_create(conflicts_to_create)

    for ds in datasets:
        ds.status = 'HARMONIZED'
        ds.save(update_fields=['status'])

    job.status = 'COMPLETED'
    job.completed_at = timezone.now()
    job.total_original_records = total_original
    job.valid_records = valid_count
    job.duplicate_records = duplicate_count
    job.invalid_records = invalid_count
    job.conflicting_records = len({
        c.parcel_identifier for c in conflicts_to_create if c.severity in ('MEDIUM', 'HIGH', 'CRITICAL')
    })
    job.consolidated_records = len(created_parcels)
    job.summary_notes = (
        f"Harmonized {total_original} raw records into {len(created_parcels)} consolidated parcels. "
        f"Flagged {len(conflicts_to_create)} total anomalies/conflicts."
    )
    job.save()

    ProcessingLog.objects.create(
        job=job,
        level='SUCCESS',
        step_name='Harmonization Completed',
        message=job.summary_notes,
    )

    return job
