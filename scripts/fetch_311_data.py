#!/usr/bin/env python3
"""
High-throughput parallel OBJECTID-window fetcher for DC 311 City Service Requests
across 2025 (Layer 18) and 2026 (Layer 21) from Open Data DC ArcGIS FeatureServer.

Because OBJECTID is an integer primary key and maxRecordCount is 1000, querying
contiguous 1000-ID windows (OBJECTID >= lo AND OBJECTID <= lo + 999) without
ORDER BY uses a direct B-tree index range scan (~150ms per batch) and mathematically
cannot exceed 1000 records per request.

Includes the full DETAILS column and stores Zstandard-compressed Parquet files
in data/raw/sr_2025.parquet and data/raw/sr_2026.parquet.

Strictly adheres to:
- Strictly zero emojis across code, logs, and outputs
"""

import concurrent.futures
import gzip
import http.client
import json
import os
import ssl
import sys
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

import pyarrow as pa
import pyarrow.parquet as pq

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from dc_shared.config import load_sentinel_config
from dc_shared.io_utils import atomic_write_json

RAW_DIR = os.path.join(BASE_DIR, "data", "raw")


def load_layer_map():
    try:
        cfg = load_sentinel_config(BASE_DIR)
        raw_layers = cfg.get("years_config", {}).get("arcgis_layers", {})
        if raw_layers:
            return {int(k): int(v) for k, v in raw_layers.items()}
    except Exception:
        pass
    return {2025: 18, 2026: 21}


LAYER_MAP = load_layer_map()

OUT_FIELDS = ",".join([
    "OBJECTID",
    "SERVICEREQUESTID",
    "SERVICECODE",
    "SERVICECODEDESCRIPTION",
    "SERVICETYPECODEDESCRIPTION",
    "ORGANIZATIONACRONYM",
    "SERVICECALLCOUNT",
    "ADDDATE",
    "RESOLUTIONDATE",
    "SERVICEDUEDATE",
    "SERVICEORDERDATE",
    "INSPECTIONFLAG",
    "INSPECTIONDATE",
    "SERVICEORDERSTATUS",
    "STATUS_CODE",
    "PRIORITY",
    "DETAILS",
    "STREETADDRESS",
    "ZIPCODE",
    "WARD",
    "LATITUDE",
    "LONGITUDE",
    "MARADDRESSREPOSITORYID",
    "EDITED",
])

PARQUET_SCHEMA = pa.schema([
    ("OBJECTID", pa.int64()),
    ("SERVICEREQUESTID", pa.string()),
    ("SERVICECODE", pa.string()),
    ("SERVICECODEDESCRIPTION", pa.string()),
    ("SERVICETYPECODEDESCRIPTION", pa.string()),
    ("ORGANIZATIONACRONYM", pa.string()),
    ("SERVICECALLCOUNT", pa.int32()),
    ("ADDDATE", pa.int64()),
    ("RESOLUTIONDATE", pa.int64()),
    ("SERVICEDUEDATE", pa.int64()),
    ("SERVICEORDERDATE", pa.int64()),
    ("INSPECTIONFLAG", pa.string()),
    ("INSPECTIONDATE", pa.int64()),
    ("SERVICEORDERSTATUS", pa.string()),
    ("STATUS_CODE", pa.string()),
    ("PRIORITY", pa.string()),
    ("DETAILS", pa.string()),
    ("STREETADDRESS", pa.string()),
    ("ZIPCODE", pa.string()),
    ("WARD", pa.string()),
    ("LATITUDE", pa.float64()),
    ("LONGITUDE", pa.float64()),
    ("MARADDRESSREPOSITORYID", pa.int64()),
    ("EDITED", pa.int64()),
])

HOST = "maps2.dcgis.dc.gov"
HEADERS = {
    "User-Agent": "DC-311-Sentinel-Pipeline/1.0",
    "Accept-Encoding": "gzip",
    "Connection": "keep-alive",
}

_tls = threading.local()
_all_conns = []
_conns_lock = threading.Lock()


def get_conn():
    conn = getattr(_tls, "conn", None)
    if conn is None:
        ctx = ssl.create_default_context()
        conn = http.client.HTTPSConnection(HOST, timeout=45, context=ctx)
        _tls.conn = conn
        with _conns_lock:
            _all_conns.append(conn)
    return conn


