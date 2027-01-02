# Washington, DC 311 Service Request Sentinel (2025 – 2026)

> [!NOTE]
> The technical documentation in this repository's Markdown files (`README.md`, `Agents.md`) is structured for automated agents, indexing, and technical architecture reference. The interactive analyses, spatial visualizations, and sortable matrices are published on the rendered site:
> - **[Project Hub & Specific Request Trend Explorer (`index.html`)](https://zach.online/311-sentinel/)** ([GitHub Pages](https://zacheadams.github.io/dc-311-sentinel/))
> - **[Trends & Geographic Subset Monitor (`tables.html`)](https://zach.online/311-sentinel/tables.html)** ([GitHub Pages](https://zacheadams.github.io/dc-311-sentinel/tables.html))
> - **[Interactive Spatial Choropleth Map (`map.html`)](https://zach.online/311-sentinel/map.html)** ([GitHub Pages](https://zacheadams.github.io/dc-311-sentinel/map.html))
> - **[Scorecards & Repeat Hotspots (`other.html`)](https://zach.online/311-sentinel/other.html)** ([GitHub Pages](https://zacheadams.github.io/dc-311-sentinel/other.html))

An open spatial and operational intelligence platform evaluating Washington, DC 311 service requests across **2025 (`440,538` valid non-test requests)** and **2026 YTD (`487,553` non-test requests through December 12, 2026)** (plus `238` excluded admin test rows retained raw in `data/warehouse.duckdb`).

---

## Executive Snapshot (Through 2026-12-12)

- **2026 YTD Requests (Jan 1 – Dec 12, 2026):** **487,553** vs. **425,905** in the same period of 2025 (**+14.5% YoY**).
- **Recent 30-Day Volume (Nov 13 – Dec 12, 2026):** **36,647** vs. **26,909** in the same 30 days of 2025 (**+36.2% YoY**).
- **Overdue-Adjusted On-Time SLA Compliance:** **85.2%** in 2026 YTD vs. **88.1%** in same-period 2025 (**-2.9 pp**), with **17,832** open requests in the 2026 backlog and median resolution of **68.6h** (vs. **70.0h** in 2025 YTD).
- **Geographic Hierarchy:** Full 100.0% spatial assignment across all 8 Wards, 46 ANCs (preserving multi-ward ANCs `3/4G` across Wards 3 & 4 and `8F` across Wards 6 & 8), and 345 SMDs.

*For live service-level leaderboards, emerging surges, corridor hotspots, and interactive filters, view the compiled dashboards (`map.html`, `tables.html`, and `other.html`).*

---

## Local Setup & Pipeline Execution

```bash
# Create virtual environment and install analytical dependencies (duckdb, pyarrow)
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# Run the full pipeline (fetches boundaries, daily weather, and 2025-2026 311 data,
# builds data/warehouse.duckdb, computes JSON artifacts, and compiles HTML pages)
.venv/bin/python scripts/update_pipeline.py

# Rebuild warehouse, JSON, web lazy chunks, and HTML from local Parquet without network calls
.venv/bin/python scripts/update_pipeline.py --skip-fetch

# Also rebuild sibling dc-missed-collections from the updated warehouse
.venv/bin/python scripts/update_pipeline.py --skip-fetch --with-missed-collections

# Run full refetch when healing historical edits on ArcGIS
.venv/bin/python scripts/fetch_311_data.py --full

# Opt-in manual Wrangler fallback deploy to sibling zach-online (requires CLOUDFLARE_ACCOUNT_ID env var;
# standard production deploys push updated thought timestamps to zach-online main for GitHub Actions Direct Upload)
.venv/bin/python scripts/update_pipeline.py --deploy

# Run unit and data integrity test suite
.venv/bin/python -m unittest discover -s tests -v

# Sync raw Parquet and DuckDB warehouse with personal Google Drive (via rclone)
.venv/bin/python scripts/sync_gdrive.py push
.venv/bin/python scripts/sync_gdrive.py pull
.venv/bin/python scripts/sync_gdrive.py status

# Run full pipeline and automatically sync to Google Drive
.venv/bin/python scripts/update_pipeline.py --sync-gdrive

# Start local web server
python3 -m http.server 8000
```

---

## Data Storage & Backup

The repository uses a three-tier storage layout so large raw/analytical files stay out of Git while compiled site artifacts remain version-controlled:

1. **Raw Parquet (`data/raw/`, gitignored):** `sr_2025.parquet`, `sr_2026.parquet`, `dc_weather_daily.parquet`, and `fetch_manifest.json`, written with `pyarrow` by `scripts/fetch_311_data.py` and `scripts/fetch_weather.py`.
2. **Analytical Warehouse (`data/warehouse.duckdb`, gitignored):** Local DuckDB database (`duckdb>=2.0.0,<3.0.0`) rebuilt from `data/raw/`, GeoJSON boundaries (`dc_ancs.geojson`, `dc_wards.geojson`, `dc_smds.geojson`), and `data/config.json` by `scripts/build_warehouse.py`.
3. **Committed Site Artifacts (`data/*.json`, `data/web/*.json`, `*.html`):** Generated from `data/warehouse.duckdb` by `scripts/analyze_311.py` and the `scripts/build_*_page.py` scripts (`data/web/` stores lazy-loaded ANC and SMD GeoJSON/stats chunks for `map.html` and `tables.html`).
4. **Shared Library (`dc_shared/`):** Atomic writes (`io_utils.py`), spatial/ANC sorting & GeoJSON slimming (`spatial_utils.py`), shared config (`config.py`), UI/theme/script-JSON helpers (`ui_helpers.py`), and opt-in `zach-online` deployment (`deploy.py`) consumed by both this repo and `dc-missed-collections`.

### Remote Backup & New Machine Setup (`rclone`)
- `scripts/sync_gdrive.py` syncs `data/raw/` and `data/warehouse.duckdb` with `gdrive:dc-311-sentinel` via `rclone`.
- **On a new machine:** Run `.venv/bin/python scripts/sync_gdrive.py pull` to restore `data/raw/` and `data/warehouse.duckdb` before running `scripts/update_pipeline.py` incrementally (otherwise `scripts/update_pipeline.py --full` will re-download all 2025–2026 records from Open Data DC and rebuild the warehouse).
- **OAuth `client_id` requirement:** Configure the `gdrive:` remote in `rclone` with your own Google Cloud OAuth `client_id` and `client_secret` (rclone's shared Google Drive `client_id` is being retired in 2026). If your Google Cloud OAuth consent screen is in **Testing** mode, add your Google account under **Test users** (or click **Publish App** to avoid 7-day refresh token expiration).
