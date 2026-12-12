#!/usr/bin/env python3
"""
Fetch and verify DC Administrative Boundary GeoJSON files (Wards, SMDs, and 2023 ANCs).
Strictly adheres to:
- Strictly zero emojis across code, logs, and outputs
"""

import json
import os
import sys
import time
import urllib.request

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from dc_shared.io_utils import atomic_write_json

ANC_PATH = os.path.join(BASE_DIR, "data", "dc_ancs.geojson")
WARD_PATH = os.path.join(BASE_DIR, "data", "dc_wards.geojson")
SMD_PATH = os.path.join(BASE_DIR, "data", "dc_smds.geojson")

ANC_URL = (
    "https://maps2.dcgis.dc.gov/dcgis/rest/services/DCGIS_DATA/"
    "Administrative_Other_Boundaries_WebMercator/MapServer/54/query"
    "?where=1%3D1&outFields=ANC_ID,NAME,WEB_URL&outSR=4326&f=geojson"
)


def round_coords(coords, precision=5):
    if not coords:
        return coords
    if isinstance(coords[0], (int, float)):
        return [round(coords[0], precision), round(coords[1], precision)]
    return [round_coords(c, precision) for c in coords]


def fetch_anc_boundaries(force=False):
    if os.path.exists(ANC_PATH) and not force:
        with open(ANC_PATH, "r", encoding="utf-8") as f:
            gj = json.load(f)
        feats = gj.get("features", [])
        if feats:
            print(f"Verified existing ANC GeoJSON: {len(feats)} ANCs")
            return len(feats)

    print("Downloading 2023 ANC boundary polygons from Open Data DC...")
    gj = None
    last_err = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(
                ANC_URL, headers={"User-Agent": "DC-311-Sentinel-Pipeline/1.0"}
            )
            with urllib.request.urlopen(req, timeout=45) as resp:
                gj = json.load(resp)
            if isinstance(gj, dict) and "error" in gj:
                raise RuntimeError(f"ArcGIS error payload: {gj['error']}")
            if not isinstance(gj, dict) or not gj.get("features"):
                raise RuntimeError("ArcGIS returned empty ANC GeoJSON feature collection")
            break
        except Exception as exc:
            last_err = exc
            if attempt < 2:
                time.sleep(1.5 * (attempt + 1))
    else:
        raise RuntimeError(f"Failed to download ANC boundaries after 3 attempts: {last_err}")

    features = gj.get("features", [])
    for feat in features:
        geom = feat.get("geometry")
        if geom and "coordinates" in geom:
            geom["coordinates"] = round_coords(geom["coordinates"], 5)

    atomic_write_json(ANC_PATH, gj, separators=(",", ":"))
    print(f"Saved {len(features)} ANC polygons to {ANC_PATH}")
    return len(features)


def verify_required_boundaries():
    for label, path in (("Ward", WARD_PATH), ("SMD", SMD_PATH)):
        if not os.path.exists(path):
            raise FileNotFoundError(f"Required {label} GeoJSON missing at {path}")
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        feats = data.get("features", [])
        if not feats:
            raise ValueError(f"Required {label} GeoJSON at {path} has zero features")
        print(f"Verified {label} GeoJSON: {len(feats)} {label}s")


if __name__ == "__main__":
    fetch_anc_boundaries()
    verify_required_boundaries()
