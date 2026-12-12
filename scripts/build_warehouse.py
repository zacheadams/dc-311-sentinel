#!/usr/bin/env python3
"""
Build the analytical DuckDB warehouse (data/warehouse.duckdb) from raw 2025 and 2026
311 service request Parquet files, joining:
- 2023 ANC and 2022 Ward spatial boundaries via bounding-box-indexed point-in-polygon
- Service category family taxonomy from data/config.json
- Daily DC weather observations (rain, snow, temperature, and 3-day rolling totals)

Strictly adheres to:
- Strictly zero emojis across code, logs, and outputs
"""

import json
import os
import re
import sys
import time
from collections import defaultdict

import duckdb
import pyarrow as pa

from spatial_utils import get_bbox, get_poly_rings_list, is_point_in_poly

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from dc_shared.config import load_sentinel_config
RAW_2025 = os.path.join(BASE_DIR, "data", "raw", "sr_2025.parquet")
RAW_2026 = os.path.join(BASE_DIR, "data", "raw", "sr_2026.parquet")
RAW_WEATHER = os.path.join(BASE_DIR, "data", "raw", "dc_weather_daily.parquet")
WAREHOUSE_DB = os.path.join(BASE_DIR, "data", "warehouse.duckdb")
ANC_GEOJSON = os.path.join(BASE_DIR, "data", "dc_ancs.geojson")
WARD_GEOJSON = os.path.join(BASE_DIR, "data", "dc_wards.geojson")
SMD_GEOJSON = os.path.join(BASE_DIR, "data", "dc_smds.geojson")
CONFIG_JSON = os.path.join(BASE_DIR, "data", "config.json")


def load_polygon_index(geojson_path, id_field):
    with open(geojson_path, "r", encoding="utf-8") as f:
        gj = json.load(f)

    items = []
    for feat in gj.get("features", []):
        props = feat.get("properties", {})
        poly_id = str(props.get(id_field, "")).strip()
        rings_list = get_poly_rings_list(feat.get("geometry", {}))
        if not poly_id or not rings_list:
            continue
        bbox = get_bbox(rings_list)
        items.append((poly_id, bbox, rings_list))

    # Build a 0.01-degree (~1km) grid index for fast candidate lookup
    grid = defaultdict(list)
    for item in items:
        poly_id, (min_x, min_y, max_x, max_y), rings_list = item
        gx0 = int(min_x * 100)
        gx1 = int(max_x * 100)
        gy0 = int(min_y * 100)
        gy1 = int(max_y * 100)
        for gx in range(gx0, gx1 + 1):
            for gy in range(gy0, gy1 + 1):
                grid[(gx, gy)].append(item)

    return items, grid


def lookup_polygon(lon, lat, grid, all_items):
    cell = (int(lon * 100), int(lat * 100))
    candidates = grid.get(cell, all_items)
    for poly_id, (min_x, min_y, max_x, max_y), rings_list in candidates:
        if min_x <= lon <= max_x and min_y <= lat <= max_y:
            for poly_rings in rings_list:
                if is_point_in_poly(lon, lat, poly_rings):
                    return poly_id
    return None


def is_admin_test_code(code: str, desc: str = "") -> bool:
    if not code:
        return False
    if code in {"Test01", "SAMPLE", "TEST", "zTest1", "S0081"}:
        return True
    lower_code = str(code).lower()
    lower_desc = str(desc or "").lower()
    if lower_code.startswith("ztest") or lower_code.startswith("test"):
        return True
    if "do not use" in lower_desc:
        return True
    return False


def classify_service_category(desc, rules):
    if not desc:
        return "Government Info & Admin"
    desc_lower = desc.lower()
    for rule in rules:
        for kw in rule["keywords"]:
            if kw.lower() in desc_lower:
                return rule["category"]
    return "Government Info & Admin"


