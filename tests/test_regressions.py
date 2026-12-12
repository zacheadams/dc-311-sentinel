#!/usr/bin/env python3
"""
Fast offline regression tests for Phase 1-5 fixes in dc-311-sentinel.
Uses mocks, in-memory DuckDB connections, and temporary directories (zero network calls).
Strictly zero emojis.
"""

import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)
sys.path.insert(0, os.path.join(BASE_DIR, "scripts"))

import analyze_311  # noqa: E402
import build_warehouse  # noqa: E402
import fetch_311_data  # noqa: E402
import fetch_weather  # noqa: E402
from dc_shared.config import load_sentinel_config  # noqa: E402
from dc_shared.spatial_utils import (  # noqa: E402
    anc_sort_key,
    build_geo_hierarchy,
    round_coords,
    slim_geojson,
)
from dc_shared.ui_helpers import safe_json_for_script  # noqa: E402


class TestSentinelRegressions(unittest.TestCase):
    def test_fetch_window_bisects_on_exceeded_transfer_limit(self):
        calls = []

        def fake_fetch(path_and_query):
            calls.append(path_and_query)
            if "OBJECTID+%3E%3D+1+AND+OBJECTID+%3C%3D+4" in path_and_query:
                return {"exceededTransferLimit": True, "features": []}
            if "OBJECTID+%3E%3D+1+AND+OBJECTID+%3C%3D+2" in path_and_query:
                return {"features": [{"attributes": {"OBJECTID": 1, "SERVICEREQUESTID": "SR1"}}]}
            return {"features": [{"attributes": {"OBJECTID": 3, "SERVICEREQUESTID": "SR3"}}]}

        with patch.object(fetch_311_data, "fetch_json_keepalive", side_effect=fake_fetch):
            rows = fetch_311_data.fetch_window(21, 1, 4)

        oids = [r["OBJECTID"] for r in rows]
        self.assertEqual(oids, [1, 3])
        self.assertEqual(len(calls), 3)

    def test_get_layer_bounds_preserves_zero_min_oid(self):
        responses = [
            {"count": 5},
            {"features": [{"attributes": {"MIN_OID": 0, "MAX_OID": 4}}]},
        ]
        with patch.object(fetch_311_data, "fetch_json_keepalive", side_effect=responses):
            total, min_oid, max_oid = fetch_311_data.get_layer_bounds_and_count(21)
        self.assertEqual((total, min_oid, max_oid), (5, 0, 4))

    def test_incremental_2026_edited_overwrite_zero_duplicates(self):
        with tempfile.TemporaryDirectory() as tmp:
            parquet_path = os.path.join(tmp, "sr_2026.parquet")
            initial_rec = fetch_311_data.normalize_record({
                "OBJECTID": 100,
                "SERVICEREQUESTID": "26-00100",
                "SERVICECODE": "S0441",
                "ADDDATE": 1767225600000,
                "EDITED": 1767229200000,
                "SERVICEORDERSTATUS": "IN-PROGRESS",
            })
            pq.write_table(pa.Table.from_pylist([initial_rec], schema=fetch_311_data.PARQUET_SCHEMA), parquet_path)

            updated_rec = fetch_311_data.normalize_record({
                "OBJECTID": 100,
                "SERVICEREQUESTID": "26-00100",
                "SERVICECODE": "S0441",
                "ADDDATE": 1767225600000,
                "EDITED": 1767315600000,
                "RESOLUTIONDATE": 1767315600000,
                "SERVICEORDERSTATUS": "CLOSED",
            })
            new_rec = fetch_311_data.normalize_record({
                "OBJECTID": 101,
                "SERVICEREQUESTID": "26-00101",
                "SERVICECODE": "S0321",
                "ADDDATE": 1767312000000,
                "EDITED": 1767312000000,
                "SERVICEORDERSTATUS": "IN-PROGRESS",
            })

            with patch.object(fetch_311_data, "RAW_DIR", tmp), \
                 patch.object(fetch_311_data, "get_layer_bounds_and_count", return_value=(2, 100, 101)), \
                 patch.object(fetch_311_data, "fetch_window", return_value=[new_rec]), \
                 patch.object(fetch_311_data, "fetch_edited_since", return_value=[updated_rec]):
                count = fetch_311_data.fetch_year(2026, full_fetch=False, num_workers=1)

            self.assertEqual(count, 2)
            rows = pq.read_table(parquet_path).to_pylist()
            by_oid = {r["OBJECTID"]: r for r in rows}
            self.assertEqual(len(rows), 2)
            self.assertEqual(by_oid[100]["SERVICEORDERSTATUS"], "CLOSED")
            self.assertEqual(by_oid[100]["RESOLUTIONDATE"], 1767315600000)

    def test_geo_hierarchy_preserves_multi_ward_ancs_and_slim_geojson(self):
        cfg = load_sentinel_config(BASE_DIR)
        hier = build_geo_hierarchy(
            os.path.join(BASE_DIR, "data", "dc_wards.geojson"),
            os.path.join(BASE_DIR, "data", "dc_ancs.geojson"),
            os.path.join(BASE_DIR, "data", "dc_smds.geojson"),
            cfg.get("ward_councilmembers"),
        )
        self.assertEqual(hier["wards"]["2"]["ancs"], ["2A", "2B", "2C", "2D", "2E", "2F", "2G"])
        self.assertEqual(hier["ancs"]["3/4G"]["wards"], ["3", "4"])
        self.assertEqual(hier["ancs"]["8F"]["wards"], ["6", "8"])
        self.assertEqual(sorted(["3/4G07", "3/4G01", "3/4G02"], key=anc_sort_key), ["3/4G01", "3/4G02", "3/4G07"])

        sample_fc = {
            "type": "FeatureCollection",
            "features": [{
                "type": "Feature",
                "properties": {"WARD": "1", "EXTRA": "drop-me"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[
                        [-77.01234567, 38.91234567],
                        [-77.01200000, 38.91234567],
                        [-77.01000000, 38.91000000],
                        [-77.01234567, 38.91000000],
                        [-77.01234567, 38.91234567],
                    ]],
                },
            }],
        }
        slim = slim_geojson(sample_fc, keep_props=("WARD",), decimals=5, simplify_tolerance=0.0001)
        feat = slim["features"][0]
        self.assertEqual(feat["properties"], {"WARD": "1"})
        ring = feat["geometry"]["coordinates"][0]
        self.assertEqual(ring[0], ring[-1])
        self.assertGreaterEqual(len(ring), 4)
        self.assertEqual(round_coords([-77.01234567, 38.91234567], 5), [-77.01235, 38.91235])

    def test_category_taxonomy_rules(self):
        cfg = load_sentinel_config(BASE_DIR)
        rules = cfg["category_rules"]
        self.assertEqual(build_warehouse.classify_service_category("Traffic Signal Issue", rules), "Streets, Sidewalks & Signals")
        self.assertEqual(build_warehouse.classify_service_category("Bus/Rail Shelter", rules), "Streets, Sidewalks & Signals")
        self.assertEqual(build_warehouse.classify_service_category("DMV - ATEquity Waiver", rules), "DMV & Financial Assistance")

    def test_weather_missing_and_trace_parsing(self):
        self.assertIsNone(fetch_weather._parse_iem_float("M"))
        self.assertEqual(fetch_weather._parse_iem_float("T"), 0.001)
        self.assertEqual(fetch_weather._parse_iem_float("1.25"), 1.25)

        mock_iem = {
            "results": [
                {"valid": "2026-12-01", "high": "M", "high_normal": "48", "low": "M", "low_normal": "33", "precip": "M", "snow": "T"},
            ]
        }
        with patch.object(fetch_weather, "fetch_json_with_retry", return_value=mock_iem):
            parsed = fetch_weather.fetch_iem_asos_fallback(2026)
        self.assertIn("2026-12-01", parsed)
        self.assertEqual(parsed["2026-12-01"]["temp_max_f"], 48.0)
        self.assertEqual(parsed["2026-12-01"]["precip_in"], 0.0)
        self.assertEqual(parsed["2026-12-01"]["snow_in"], 0.01)

    def test_dst_utc_resolution_hours_and_pii_scrubbing(self):
        con = duckdb.connect(":memory:")
        try:
            # Verify UTC epoch subtraction gives exact elapsed hours across DST transition (2026-03-08 02:00 EST->EDT)
            start_utc = "TIMESTAMPTZ '2026-03-08 06:00:00+00'"
            end_utc = "TIMESTAMPTZ '2026-03-08 09:00:00+00'"
            res_hrs = con.execute(
                f"SELECT ROUND(EPOCH({end_utc} - {start_utc}) / 3600.0, 2)"
            ).fetchone()[0]
            self.assertEqual(res_hrs, 3.0)

            con.execute(
                """
                CREATE TABLE requests (
                    service_code VARCHAR,
                    service_desc VARCHAR,
                    agency VARCHAR,
                    req_year INTEGER,
                    ward VARCHAR,
                    is_closed BOOLEAN,
                    resolution_hours DOUBLE,
                    details VARCHAR,
                    is_test_request BOOLEAN,
                    street_address VARCHAR
                )
                """
            )
            con.execute(
                """
                INSERT INTO requests VALUES
                ('S0311', 'DC Health Rodent', 'DC Health', 2026, '2', TRUE, 12.0,
                 'Contact resident@example.org or 202-555-0199 regarding alley inspection', FALSE, '1200 P ST NW'),
                ('S0311', 'DC Health Rodent', 'DC Health', 2026, '2', TRUE, 14.0,
                 'Contact resident@example.org or 202-555-0199 regarding alley inspection', FALSE, '1200 P ST NW')
                """
            )
            details_audit, _ = analyze_311.extract_details_and_corridor_insights(con)
        finally:
            con.close()

        unigrams = details_audit["by_service_code"][0]["top_terms"]
        joined_notes = " ".join(s["note_text"] for s in details_audit["distinct_notes"])
        self.assertNotIn("resident", unigrams)
        self.assertNotIn("example", unigrams)
        self.assertNotIn("0199", unigrams)
        self.assertIn("[EMAIL]", joined_notes)
        self.assertIn("[PHONE]", joined_notes)

    def test_safe_json_for_script_escaping_and_nan_rejection(self):
        payload = {"x": "</SCRIPT><script>&\u2028\u2029"}
        encoded = safe_json_for_script(payload)
        self.assertNotIn("</SCRIPT>", encoded)
        self.assertNotIn("<script>", encoded)
        self.assertNotIn("\u2028", encoded)
        self.assertNotIn("\u2029", encoded)
        self.assertIn("\\u003c/SCRIPT\\u003e", encoded)
        self.assertIn("\\u0026", encoded)
        with self.assertRaises(ValueError):
            safe_json_for_script({"bad": float("nan")})


if __name__ == "__main__":
    unittest.main()
