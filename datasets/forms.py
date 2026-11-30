"""Forms for uploading and validating geospatial CSV and GeoJSON datasets."""

from pathlib import Path
from django import forms
from .models import Dataset


class DatasetUploadForm(forms.ModelForm):
    """Form for ingesting multi-source CSV or GeoJSON land record files."""

    class Meta:
        model = Dataset
        fields = ('name', 'source_name', 'source_type', 'file', 'description')
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g., Ward 14 Municipal Cadastre (Sample)',
            }),
            'source_name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g., Municipal Corporation Survey',
            }),
            'source_type': forms.Select(attrs={'class': 'form-select'}),
            'file': forms.FileInput(attrs={
                'class': 'form-control',
                'accept': '.csv,.geojson,.json',
            }),
            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Brief notes on dataset origin, coordinate reference, and demonstration scope...',
            }),
        }

    def clean(self):
        cleaned = super().clean()
        uploaded_file = cleaned.get('file')
        source_type = cleaned.get('source_type')

        if uploaded_file:
            ext = Path(uploaded_file.name).suffix.lower()
            if ext not in ('.csv', '.geojson', '.json'):
                self.add_error('file', 'Only .csv, .geojson, or .json files are supported.')
            elif source_type == 'CSV' and ext != '.csv':
                self.add_error('source_type', 'Selected source type is CSV, but the uploaded file is not a .csv file.')
            elif source_type == 'GEOJSON' and ext not in ('.geojson', '.json'):
                self.add_error('source_type', 'Selected source type is GeoJSON, but the uploaded file is not .geojson or .json.')

            if uploaded_file.size > 10 * 1024 * 1024:
                self.add_error('file', 'Dataset file size must not exceed 10 MB.')

        return cleaned
