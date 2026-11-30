"""Automated tests for user registration, login, session management, and protected views."""

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import UserProfile


class AccountsAuthTests(TestCase):
    def test_registration_creates_user_and_profile(self):
        response = self.client.post(reverse('accounts:register'), {
            'username': 'test_analyst',
            'first_name': 'Test',
            'last_name': 'Analyst',
            'email': 'test_analyst@geosync.local',
            'role': 'GIS Analyst',
            'department': 'Urban GIS Unit',
            'password1': 'StrongPass@2026',
            'password2': 'StrongPass@2026',
        })
        self.assertRedirects(response, reverse('dashboard:index'))
        user = User.objects.get(username='test_analyst')
        self.assertEqual(user.profile.role, 'GIS Analyst')
        self.assertEqual(self.client.session.get('user_role'), 'GIS Analyst')

    def test_login_and_logout_flow(self):
        User.objects.create_user(username='officer1', password='OfficerPassword@1')
        login_resp = self.client.post(reverse('accounts:login'), {
            'username': 'officer1',
            'password': 'OfficerPassword@1',
            'remember_me': True,
        })
        self.assertRedirects(login_resp, reverse('dashboard:index'))
        self.assertIn('geosync_last_operator', login_resp.cookies)

        logout_resp = self.client.get(reverse('accounts:logout'))
        self.assertRedirects(logout_resp, reverse('dashboard:home'))

    def test_protected_views_redirect_anonymous_users(self):
        protected_urls = [
            reverse('dashboard:index'),
            reverse('dashboard:reports'),
            reverse('datasets:list'),
            reverse('datasets:upload'),
            reverse('datasets:harmonize'),
            reverse('landrecords:list'),
            reverse('landrecords:conflicts'),
            reverse('landrecords:map'),
        ]
        for url in protected_urls:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 302)
            self.assertIn('/accounts/login/', resp.url)
