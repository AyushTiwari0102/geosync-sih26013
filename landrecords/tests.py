"""Automated tests for LandParcel CRUD, search/filtering, conflict resolution, and GIS map API."""

import json
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import DataConflict, LandParcel


class LandRecordsAndConflictsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='records_officer', password='TestPassword@2026')
        self.client.force_login(self.user)
        self.parcel = LandParcel.objects.create(
            parcel_id='GS-TEST-500',
            survey_number='KH-500',
            land_area_sqm=450.0,
            land_use_type='Residential',
            latitude=31.2240,
            longitude=75.7700,
            ward_or_zone='Ward 01',
            verification_status='Conflict Flagged',
        )
        self.conflict = DataConflict.objects.create(
            parcel=self.parcel,
            parcel_identifier='GS-TEST-500',
            conflict_type='AREA_MISMATCH',
            severity='HIGH',
            description='Area differs by 15% across demo sources.',
            source_values_json={'Source A': 450.0, 'Source B': 520.0},
            status='OPEN',
        )

    def test_parcel_crud_and_search(self):
        # Search
        resp = self.client.get(reverse('landrecords:list'), {'q': 'GS-TEST-500'})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'GS-TEST-500')

        # Create
        create_resp = self.client.post(reverse('landrecords:create'), {
            'parcel_id': 'GS-TEST-501',
            'survey_number': 'KH-501',
            'land_area_sqm': 600.0,
            'land_use_type': 'Commercial',
            'latitude': 31.2250,
            'longitude': 75.7710,
            'ward_or_zone': 'Ward 02',
            'owner_reference': 'DEMO-501',
            'verification_status': 'Pending Review',
        })
        self.assertEqual(create_resp.status_code, 302)
        self.assertTrue(LandParcel.objects.filter(parcel_id='GS-TEST-501').exists())

        # Edit
        edit_resp = self.client.post(reverse('landrecords:edit', args=[self.parcel.pk]), {
            'parcel_id': 'GS-TEST-500',
            'survey_number': 'KH-500/REV',
            'land_area_sqm': 460.0,
            'land_use_type': 'Residential',
            'latitude': 31.2240,
            'longitude': 75.7700,
            'ward_or_zone': 'Ward 01',
            'owner_reference': '',
            'verification_status': 'Conflict Flagged',
        })
        self.assertEqual(edit_resp.status_code, 302)
        self.parcel.refresh_from_db()
        self.assertEqual(self.parcel.survey_number, 'KH-500/REV')

    def test_conflict_resolution_updates_parcel_status(self):
        resp = self.client.post(reverse('landrecords:conflict_resolve', args=[self.conflict.pk]), {
            'status': 'RESOLVED',
            'resolution_notes': 'Verified area using demo spatial polygon.',
        })
        self.assertRedirects(resp, reverse('landrecords:conflicts'))
        self.conflict.refresh_from_db()
        self.parcel.refresh_from_db()
        self.assertEqual(self.conflict.status, 'RESOLVED')
        self.assertEqual(self.conflict.resolved_by, self.user)
        self.assertEqual(self.parcel.verification_status, 'Manually Verified')

    def test_gis_map_view_and_geojson_api(self):
        map_resp = self.client.get(reverse('landrecords:map'))
        self.assertEqual(map_resp.status_code, 200)

        api_resp = self.client.get(reverse('landrecords:geojson_api'))
        self.assertEqual(api_resp.status_code, 200)
        payload = json.loads(api_resp.content.decode('utf-8'))
        self.assertEqual(payload['type'], 'FeatureCollection')
        self.assertEqual(len(payload['features']), 1)
        self.assertEqual(payload['features'][0]['properties']['parcel_id'], 'GS-TEST-500')
