"""Management command to seed demo users, sample geospatial datasets, and initial harmonization."""

from pathlib import Path
from django.conf import settings
from django.contrib.auth.models import User
from django.core.files import File
from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import UserProfile
from datasets.harmonizer import run_harmonization_pipeline, validate_dataset_file
from datasets.models import Dataset
from landrecords.models import DataConflict


class Command(BaseCommand):
    help = 'Seed GeoSync with demo users and synthetic multi-source geospatial datasets.'

    def handle(self, *args, **options):
        admin_user, created_admin = User.objects.get_or_create(
            username='admin',
            defaults={
                'email': 'admin@geosync.local',
                'first_name': 'System',
                'last_name': 'Administrator',
                'is_staff': True,
                'is_superuser': True,
            },
        )
        if created_admin:
            admin_user.set_password('GeoSyncAdmin@2026')
            admin_user.save()
        UserProfile.objects.update_or_create(
            user=admin_user,
            defaults={'role': 'Administrator', 'department': 'GeoSync System Governance'},
        )

        analyst_user, created_analyst = User.objects.get_or_create(
            username='ayush_gis',
            defaults={
                'email': 'ayush.tiwari@lpu.in',
                'first_name': 'Ayush',
                'last_name': 'Tiwari',
                'is_staff': True,
            },
        )
        if created_analyst:
            analyst_user.set_password('GeoSync@2026')
            analyst_user.save()
        UserProfile.objects.update_or_create(
            user=analyst_user,
            defaults={'role': 'GIS Analyst', 'department': 'School of CSE (SIH26013 Prototype)'},
        )

        sample_specs = [
            {
                'name': 'Municipal Property Survey 2026 (Sample)',
                'source_name': 'Municipal Property Survey',
                'source_type': 'CSV',
                'filename': 'municipal_property_survey.csv',
                'description': 'Synthetic municipal tax and property area dataset (sq. ft. units).',
            },
            {
                'name': 'Revenue Cadastre Register 2026 (Sample)',
                'source_name': 'Revenue Cadastre Register',
                'source_type': 'CSV',
                'filename': 'revenue_cadastre_records.csv',
                'description': 'Synthetic revenue khasra survey register in metric sq. m. units.',
            },
            {
                'name': 'Urban GIS Spatial Boundaries (Sample)',
                'source_name': 'Urban GIS Spatial Portal',
                'source_type': 'GEOJSON',
                'filename': 'urban_gis_boundaries.geojson',
                'description': 'Synthetic GeoJSON polygon boundary features around Phagwara urban demo sector.',
            },
        ]

        created_datasets = []
        sample_dir = Path(settings.BASE_DIR) / 'sample_data'

        for spec in sample_specs:
            existing = Dataset.objects.filter(name=spec['name']).first()
            if existing:
                created_datasets.append(existing)
                continue

            file_path = sample_dir / spec['filename']
            if not file_path.exists():
                self.stderr.write(f"Missing sample file: {file_path}")
                continue

            ds = Dataset(
                name=spec['name'],
                source_name=spec['source_name'],
                source_type=spec['source_type'],
                description=spec['description'],
                uploaded_by=analyst_user,
            )
            with open(file_path, 'rb') as fh:
                ds.file.save(spec['filename'], File(fh), save=True)
            validate_dataset_file(ds)
            created_datasets.append(ds)

        if created_datasets and not any(d.harmonization_jobs.exists() for d in created_datasets):
            job = run_harmonization_pipeline(created_datasets, initiated_by=analyst_user)
            # Mark two sample conflicts as resolved for realistic dashboard analytics
            for conflict in DataConflict.objects.filter(harmonization_job=job, conflict_type='DUPLICATE_ID')[:1]:
                conflict.status = 'RESOLVED'
                conflict.resolution_notes = 'Merged duplicate municipal row during initial QA pass.'
                conflict.resolved_by = analyst_user
                conflict.resolved_at = timezone.now()
                conflict.save()

            self.stdout.write(self.style.SUCCESS(
                f"Seeded {len(created_datasets)} datasets and executed {job.job_code} "
                f"({job.consolidated_records} consolidated parcels)."
            ))
        else:
            self.stdout.write(self.style.SUCCESS('GeoSync demo data already initialized.'))