def build_warehouse():
    t0 = time.time()
    for path in (RAW_2025, RAW_2026, RAW_WEATHER, ANC_GEOJSON, WARD_GEOJSON, SMD_GEOJSON, CONFIG_JSON):
        if not os.path.exists(path):
            raise FileNotFoundError(f"Required input file missing: {path}")

    config = load_sentinel_config(BASE_DIR)
    category_rules = config.get("category_rules", [])
    active_years = config.get("years_config", {}).get("active_display_years", [2025, 2026])
    active_years_sql = ", ".join(str(int(y)) for y in active_years)

    tmp_db = WAREHOUSE_DB + ".tmp"
    for candidate in (tmp_db, tmp_db + ".wal"):
        if os.path.exists(candidate):
            os.remove(candidate)

    con = duckdb.connect(tmp_db)
    try:
        con.execute("SET TimeZone='America/New_York';")

        print("Loading raw 2025 and 2026 Parquet files into DuckDB staging...")
        con.execute(
            """
            CREATE TABLE raw_requests AS
            SELECT * FROM read_parquet([?, ?], filename=true)
            WHERE ADDDATE IS NOT NULL
            QUALIFY ROW_NUMBER() OVER (
                PARTITION BY COALESCE(SERVICEREQUESTID, filename || ':' || CAST(OBJECTID AS VARCHAR))
                ORDER BY COALESCE(EDITED, ADDDATE) DESC, OBJECTID DESC
            ) = 1
            """,
            [RAW_2025, RAW_2026],
        )
        raw_count = con.execute("SELECT COUNT(*) FROM raw_requests").fetchone()[0]
        print(f"Loaded {raw_count:,} deduplicated service requests.")

        # Build canonical 1-to-1 category lookup per service_code (latest/most frequent description)
        code_desc_counts = con.execute(
            """
            SELECT
                COALESCE(SERVICECODE, 'UNKNOWN') AS service_code,
                COALESCE(SERVICECODEDESCRIPTION, 'Unknown Service Request') AS service_desc,
                MAX(ADDDATE) AS max_add_ms,
                COUNT(*) AS cnt
            FROM raw_requests
            GROUP BY 1, 2
            ORDER BY 1, max_add_ms DESC, cnt DESC
            """
        ).fetchall()

        canonical_by_code = {}
        for scode, sdesc, _, _ in code_desc_counts:
            if scode not in canonical_by_code:
                canonical_by_code[scode] = (
                    classify_service_category(sdesc, category_rules),
                    is_admin_test_code(scode, sdesc),
                )
            elif is_admin_test_code(scode, sdesc):
                cat_existing, _ = canonical_by_code[scode]
                canonical_by_code[scode] = (cat_existing, True)

        cat_rows = [
            {"service_code": scode, "category": cat, "is_test_request": is_test}
            for scode, (cat, is_test) in canonical_by_code.items()
        ]
        cat_schema = pa.schema([
            ("service_code", pa.string()),
            ("category", pa.string()),
            ("is_test_request", pa.bool_()),
        ])
        cat_table = pa.Table.from_pylist(cat_rows, schema=cat_schema)
        con.register("cat_lookup_arrow", cat_table)
        con.execute("CREATE TABLE service_taxonomy AS SELECT * FROM cat_lookup_arrow")

        # Deduplicate coordinates at 6 decimal places (~0.1m) for exact ANC, SMD & Ward assignment
        print("Assigning 2023 ANC, SMD, and 2022 Ward boundaries to unique coordinate pairs...")
        anc_items, anc_grid = load_polygon_index(ANC_GEOJSON, "ANC_ID")
        smd_items, smd_grid = load_polygon_index(SMD_GEOJSON, "SMD_ID")
        ward_items, ward_grid = load_polygon_index(WARD_GEOJSON, "WARD")

        unique_coords = con.execute(
            """
            SELECT DISTINCT
                ROUND(LONGITUDE, 6) AS lon6,
                ROUND(LATITUDE, 6) AS lat6
            FROM raw_requests
            WHERE LONGITUDE IS NOT NULL
              AND LATITUDE IS NOT NULL
              AND LONGITUDE BETWEEN -77.15 AND -76.89
              AND LATITUDE BETWEEN 38.78 AND 39.01
            """
        ).fetchall()

        coord_rows = []
        for lon6, lat6 in unique_coords:
            anc_id = lookup_polygon(lon6, lat6, anc_grid, anc_items)
            smd_id = lookup_polygon(lon6, lat6, smd_grid, smd_items)
            ward_id = lookup_polygon(lon6, lat6, ward_grid, ward_items)
            if not ward_id and anc_id:
                m = re.match(r"^([1-8])", anc_id)
                if m:
                    ward_id = m.group(1)
            coord_rows.append({
                "lon6": lon6,
                "lat6": lat6,
                "spatial_anc": anc_id,
                "spatial_smd": smd_id,
                "spatial_ward": ward_id,
            })

        coord_schema = pa.schema([
            ("lon6", pa.float64()),
            ("lat6", pa.float64()),
            ("spatial_anc", pa.string()),
            ("spatial_smd", pa.string()),
            ("spatial_ward", pa.string()),
        ])
        coord_table = pa.Table.from_pylist(coord_rows, schema=coord_schema)
        con.register("coord_lookup_arrow", coord_table)
        con.execute("CREATE TABLE coord_lookup AS SELECT * FROM coord_lookup_arrow")
        print(f"Mapped {len(coord_rows):,} unique coordinate cells to ANC, SMD, and Ward polygons.")

        # Load daily weather table
        con.execute(
            """
            CREATE TABLE weather_daily AS
            SELECT
                CAST(date AS DATE) AS weather_date,
                temp_max_f,
                temp_min_f,
                temp_mean_f,
                precip_in,
                rain_in,
                snow_in,
                rain_3d_in,
                precip_3d_in,
                snow_3d_in,
                is_rainy_day,
                is_heavy_rain_day,
                is_snow_day,
                is_freeze_day,
                is_heat_day
            FROM read_parquet(?)
            """,
            [RAW_WEATHER],
        )

        # Create final enriched requests table
        print("Building enriched requests table in DuckDB...")
        con.execute(
            f"""
            CREATE TABLE requests AS
            WITH base AS (
                SELECT
                    r.OBJECTID AS object_id,
                    r.SERVICEREQUESTID AS service_request_id,
                    COALESCE(r.SERVICECODE, 'UNKNOWN') AS service_code,
                    COALESCE(r.SERVICECODEDESCRIPTION, 'Unknown Service Request') AS service_desc,
                    COALESCE(r.SERVICETYPECODEDESCRIPTION, 'Other') AS service_type_desc,
                    COALESCE(r.ORGANIZATIONACRONYM, 'UNKNOWN') AS agency,
                    COALESCE(r.SERVICECALLCOUNT, 1) AS call_count,
                    r.ADDDATE AS add_ms,
                    r.RESOLUTIONDATE AS resolution_ms,
                    timezone('America/New_York', to_timestamp(r.ADDDATE / 1000.0)) AS add_ts,
                    CAST(timezone('America/New_York', to_timestamp(r.ADDDATE / 1000.0)) AS DATE) AS add_date,
                    CASE WHEN r.RESOLUTIONDATE IS NOT NULL AND r.RESOLUTIONDATE > 0
                         THEN timezone('America/New_York', to_timestamp(r.RESOLUTIONDATE / 1000.0))
                         ELSE NULL END AS resolution_ts,
                    CASE WHEN r.SERVICEDUEDATE IS NOT NULL AND r.SERVICEDUEDATE > 0
                         THEN timezone('America/New_York', to_timestamp(r.SERVICEDUEDATE / 1000.0))
                         ELSE NULL END AS due_ts,
                    COALESCE(r.SERVICEORDERSTATUS, 'UNKNOWN') AS order_status,
                    COALESCE(r.STATUS_CODE, 'UNKNOWN') AS status_code,
                    COALESCE(r.PRIORITY, 'STANDARD') AS priority,
                    r.DETAILS AS details,
                    r.STREETADDRESS AS street_address,
                    r.ZIPCODE AS zipcode,
                    NULLIF( regexp_extract(COALESCE(r.WARD, ''), '([1-8])', 1), '' ) AS raw_ward,
                    r.LATITUDE AS latitude,
                    r.LONGITUDE AS longitude,
                    ROUND(r.LONGITUDE, 6) AS lon6,
                    ROUND(r.LATITUDE, 6) AS lat6,
                    r.MARADDRESSREPOSITORYID AS mar_id
                FROM raw_requests r
            ),
            cutoff AS (
                SELECT MAX(add_ts) AS cutoff_ts FROM base
            )
            SELECT
                b.object_id,
                b.service_request_id,
                b.service_code,
                b.service_desc,
                COALESCE(t.category, 'Government Info & Admin') AS category,
                COALESCE(t.is_test_request, FALSE) AS is_test_request,
                b.service_type_desc,
                b.agency,
                b.call_count,
                b.add_ts,
                b.add_date,
                EXTRACT(YEAR FROM b.add_date) AS req_year,
                EXTRACT(MONTH FROM b.add_date) AS req_month,
                EXTRACT(DAYOFYEAR FROM b.add_date) AS req_doy,
                EXTRACT(ISODOW FROM b.add_date) AS req_isodow,
                EXTRACT(HOUR FROM b.add_ts) AS req_hour,
                DATE_TRUNC('week', b.add_date) AS req_week,
                b.resolution_ts,
                b.due_ts,
                CASE
                    WHEN b.resolution_ms IS NOT NULL AND b.resolution_ms >= b.add_ms
                    THEN ROUND((b.resolution_ms - b.add_ms) / 3600000.0, 2)
                    ELSE NULL
                END AS resolution_hours,
                CASE
                    WHEN b.resolution_ts IS NOT NULL OR UPPER(b.status_code) IN ('CLOSED', 'RESOLVED') OR UPPER(b.order_status) LIKE 'CLOSED%'
                    THEN TRUE
                    ELSE FALSE
                END AS is_closed,
                CASE
                    WHEN b.due_ts IS NOT NULL AND b.resolution_ts IS NOT NULL AND b.resolution_ms >= b.add_ms
                    THEN (b.resolution_ts <= b.due_ts)
                    WHEN b.due_ts IS NOT NULL
                         AND NOT (b.resolution_ts IS NOT NULL OR UPPER(b.status_code) IN ('CLOSED', 'RESOLVED') OR UPPER(b.order_status) LIKE 'CLOSED%')
                         AND b.due_ts < cutoff.cutoff_ts
                    THEN FALSE
                    ELSE NULL
                END AS sla_met,
                b.order_status,
                b.status_code,
                b.priority,
                b.details,
                b.street_address,
                b.zipcode,
                COALESCE(c.spatial_ward, b.raw_ward) AS ward,
                c.spatial_anc AS anc,
                c.spatial_smd AS smd,
                b.latitude,
                b.longitude,
                b.mar_id,
                w.temp_max_f,
                w.temp_min_f,
                w.temp_mean_f,
                w.precip_in,
                w.rain_in,
                w.snow_in,
                w.rain_3d_in,
                w.precip_3d_in,
                w.snow_3d_in,
                w.is_rainy_day,
                w.is_heavy_rain_day,
                w.is_snow_day,
                w.is_freeze_day,
                w.is_heat_day
            FROM base b
            CROSS JOIN cutoff
            LEFT JOIN service_taxonomy t
              ON b.service_code = t.service_code
            LEFT JOIN coord_lookup c
              ON b.lon6 = c.lon6 AND b.lat6 = c.lat6
            LEFT JOIN weather_daily w
              ON b.add_date = w.weather_date
            WHERE EXTRACT(YEAR FROM b.add_date) IN ({active_years_sql})
            """
        )

        con.execute("DROP TABLE raw_requests")
        con.execute("DROP TABLE coord_lookup")

        summary = con.execute(
            """
            SELECT
                req_year,
                COUNT(*) AS total,
                COUNT(ward) AS with_ward,
                COUNT(anc) AS with_anc,
                COUNT(smd) AS with_smd,
                COUNT(details) AS with_details,
                MIN(add_date) AS min_date,
                MAX(add_date) AS max_date
            FROM requests
            GROUP BY req_year
            ORDER BY req_year
            """
        ).fetchall()

        for row in summary:
            yr, tot, w_cnt, a_cnt, s_cnt, d_cnt, min_d, max_d = row
            print(
                f"  Year {yr}: {tot:,} rows ({min_d} to {max_d}) | "
                f"Ward: {w_cnt / tot * 100:.1f}% | ANC: {a_cnt / tot * 100:.1f}% | SMD: {s_cnt / tot * 100:.1f}% | "
                f"Details: {d_cnt / tot * 100:.1f}%"
            )
    finally:
        con.close()

    os.replace(tmp_db, WAREHOUSE_DB)
    print(f"Warehouse built in {time.time() - t0:.1f}s at {WAREHOUSE_DB}")


if __name__ == "__main__":
    build_warehouse()
