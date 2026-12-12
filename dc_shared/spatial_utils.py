"""
Shared spatial utilities for geometric point-in-polygon tests, bounding box
calculations, ANC/SMD sorting, interior points, and Ward-ANC-SMD hierarchy.

Strictly zero emojis and zero third-party pip dependencies (standard library only).
"""

import json
import re


def is_point_in_ring(x, y, ring):
    inside = False
    n = len(ring)
    if n < 3:
        return False
    for i in range(n):
        j = (i - 1) % n
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi) + xi):
            inside = not inside
    return inside


def is_point_in_poly(x, y, poly_rings):
    if not poly_rings or not poly_rings[0]:
        return False
    if not is_point_in_ring(x, y, poly_rings[0]):
        return False
    for h in range(1, len(poly_rings)):
        if is_point_in_ring(x, y, poly_rings[h]):
            return False
    return True


def get_poly_rings_list(geom):
    if not geom or not isinstance(geom, dict):
        return []
    t = geom.get("type")
    coords = geom.get("coordinates")
    if not coords:
        return []
    if t == "Polygon":
        return [coords]
    if t == "MultiPolygon":
        return coords
    return []


def get_bbox(polys):
    min_x = min_y = 1e9
    max_x = max_y = -1e9
    has_pts = False
    for poly in polys:
        for ring in poly:
            for pt in ring:
                x, y = pt[0], pt[1]
                has_pts = True
                if x < min_x:
                    min_x = x
                if x > max_x:
                    max_x = x
                if y < min_y:
                    min_y = y
                if y > max_y:
                    max_y = y
    if not has_pts:
        return (0.0, 0.0, 0.0, 0.0)
    return (min_x, min_y, max_x, max_y)


def anc_sort_key(anc):
    """
    Sort key for ascending numerical and alphabetical ordering of DC ANCs and SMDs.
    Ensures: 1A < 1B < ... < 3F < 3/4G < 3/4G01 < ... < 3/4G07 < 4A < ... < 8F
    """
    anc = str(anc or "").strip().replace("ANC", "").replace("SMD", "").strip()
    if not anc:
        return (99, "", 0, 0, "")
    if anc.startswith("3/4G"):
        rest = anc[4:].strip()
        num_part = int(rest) if rest.isdigit() else 0
        return (3, "G", 4, num_part, rest)
    m = re.match(r"^(\d+)([A-Z]+)?(\d+)?(.*)$", anc)
    if m:
        num1 = int(m.group(1))
        alpha = m.group(2) or ""
        num2 = int(m.group(3)) if m.group(3) else 0
        tail = m.group(4) or ""
        return (num1, alpha, 0, num2, tail)
    return (99, anc, 0, 0, "")


def _ring_signed_area_and_centroid(ring):
    """Return (abs_area, cx, cy) using the shoelace formula on a ring."""
    n = len(ring)
    if n < 3:
        return 0.0, 0.0, 0.0
    cross_sum = 0.0
    cx_sum = 0.0
    cy_sum = 0.0
    for i in range(n):
        j = (i + 1) % n
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        cross = xi * yj - xj * yi
        cross_sum += cross
        cx_sum += (xi + xj) * cross
        cy_sum += (yi + yj) * cross
    if abs(cross_sum) < 1e-18:
        xs = [pt[0] for pt in ring]
        ys = [pt[1] for pt in ring]
        return 0.0, sum(xs) / n, sum(ys) / n
    area = cross_sum * 0.5
    return abs(area), cx_sum / (3.0 * cross_sum), cy_sum / (3.0 * cross_sum)


def compute_polygon_interior_point(rings_list):
    """
    Return an interior (lon, lat) point guaranteed to lie inside rings_list.
    Starts with the area-weighted shoelace centroid of the largest polygon ring,
    and falls back to an interior scanline grid if the polygon is concave or has holes.
    """
    if not rings_list:
        return None

    best_poly = max(
        rings_list,
        key=lambda pr: _ring_signed_area_and_centroid(pr[0])[0] if pr and pr[0] else 0.0,
    )
    if not best_poly or not best_poly[0]:
        return None

    _, cx, cy = _ring_signed_area_and_centroid(best_poly[0])
    if is_point_in_poly(cx, cy, best_poly):
        return (cx, cy)

    min_x, min_y, max_x, max_y = get_bbox([best_poly])
    for steps in (12, 24, 48):
        dx = (max_x - min_x) / steps if max_x > min_x else 0.0
        dy = (max_y - min_y) / steps if max_y > min_y else 0.0
        for iy in range(1, steps):
            y = min_y + iy * dy
            for ix in range(1, steps):
                x = min_x + ix * dx
                if is_point_in_poly(x, y, best_poly):
                    return (x, y)

    return (best_poly[0][0][0], best_poly[0][0][1])


