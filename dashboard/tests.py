"""Automated tests for home page, dashboard, reports, downloads, and Django admin."""

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse


class DashboardAndAdminTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            username='admin_test',
            email='admin@geosync.local',
            password='AdminPassword@2026',
        )

    def test_home_page_publicly_accessible(self):
        resp = self.client.get(reverse('dashboard:home'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'SIH26013')
        self.assertContains(resp, 'GeoSync')

    def test_dashboard_reports_and_admin_accessible_when_authenticated(self):
        self.client.force_login(self.admin)

        dash_resp = self.client.get(reverse('dashboard:index'))
        self.assertEqual(dash_resp.status_code, 200)

        rep_resp = self.client.get(reverse('dashboard:reports'))
        self.assertEqual(rep_resp.status_code, 200)

        dl_resp = self.client.get(reverse('dashboard:download_report'))
        self.assertEqual(dl_resp.status_code, 200)
        self.assertIn('text/csv', dl_resp['Content-Type'])

        admin_resp = self.client.get('/admin/')
        self.assertEqual(admin_resp.status_code, 200)