def reset_conn():
    conn = getattr(_tls, "conn", None)
    if conn is not None:
        try:
            conn.close()
        except Exception:
            pass
    _tls.conn = None


def close_all_conns():
    with _conns_lock:
        for conn in _all_conns:
            try:
                conn.close()
            except Exception:
                pass
        _all_conns.clear()
    _tls.conn = None


def fetch_json_keepalive(path_and_query, max_retries=5):
    for attempt in range(max_retries):
        try:
            conn = get_conn()
            conn.request("GET", path_and_query, headers=HEADERS)
            resp = conn.getresponse()
            raw = resp.read()
            if resp.status != 200:
                reset_conn()
                raise RuntimeError(f"HTTP {resp.status}")
            if resp.getheader("Content-Encoding") == "gzip":
                raw = gzip.decompress(raw)
            data = json.loads(raw.decode("utf-8"))
            if "error" in data:
                err = data["error"]
                raise RuntimeError(
                    f"ArcGIS error {err.get('code')}: {err.get('message')} {err.get('details')}"
                )
            return data
        except Exception as e:
            reset_conn()
            if attempt == max_retries - 1:
                raise
            wait_s = min(20, 1.5 ** attempt)
            time.sleep(wait_s)


def get_layer_bounds_and_count(layer_id):
    base_path = f"/dcgis/rest/services/DCGIS_DATA/ServiceRequests/FeatureServer/{layer_id}/query"
    count_res = fetch_json_keepalive(f"{base_path}?where=1%3D1&returnCountOnly=true&f=json")
    total_count = int(count_res.get("count", 0))

    stats = json.dumps([
        {"statisticType": "min", "onStatisticField": "OBJECTID", "outStatisticFieldName": "min_oid"},
        {"statisticType": "max", "onStatisticField": "OBJECTID", "outStatisticFieldName": "max_oid"},
    ])
    bounds_res = fetch_json_keepalive(
        f"{base_path}?where=1%3D1&outStatistics={urllib.parse.quote(stats)}&f=json"
    )
    features = bounds_res.get("features") or []
    if not features:
        return total_count, 0, total_count
    attrs = features[0].get("attributes") or {}
    raw_min = attrs.get("MIN_OID") if attrs.get("MIN_OID") is not None else attrs.get("min_oid")
    raw_max = attrs.get("MAX_OID") if attrs.get("MAX_OID") is not None else attrs.get("max_oid")
    min_oid = int(raw_min) if raw_min is not None else 1
    max_oid = int(raw_max) if raw_max is not None else total_count
    return total_count, min_oid, max_oid


def normalize_record(attrs):
    def to_int(val):
        if val is None or val == "":
            return None
        try:
            return int(val)
        except Exception:
            return None

    def to_float(val):
        if val is None or val == "":
            return None
        try:
            return float(val)
        except Exception:
            return None

    def to_str(val):
        if val is None:
            return None
        s = str(val).strip()
        return s if s else None

    return {
        "OBJECTID": to_int(attrs.get("OBJECTID")),
        "SERVICEREQUESTID": to_str(attrs.get("SERVICEREQUESTID")),
        "SERVICECODE": to_str(attrs.get("SERVICECODE")),
        "SERVICECODEDESCRIPTION": to_str(attrs.get("SERVICECODEDESCRIPTION")),
        "SERVICETYPECODEDESCRIPTION": to_str(attrs.get("SERVICETYPECODEDESCRIPTION")),
        "ORGANIZATIONACRONYM": to_str(attrs.get("ORGANIZATIONACRONYM")),
        "SERVICECALLCOUNT": to_int(attrs.get("SERVICECALLCOUNT")),
        "ADDDATE": to_int(attrs.get("ADDDATE")),
        "RESOLUTIONDATE": to_int(attrs.get("RESOLUTIONDATE")),
        "SERVICEDUEDATE": to_int(attrs.get("SERVICEDUEDATE")),
        "SERVICEORDERDATE": to_int(attrs.get("SERVICEORDERDATE")),
        "INSPECTIONFLAG": to_str(attrs.get("INSPECTIONFLAG")),
        "INSPECTIONDATE": to_int(attrs.get("INSPECTIONDATE")),
        "SERVICEORDERSTATUS": to_str(attrs.get("SERVICEORDERSTATUS")),
        "STATUS_CODE": to_str(attrs.get("STATUS_CODE")),
        "PRIORITY": to_str(attrs.get("PRIORITY")),
        "DETAILS": to_str(attrs.get("DETAILS")),
        "STREETADDRESS": to_str(attrs.get("STREETADDRESS")),
        "ZIPCODE": to_str(attrs.get("ZIPCODE")),
        "WARD": to_str(attrs.get("WARD")),
        "LATITUDE": to_float(attrs.get("LATITUDE")),
        "LONGITUDE": to_float(attrs.get("LONGITUDE")),
        "MARADDRESSREPOSITORYID": to_int(attrs.get("MARADDRESSREPOSITORYID")),
        "EDITED": to_int(attrs.get("EDITED")),
    }


