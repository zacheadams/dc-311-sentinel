# Repository Standards & Agent Instructions

This document codifies development standards, operational conventions, and architectural guidelines for automated agents and developers contributing to `dc-311-sentinel`.

---

## 1. Strict No-Emoji Standard

- **No Emojis Anywhere**: Absolutely no emojis may be used anywhere in the codebase or application.
  - No emojis in HTML markup, navigation bars, buttons, page titles, section headings, or tooltips.
  - No emojis in Chart.js legends, axis titles, or tooltips.
  - No emojis in Python script strings, log outputs, or error messages.
  - No emojis in documentation (`README.md`, `Agents.md`, markdown artifacts), commit messages, or PR descriptions.
- **Iconography**: Use clean, semantic text labels, standard typography, or inline SVG icons when visual indicators are needed.

---

## 2. Typography & Lo-Fi Monochrome Design

- **Primary Monospace Font**:
  - The primary typeface for all applications (`index.html`, `tables.html`, `map.html`, `other.html`) must be `IBM Plex Mono`.
  - Body text, navigation elements, KPI cards, buttons, dropdowns, inputs, data tables, and chart labels must use monospace typography.
- **Lo-Fi Black & White Aesthetic**:
  - A clean, technical, lo-fi aesthetic with 1px borders and high contrast.
  - Browser-default light/dark mode detected via `prefers-color-scheme` with manual toggle button in navigation (`Theme: Light` / `Theme: Dark`) persisted in `localStorage`.
- **Button & Control Border Radius**:
  - Buttons, inputs, badges, cards, table containers, and interactive toggles must use slightly beveled 2px border radius (`border-radius: 2px;`) to avoid excessively rounded aesthetics while maintaining crisp technical styling.
- **Geographic Column Hierarchy in Tables**:
  - Across all data tables and exports, columns representing geographic jurisdictions must strictly follow: **Ward goes before ANC** (e.g. `Ward` -> `Councilmember` -> `ANC`).

---

## 3. Map Cartography & Single-Hue Choropleths

- **Local Basemap Tiles (`tiles/light/` & `tiles/blacklite/`)**:
  - Basemap tiles are Stamen Toner, stored locally in `tiles/light/{z}/{x}/{y}.png` and `tiles/blacklite/{z}/{x}/{y}.png` for Zooms 11 through 17.
- **Direct-to-Dark / Single-Hue & Colorblind-Safe Choropleths**:
  - Choropleth fills use colorblind-safe single-hue intensity gradients (Blues for volume, Purples for Location Quotient, Ambers for open backlog) and diverging Blue-Grey-Orange ramps for YoY % changes.
- **Permanent Ward Boundaries**:
  - Ward boundaries remain visible on the map with crisp contrast and dotted black/white outlines (`#000000` light / `#ffffff` dark, `dashArray: '2, 5'`).

---

## 4. Vendored Third-Party Dependencies

- **Local Storage (`assets/vendor/`)**: All client-side JavaScript and CSS libraries are stored locally in `assets/vendor/`:
  - `Leaflet` (v1.9.4): Mapping engine (`assets/vendor/leaflet/`)
  - `Chart.js` (v4.4.1): Charting library (`assets/vendor/chartjs/`)
  - `jsPDF` (v2.5.1): Client-side PDF generation (`assets/vendor/jspdf/`)
  - `html2canvas` (v1.4.1): Canvas capture for static exports (`assets/vendor/html2canvas/`)
  - `jsPDF-AutoTable` (v3.8.2): Table formatting for PDF exports (`assets/vendor/jspdf-autotable/`)

---

## 5. Paper Standards & Clean UI

- **US Letter Under the Hood**: All exportable reports, printable views, and generated PDFs conform strictly to US Letter (`8.5 in x 11.0 in`, `letter` format in jsPDF, `@page { size: letter; }` in print CSS).
- **Bidirectional Sortable Tables**: All data tables support ascending and descending sorting on every column, with rank numbers omitted so sorting remains clean.

---

## 6. Data Warehouse & Analytical Architecture

- **Three-Tier Storage (Parquet + DuckDB + JSON):**
  - Raw 2025 and 2026 311 service requests (including `DETAILS`) and daily weather records are stored as Zstandard-compressed Parquet in `data/raw/` (gitignored) via `pyarrow`.
  - `scripts/build_warehouse.py` compiles `data/raw/`, GeoJSON boundaries, and `data/config.json` into `data/warehouse.duckdb` (gitignored, `duckdb>=2.0.0,<3.0.0`).
  - `scripts/analyze_311.py` queries `data/warehouse.duckdb` read-only to emit committed JSON artifacts (`data/summary_top.json`, `data/geography_stats.json`, `data/emerging_issues.json`, `data/operational_patterns.json`) consumed by the static HTML builders.
  - `scripts/build_map_page.py` and `scripts/build_trends_page.py` write compact lazy-loaded geographic chunks into `data/web/` (`ancs_geo.json`, `ancs_stats.json`, `smds_geo.json`, `smds_stats.json`, `trends_wards.json`, `trends_ancs.json`, `trends_smds.json`) to keep initial HTML payloads lightweight.
- **Shared Package (`dc_shared/`):**
  - Reusable atomic I/O (`io_utils.py`), spatial/ANC utilities (`spatial_utils.py`), config loaders (`config.py`), UI/theme/JSON helpers (`ui_helpers.py`), and opt-in `zach-online` deploy helpers (`deploy.py` — `update_thought_timestamp` for GitHub Actions deploys on push to `main`, plus an explicit `--deploy` local Wrangler fallback requiring `CLOUDFLARE_ACCOUNT_ID`) live in `dc_shared/` and are imported by both `dc-311-sentinel` and sibling `dc-missed-collections`.
- **Automated Verification (`tests/`):**
  - Run `.venv/bin/python -m unittest discover -s tests -v` to verify spatial logic, offline pipeline regressions, HTML/JSON contracts, payload sizes, and strict zero-emoji compliance.
- **Remote Backup (`rclone`):** `scripts/sync_gdrive.py` syncs `data/raw/` and `data/warehouse.duckdb` to/from `gdrive:dc-311-sentinel` (`push` / `pull` / `status`), requiring a personal Google Cloud OAuth `client_id` configured in `rclone`.
- **Specific Service Query Granularity**: All individual `SERVICECODE` / `SERVICECODEDESCRIPTION` trends are tracked alongside category family rollups.
- **Seasonality & Acceleration Controls**: Emerging issue detection evaluates YTD same-period YoY and recent 30-day YoY acceleration (excluding any 90-day window).
