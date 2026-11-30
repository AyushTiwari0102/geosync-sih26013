"""Models for user roles and profile metadata in GeoSync."""

from django.contrib.auth.models import User
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver


class UserProfile(models.Model):
    """Stores operational role and department information for each GeoSync user."""

    ROLE_CHOICES = [
        ('GIS Analyst', 'GIS Analyst'),
        ('Land Records Officer', 'Land Records Officer'),
        ('Data Reviewer', 'Data Reviewer'),
        ('Administrator', 'Administrator'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=40, choices=ROLE_CHOICES, default='GIS Analyst')
    department = models.CharField(max_length=120, default='Urban Land Management Division')
    organization = models.CharField(max_length=120, default='Municipal GIS Cell (Demo)')
    phone = models.CharField(max_length=20, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'User Profile'
        verbose_name_plural = 'User Profiles'

    def __str__(self):
        return f"{self.user.username} ({self.role})"


@receiver(post_save, sender=User)
def ensure_user_profile(sender, instance, created, **kwargs):
    """Automatically creates a UserProfile whenever a new User is registered."""
    if created:
        default_role = 'Administrator' if instance.is_superuser else 'GIS Analyst'
        UserProfile.objects.get_or_create(user=instance, defaults={'role': default_role})
