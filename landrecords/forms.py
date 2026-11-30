"""Forms for LandParcel CRUD operations and DataConflict resolution."""

from django import forms
from .models import DataConflict, LandParcel


class LandParcelForm(forms.ModelForm):
    """ModelForm for creating or updating a consolidated land parcel record."""

    class Meta:
        model = LandParcel
        fields = (
            'parcel_id',
            'survey_number',
            'land_area_sqm',
            'land_use_type',
            'latitude',
            'longitude',
            'ward_or_zone',
            'owner_reference',
            'source_dataset',
            'verification_status',
        )
        widgets = {
            'parcel_id': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g., GS-PHG-101'}),
            'survey_number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g., KH-45/2'}),
            'land_area_sqm': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0'}),
            'land_use_type': forms.Select(attrs={'class': 'form-select'}),
            'latitude': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.000001'}),
            'longitude': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.000001'}),
            'ward_or_zone': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g., Ward 04 - Central'}),
            'owner_reference': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Synthetic Ref ID'}),
            'source_dataset': forms.Select(attrs={'class': 'form-select'}),
            'verification_status': forms.Select(attrs={'class': 'form-select'}),
        }

    def clean_latitude(self):
        lat = self.cleaned_data.get('latitude')
        if lat is not None and not (-90.0 <= lat <= 90.0):
            raise forms.ValidationError('Latitude must be between -90 and 90 degrees.')
        return lat

    def clean_longitude(self):
        lon = self.cleaned_data.get('longitude')
        if lon is not None and not (-180.0 <= lon <= 180.0):
            raise forms.ValidationError('Longitude must be between -180 and 180 degrees.')
        return lon

    def clean_land_area_sqm(self):
        area = self.cleaned_data.get('land_area_sqm')
        if area is not None and area <= 0:
            raise forms.ValidationError('Land area must be greater than zero square meters.')
        return area


class ConflictResolutionForm(forms.ModelForm):
    """Form for reviewing and resolving flagged geospatial or attribute conflicts."""

    class Meta:
        model = DataConflict
        fields = ('status', 'resolution_notes')
        widgets = {
            'status': forms.Select(attrs={'class': 'form-select'}),
            'resolution_notes': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Document verification decision (note: technical harmonization only, not legal title verification)...',
            }),
        }