def fetch_window(layer_id, lo_oid, hi_oid):
    base_path = f"/dcgis/rest/services/DCGIS_DATA/ServiceRequests/FeatureServer/{layer_id}/query"
    where = f"OBJECTID >= {lo_oid} AND OBJECTID <= {hi_oid}"
    params = urllib.parse.urlencode({
        "where": where,
        "outFields": OUT_FIELDS,
        "returnGeometry": "false",
        "f": "json",
    })
    data = fetch_json_keepalive(f"{base_path}?{params}")
    if data.get("exceededTransferLimit") and lo_oid < hi_oid:
        mid = (lo_oid + hi_oid) // 2
        return fetch_window(layer_id, lo_oid, mid) + fetch_window(layer_id, mid + 1, hi_oid)
    feats = data.get("features", [])
    rows = []
    for f in feats:
        attrs = f.get("attributes")
        if attrs and attrs.get("OBJECTID") is not None:
            rows.append(normalize_record(attrs))
    return rows


def fetch_edited_since(layer_id, max_edited_ms):
    """Fetch all records whose EDITED timestamp exceeds max_edited_ms, ordered by OBJECTID."""
    base_path = f"/dcgis/rest/services/DCGIS_DATA/ServiceRequests/FeatureServer/{layer_id}/query"
    rows = []
    last_oid = -1
    while True:
        where = f"EDITED > {int(max_edited_ms)} AND OBJECTID > {last_oid}"
        params = urllib.parse.urlencode({
            "where": where,
            "outFields": OUT_FIELDS,
            "orderByFields": "OBJECTID ASC",
            "returnGeometry": "false",
            "f": "json",
        })
        data = fetch_json_keepalive(f"{base_path}?{params}")
        feats = data.get("features", [])
        if not feats:
            break
        batch_max_oid = last_oid
        for f in feats:
            attrs = f.get("attributes")
            if attrs and attrs.get("OBJECTID") is not None:
                rec = normalize_record(attrs)
                rows.append(rec)
                if rec["OBJECTID"] > batch_max_oid:
                    batch_max_oid = rec["OBJECTID"]
        if not data.get("exceededTransferLimit") or batch_max_oid <= last_oid:
            break
        last_oid = batch_max_oid
    return rows


def atomic_write_parquet(table, out_parquet):
    tmp_path = out_parquet + ".tmp"
    try:
        pq.write_table(table, tmp_path, compression="zstd")
        os.replace(tmp_path, out_parquet)
    except Exception:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        raise