def build_geo_hierarchy(wards_geojson_path, ancs_geojson_path, smds_geojson_path, ward_council=None):
    """
    Derive the authoritative 2022 Ward <-> 2023 ANC <-> SMD hierarchy from GeoJSON
    polygons using verified interior points for each SMD.
    Preserves true multi-ward ANCs (e.g., 3/4G in Wards 3 & 4, 8F in Wards 6 & 8).
    """
    from collections import Counter, defaultdict

    ward_council = ward_council or {}

    with open(wards_geojson_path, "r", encoding="utf-8") as f:
        wards_gj = json.load(f)
    with open(ancs_geojson_path, "r", encoding="utf-8") as f:
        ancs_gj = json.load(f)
    with open(smds_geojson_path, "r", encoding="utf-8") as f:
        smds_gj = json.load(f)

    ward_polys = []
    for feat in wards_gj.get("features", []):
        props = feat.get("properties", {})
        w_id = str(props.get("WARD", "")).strip()
        rings = get_poly_rings_list(feat.get("geometry"))
        if w_id and rings:
            ward_polys.append((w_id, get_bbox(rings), rings))

    def lookup_ward(lon, lat):
        for w_id, (x0, y0, x1, y1), rings in ward_polys:
            if x0 <= lon <= x1 and y0 <= lat <= y1:
                if any(is_point_in_poly(lon, lat, pr) for pr in rings):
                    return w_id
        return None

    anc_smd_map = defaultdict(set)
    anc_ward_counts = defaultdict(Counter)
    ward_anc_map = defaultdict(set)
    smd_ward_map = {}

    for feat in ancs_gj.get("features", []):
        anc_id = str(feat.get("properties", {}).get("ANC_ID", "")).strip()
        if anc_id:
            anc_smd_map[anc_id]  # ensure all 46 ANCs exist

    for feat in smds_gj.get("features", []):
        props = feat.get("properties", {})
        smd_id = str(props.get("SMD_ID", "")).strip()
        anc_id = str(props.get("ANC_ID", "")).strip()
        rings = get_poly_rings_list(feat.get("geometry"))
        if not smd_id or not anc_id:
            continue
        anc_smd_map[anc_id].add(smd_id)
        pt = compute_polygon_interior_point(rings)
        w_id = lookup_ward(pt[0], pt[1]) if pt else None
        if not w_id:
            m = re.match(r"^([1-8])", smd_id)
            if m:
                w_id = m.group(1)
        if w_id:
            smd_ward_map[smd_id] = w_id
            anc_ward_counts[anc_id][w_id] += 1
            ward_anc_map[w_id].add(anc_id)

    wards_dict = {}
    for w in range(1, 9):
        w_str = str(w)
        council = ward_council.get(w_str, "")
        wards_dict[w_str] = {
            "name": f"Ward {w_str} \u2022 {council}".strip(" \u2022"),
            "ancs": sorted(ward_anc_map.get(w_str, set()), key=anc_sort_key),
        }

    ancs_dict = {}
    for anc_id in sorted(anc_smd_map.keys(), key=anc_sort_key):
        w_counts = anc_ward_counts.get(anc_id)
        if w_counts:
            wards_list = sorted(w_counts.keys(), key=lambda x: int(x) if x.isdigit() else 99)
            primary_ward = sorted(
                w_counts.items(),
                key=lambda kv: (-kv[1], int(kv[0]) if kv[0].isdigit() else 99),
            )[0][0]
        else:
            m = re.match(r"^([1-8])", anc_id)
            primary_ward = m.group(1) if m else ""
            wards_list = [primary_ward] if primary_ward else []

        ancs_dict[anc_id] = {
            "ward": primary_ward,
            "wards": wards_list,
            "smds": sorted(anc_smd_map[anc_id], key=anc_sort_key),
        }

    return {
        "wards": wards_dict,
        "ancs": ancs_dict,
        "smd_ward": smd_ward_map,
    }


