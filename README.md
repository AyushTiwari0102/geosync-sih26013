# GeoSync — Intelligent Geospatial Data Harmonization System

**Problem Statement ID:** SIH26013 (Ministry of Rural Development — Academic Prototype)  
**Course:** INT253 — Web Development in Python Using Django  
**Institution:** School of Computer Science and Engineering, Lovely Professional University, Phagwara, Punjab, India  
**Academic Session:** 2026–27  
**Student:** Ayush Tiwari (Reg. No.: 12319892)  
**Faculty Guide:** Lalit Verma  

> **Academic & Data Disclaimer:** GeoSync is an academic software prototype built for INT253 and SIH26013 demonstration. All datasets, parcel records, and coordinates are synthetic sample data. This system does not integrate with official government portals and does not verify legal land ownership.

---

## Key Modules Implemented

1. **Public Home Page**: Project introduction, SIH26013 overview, module highlights, workflow walkthrough, and login/registration entry points.
2. **Role-Based Authentication (`accounts`)**: Registration, login, logout, session persistence, cookie hints, and operator profile management (`GIS Analyst`, `Land Records Officer`, `Data Reviewer`, `Administrator`).
3. **Operations Dashboard (`dashboard`)**: Live KPI counters from SQLite, Chart.js land-use & dataset volume charts, Leaflet.js map preview, and recent processing logs.
4. **Dataset Ingestion & Preview (`datasets`)**: Upload `.csv` and `.geojson` files with validation, automatic column alias detection, and 25-row tabular preview.
5. **Geospatial Harmonization Engine (`datasets/harmonizer.py`)**: Pandas-powered schema normalization, unit conversion (`sq. ft.` / `acres` / `hectares` → `m²`), coordinate validation, GeoJSON centroid extraction, intra/inter-source duplicate checks, and cross-source conflict detection.
6. **Conflict Detection & Resolution (`landrecords`)**: Inspect `DUPLICATE_ID`, `MISSING_VALUE`, `INVALID_COORDINATE`, `AREA_MISMATCH`, `SOURCE_CONFLICT`, and `MISSING_BOUNDARY` flags side-by-side and record technical resolutions.
7. **Land Records Registry (`landrecords`)**: Full CRUD, search, filtering, and pagination over consolidated `LandParcel` records.
8. **Interactive GIS Map (`landrecords/map/`)**: Leaflet.js + OpenStreetMap multi-layer map with polygon boundaries, point markers, popups, layer toggles, and legend.
9. **Harmonization Results & Exports**: Standardized CSV and GeoJSON exports.
10. **Reports & Analytics**: Multi-chart Chart.js analytics and downloadable CSV processing audit reports.
11. **Django Admin**: Full backend administration console at `/admin/`.

---

## Installation & Execution

```bash
# 1. Navigate to project root
cd GEOSYNC_PROJECT

# 2. Create and activate virtual environment
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Run database checks and migrations
python manage.py check
python manage.py makemigrations
python manage.py migrate

# 5. Seed synthetic demonstration datasets and demo accounts
python manage.py seed_demo

# 6. Run automated test suite
python manage.py test

# 7. Launch development server
python manage.py runserver
```

Open `http://127.0.0.1:8000/` in your browser.

### Demo Credentials
- **GIS Analyst:** `ayush_gis` / `GeoSync@2026`
- **Administrator:** `admin` / `GeoSyncAdmin@2026`