def fetch_year(year, full_fetch=False, num_workers=10):
    layer_id = LAYER_MAP[year]
    out_parquet = os.path.join(RAW_DIR, f"sr_{year}.parquet")
    os.makedirs(RAW_DIR, exist_ok=True)

    total_count, min_oid, max_oid = get_layer_bounds_and_count(layer_id)
    print(f"Year {year} (Layer {layer_id}): Server count={total_count:,}, OID range=[{min_oid}, {max_oid}]")

    if os.path.exists(out_parquet) and not full_fetch:
        existing_table = pq.read_table(out_parquet)
        existing_count = existing_table.num_rows
        if year == 2025 and abs(existing_count - total_count) <= max(50, int(total_count * 0.001)):
            print(f"Year {year} Parquet already complete ({existing_count:,} rows). Skipping full re-download.")
            return existing_count
        if year == 2026 and existing_count > 0:
            existing_rows = {r["OBJECTID"]: r for r in existing_table.to_pylist() if r["OBJECTID"] is not None}
            max_existing_oid = max(existing_rows.keys()) if existing_rows else 0
            max_edited_ms = max(
                (r["EDITED"] for r in existing_rows.values() if r.get("EDITED") is not None),
                default=0,
            )
            has_gap = existing_count < total_count and max_oid <= max_existing_oid
            if not has_gap:
                new_count = 0
                updated_count = 0

                if max_oid > max_existing_oid:
                    print(f"Incremental 2026 fetch for new records OBJECTID > {max_existing_oid}...")
                    windows = []
                    cur = max_existing_oid + 1
                    while cur <= max_oid:
                        windows.append((cur, min(max_oid, cur + 999)))
                        cur += 1000
                    with concurrent.futures.ThreadPoolExecutor(max_workers=num_workers) as pool:
                        for batch in pool.map(lambda w: fetch_window(layer_id, w[0], w[1]), windows):
                            for r in batch:
                                if r["OBJECTID"] not in existing_rows:
                                    new_count += 1
                                existing_rows[r["OBJECTID"]] = r

                if max_edited_ms > 0:
                    print(f"Incremental 2026 refresh for updated records EDITED > {max_edited_ms}...")
                    edited_rows = fetch_edited_since(layer_id, max_edited_ms)
                    for r in edited_rows:
                        oid = r["OBJECTID"]
                        if oid not in existing_rows:
                            new_count += 1
                        else:
                            updated_count += 1
                        existing_rows[oid] = r

                if new_count == 0 and updated_count == 0 and existing_count >= total_count:
                    print(f"Year {year} Parquet already up to date ({existing_count:,} rows). Skipping.")
                    return existing_count

                merged = list(existing_rows.values())
                merged.sort(key=lambda x: x["OBJECTID"])
                table = pa.Table.from_pylist(merged, schema=PARQUET_SCHEMA)
                atomic_write_parquet(table, out_parquet)
                print(
                    f"Saved updated {year} Parquet: {len(merged):,} rows "
                    f"({new_count:,} new, {updated_count:,} overwritten in place)"
                )
                return len(merged)
            print(
                f"Detected OID gap in local {year} Parquet ({existing_count:,} < server {total_count:,}); "
                "running full reconciliation..."
            )

    # Build 1,000-ID windows
    windows = []
    cur = min_oid
    while cur <= max_oid:
        windows.append((cur, min(max_oid, cur + 999)))
        cur += 1000

    print(f"Fetching {len(windows):,} index windows across {num_workers} keep-alive workers...")
    t0 = time.time()
    all_rows_by_oid = {}
    completed_windows = 0

    with concurrent.futures.ThreadPoolExecutor(max_workers=num_workers) as pool:
        futures = [pool.submit(fetch_window, layer_id, lo, hi) for (lo, hi) in windows]
        for fut in concurrent.futures.as_completed(futures):
            batch = fut.result()
            for r in batch:
                all_rows_by_oid[r["OBJECTID"]] = r
            completed_windows += 1
            if completed_windows % 100 == 0 or completed_windows == len(windows):
                elapsed = time.time() - t0
                print(
                    f"  [Year {year}] {completed_windows}/{len(windows)} windows "
                    f"({len(all_rows_by_oid):,} rows, {elapsed:.1f}s)"
                )

    deduped = list(all_rows_by_oid.values())
    deduped.sort(key=lambda x: x["OBJECTID"])
    elapsed = time.time() - t0
    print(
        f"Year {year} fetch complete in {elapsed:.1f}s: {len(deduped):,} unique rows "
        f"(server count: {total_count:,})"
    )

    table = pa.Table.from_pylist(deduped, schema=PARQUET_SCHEMA)
    atomic_write_parquet(table, out_parquet)
    size_mb = os.path.getsize(out_parquet) / (1024 * 1024)
    print(f"Wrote {out_parquet} ({size_mb:.2f} MB)")
    return len(deduped)


def main():
    full = "--full" in sys.argv
    counts = {}
    try:
        for yr in sorted(LAYER_MAP.keys()):
            counts[yr] = fetch_year(yr, full_fetch=full)
    finally:
        close_all_conns()

    manifest_path = os.path.join(RAW_DIR, "fetch_manifest.json")
    atomic_write_json(
        manifest_path,
        {
            "fetched_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "counts": counts,
        },
        indent=2,
    )
    print(f"Saved manifest to {manifest_path}")


if __name__ == "__main__":
    main()