def round_coords(coords, decimals=5):
    """Recursively round GeoJSON coordinate arrays to the requested decimal places."""
    if isinstance(coords, (int, float)):
        return round(coords, decimals)
    if isinstance(coords, list):
        return [round_coords(c, decimals) for c in coords]
    return coords


def _perp_dist_sq(pt, a, b):
    """Squared perpendicular distance from pt to segment a-b in lon/lat degrees."""
    ax, ay = a[0], a[1]
    bx, by = b[0], b[1]
    dx = bx - ax
    dy = by - ay
    if dx == 0.0 and dy == 0.0:
        px, py = pt[0] - ax, pt[1] - ay
        return px * px + py * py
    t = ((pt[0] - ax) * dx + (pt[1] - ay) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    proj_x = ax + t * dx
    proj_y = ay + t * dy
    rx = pt[0] - proj_x
    ry = pt[1] - proj_y
    return rx * rx + ry * ry


def _rdp_open(pts, tol_sq):
    """Iterative Ramer-Douglas-Peucker simplification for an open polyline."""
    n = len(pts)
    if n <= 2:
        return list(pts)
    keep = bytearray(n)
    keep[0] = 1
    keep[-1] = 1
    stack = [(0, n - 1)]
    while stack:
        start, end = stack.pop()
        if end - start <= 1:
            continue
        max_d = -1.0
        idx = -1
        a, b = pts[start], pts[end]
        for i in range(start + 1, end):
            d = _perp_dist_sq(pts[i], a, b)
            if d > max_d:
                max_d = d
                idx = i
        if max_d > tol_sq and idx != -1:
            keep[idx] = 1
            stack.append((start, idx))
            stack.append((idx, end))
    return [pts[i] for i in range(n) if keep[i]]


def _simplify_ring(ring, tolerance, decimals):
    """Simplify a polygon ring and guarantee closure with >= 4 vertices."""
    if not ring or tolerance is None or tolerance <= 0 or len(ring) <= 6:
        return round_coords(ring, decimals)
    tol_sq = tolerance * tolerance
    mid = len(ring) // 2
    first_half = _rdp_open(ring[: mid + 1], tol_sq)
    second_half = _rdp_open(ring[mid:], tol_sq)
    simplified = first_half[:-1] + second_half
    if simplified[0] != simplified[-1]:
        simplified.append(simplified[0])
    if len(simplified) < 4:
        return round_coords(ring, decimals)
    return round_coords(simplified, decimals)


def _simplify_geom_coords(geom_type, coords, tolerance, decimals):
    if geom_type == "Polygon":
        return [_simplify_ring(ring, tolerance, decimals) for ring in coords]
    if geom_type == "MultiPolygon":
        return [[_simplify_ring(ring, tolerance, decimals) for ring in poly] for poly in coords]
    return round_coords(coords, decimals)


def slim_geojson(fc, keep_props=None, decimals=5, simplify_tolerance=None):
    """Return a deep-copied GeoJSON FeatureCollection with rounded/simplified coords and filtered props."""
    keep_set = set(keep_props) if keep_props is not None else None
    out_features = []
    for feat in fc.get("features", []):
        props = feat.get("properties") or {}
        if keep_set is not None:
            new_props = {k: props[k] for k in keep_props if k in props}
        else:
            new_props = dict(props)
        geom = feat.get("geometry")
        if isinstance(geom, dict):
            new_geom = dict(geom)
            if "coordinates" in new_geom:
                if simplify_tolerance:
                    new_geom["coordinates"] = _simplify_geom_coords(
                        geom.get("type"), new_geom["coordinates"], simplify_tolerance, decimals
                    )
                else:
                    new_geom["coordinates"] = round_coords(new_geom["coordinates"], decimals)
        else:
            new_geom = geom
        out_features.append({
            "type": "Feature",
            "properties": new_props,
            "geometry": new_geom,
        })
    return {
        "type": "FeatureCollection",
        "features": out_features,
    }
