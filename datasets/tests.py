"""Automated tests for dataset upload, validation, preview, harmonization engine, and exports."""

import json
import tempfile
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from landrecords.models import DataConflict, LandParcel
from .models import Dataset, HarmonizationJob


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class DatasetHarmonizationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='gis_tester', password='TestPassword@2026')
        self.client.force_login(self.user)

    def test_upload_validation_and_preview(self):
        csv_content = (
            b"plot_id,survey_no,area_sqft,zone_type,lat,lng\n"
            b"P-001,KH-1,1076.39,RES,31.2241,75.7685\n"
            b"P-002,KH-2,2152.78,COMM,31.2245,75.7690\n"
        )
        uploaded = SimpleUploadedFile('sample_test.csv', csv_content, content_type='text/csv')
        resp = self.client.post(reverse('datasets:upload'), {
            'name': 'Unit Test CSV',
            'source_name': 'Test Municipal Survey',
            'source_type': 'CSV',
            'file': uploaded,
            'description': 'Automated test upload',
        })
        ds = Dataset.objects.get(name='Unit Test CSV')
        self.assertRedirects(resp, reverse('datasets:preview', args=[ds.pk]))
        self.assertEqual(ds.status, 'VALIDATED')
        self.assertEqual(ds.record_count, 2)

        preview_resp = self.client.get(reverse('datasets:preview', args=[ds.pk]))
        self.assertEqual(preview_resp.status_code, 200)
        self.assertContains(preview_resp, 'P-001')

    def test_file_extension_mismatch_validation_error(self):
        uploaded = SimpleUploadedFile('wrong.csv', b"a,b\n1,2\n", content_type='text/csv')
        resp = self.client.post(reverse('datasets:upload'), {
            'name': 'Bad Format Test',
            'source_name': 'Test Source',
            'source_type': 'GEOJSON',
            'file': uploaded,
        })
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Dataset.objects.filter(name='Bad Format Test').exists())

    def test_harmonization_pipeline_duplicates_conflicts_and_exports(self):
        csv1 = SimpleUploadedFile(
            'src1.csv',
            b"parcel_id,survey_no,area_sqm,land_use,lat,lon\n"
            b"GS-1,S-1,500,Residential,31.224,75.768\n"
            b"GS-1,S-1,500,Residential,31.224,75.768\n"
            b"GS-2,S-2,400,Commercial,31.225,75.769\n",
            content_type='text/csv',
        )
        geojson2 = SimpleUploadedFile(
            'src2.geojson',
            json.dumps({
                'type': 'FeatureCollection',
                'features': [
                    {
                        'type': 'Feature',
                        'properties': {'ulpin': 'GS-2', 'survey_id': 'S-2', 'area_sqm': 750, 'category': 'Residential'},
                        'geometry': {
                            'type': 'Polygon',
                            'coordinates': [[[75.7688, 31.2248], [75.7692, 31.2248], [75.7692, 31.2252], [75.7688, 31.2252], [75.7688, 31.2248]]],
                        },
                    }
                ],
            }).encode('utf-8'),
            content_type='application/geo+json',
        )

        self.client.post(reverse('datasets:upload'), {
            'name': 'Source One', 'source_name': 'Source A', 'source_type': 'CSV', 'file': csv1,
        })
        self.client.post(reverse('datasets:upload'), {
            'name': 'Source Two', 'source_name': 'Source B', 'source_type': 'GEOJSON', 'file': geojson2,
        })

        ids = list(Dataset.objects.values_list('id', flat=True))
        resp = self.client.post(reverse('datasets:harmonize'), {'dataset_ids': ids})
        self.assertEqual(resp.status_code, 302)

        job = HarmonizationJob.objects.first()
        self.assertIsNotNone(job)
        self.assertEqual(job.total_original_records, 4)
        self.assertEqual(job.consolidated_records, 2)
        self.assertGreaterEqual(job.duplicate_records, 2)
        self.assertTrue(DataConflict.objects.filter(conflict_type='DUPLICATE_ID', parcel_identifier='GS-1').exists())
        self.assertTrue(DataConflict.objects.filter(conflict_type='AREA_MISMATCH', parcel_identifier='GS-2').exists())
        self.assertTrue(DataConflict.objects.filter(conflict_type='SOURCE_CONFLICT', parcel_identifier='GS-2').exists())
        self.assertEqual(LandParcel.objects.count(), 2)

        # CSV & GeoJSON Export
        csv_resp = self.client.get(reverse('datasets:export_csv'))
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn('text/csv', csv_resp['Content-Type'])
        self.assertIn(b'GS-1', csv_resp.content)

        geo_resp = self.client.get(reverse('datasets:export_geojson'))
        self.assertEqual(geo_resp.status_code, 200)
        exported_json = json.loads(geo_resp.content.decode('utf-8'))
        self.assertEqual(exported_json['type'], 'FeatureCollection')
        self.assertEqual(len(exported_json['features']), 2)
