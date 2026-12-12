#!/usr/bin/env python3
"""
Compiles the Interactive Spatial Choropleth Explorer (map.html).
Features:
- Full-viewport Leaflet map with floating glassmorphic Control, Inspector, and Legend panels
- Offline Stamen Toner local basemap tiles (tiles/light/ and tiles/blacklite/, zooms 11-17)
- Toggleable 46-ANC and 8-Ward choropleth polygons with permanent dashed Ward boundaries
- Interactive hover highlights, sticky cursor-following tooltips, animated fitBounds focus, and contextual dimming
- Filter by All 311 Requests, any of the 11 Category Families, or Top 45 Specific Service Queries
- Switchable metric: 2026 YTD Volume, Same-Period YoY %, 30-Day YoY %, Location Quotient (LQ), Open Backlog %
- Geographic Subset search & Ward/ANC drilldown with Reset to Default
- Mobile responsive bottom drawers (Control drawer + two-snap Peek/Expanded Inspector drawer) with swipe-to-dismiss
- Strictly zero emojis across code, markup, and UI
"""

import json
import os
from html import escape

from ui_common import (
    COMMON_CSS,
    COMMON_HEAD_FONTS,
    COMMON_THEME_AND_SORT_JS,
    render_nav,
    render_footer,
    safe_json_for_script,
)
from dc_shared.io_utils import atomic_write_json, atomic_write_text
from dc_shared.spatial_utils import slim_geojson


def _round_opt(val, decimals=2):
    if val is None or isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return round(float(val), decimals)
    return val


def _pack_metric_dict(m):
    """Pack a metric dict into [c26, c25, yoy_pct, d30_pct, lq, open_pct]."""
    return [
        m.get("c26", 0),
        m.get("c25", 0),
        _round_opt(m.get("yoy_pct"), 1),
        _round_opt(m.get("d30_pct"), 1),
        _round_opt(m.get("lq"), 2),
        _round_opt(m.get("open_pct"), 1),
    ]


def _pack_geo_profile(profile, include_smd_meta=False):
    """Slim a ward/ANC/SMD stats profile for web delivery."""
    out = {
        "id": profile.get("id", ""),
        "ward": profile.get("ward", ""),
        "wards": profile.get("wards", []),
        "councilmember": profile.get("councilmember", ""),
        "count_2026_ytd": profile.get("count_2026_ytd", 0),
        "count_2025_ytd": profile.get("count_2025_ytd", 0),
        "yoy_pct": _round_opt(profile.get("yoy_pct"), 1),
        "d30_yoy_pct": _round_opt(profile.get("d30_yoy_pct"), 1),
        "open_pct": _round_opt(profile.get("open_pct"), 1),
        "top_requests": [
            {
                "service_desc": r.get("service_desc", ""),
                "count_2026_ytd": r.get("count_2026_ytd", 0),
                "share_pct": _round_opt(r.get("share_pct", 0.0), 2),
            }
            for r in (profile.get("top_requests") or [])[:6]
        ],
        "signature_concerns": [
            {
                "service_desc": r.get("service_desc", ""),
                "count_2026_ytd": r.get("count_2026_ytd", 0),
                "lq": _round_opt(r.get("lq", 0.0), 2),
            }
            for r in (profile.get("signature_concerns") or [])[:5]
        ],
        "categories": {
            k: _pack_metric_dict(v) for k, v in (profile.get("categories") or {}).items()
        },
        "top_codes": {
            k: _pack_metric_dict(v) for k, v in (profile.get("top_codes") or {}).items()
        },
    }
    if include_smd_meta or "anc" in profile:
        out["anc"] = profile.get("anc", "")
    if include_smd_meta or "rep_name" in profile:
        out["rep_name"] = profile.get("rep_name", "")
    return out

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def build_map():
    with open(os.path.join(BASE_DIR, "data", "geography_stats.json"), "r", encoding="utf-8") as f:
        geo = json.load(f)
    with open(os.path.join(BASE_DIR, "data", "summary_top.json"), "r", encoding="utf-8") as f:
        summary = json.load(f)
    with open(os.path.join(BASE_DIR, "data", "dc_wards.geojson"), "r", encoding="utf-8") as f:
        wards_geojson = json.load(f)
    with open(os.path.join(BASE_DIR, "data", "dc_ancs.geojson"), "r", encoding="utf-8") as f:
        ancs_geojson = json.load(f)
    with open(os.path.join(BASE_DIR, "data", "dc_smds.geojson"), "r", encoding="utf-8") as f:
        smds_geojson = json.load(f)

    for feat in smds_geojson.get("features", []):
        props = feat.get("properties", {})
        smd_id = str(props.get("SMD_ID", "")).strip()
        if smd_id and smd_id in geo.get("smds", {}):
            geo["smds"][smd_id]["anc"] = str(props.get("ANC_ID", "")).strip()
            geo["smds"][smd_id]["rep_name"] = str(props.get("REP_NAME", "")).strip()

    wards_gj_slim = slim_geojson(wards_geojson, keep_props=("WARD",), decimals=5, simplify_tolerance=0.00015)
    ancs_gj_slim = slim_geojson(ancs_geojson, keep_props=("ANC_ID",), decimals=5, simplify_tolerance=0.00008)
    smds_gj_slim = slim_geojson(smds_geojson, keep_props=("SMD_ID",), decimals=5, simplify_tolerance=0.00005)

    packed_wards = {k: _pack_geo_profile(v) for k, v in geo.get("wards", {}).items()}
    packed_ancs = {k: _pack_geo_profile(v) for k, v in geo.get("ancs", {}).items()}
    packed_smds = {k: _pack_geo_profile(v, include_smd_meta=True) for k, v in geo.get("smds", {}).items()}

    anc_meta = {
        k: {
            "ward": v.get("ward", ""),
            "wards": v.get("wards", []),
            "councilmember": v.get("councilmember", ""),
        }
        for k, v in packed_ancs.items()
    }
    smd_meta = {
        k: {
            "anc": v.get("anc", ""),
            "ward": v.get("ward", ""),
            "rep_name": v.get("rep_name", ""),
        }
        for k, v in packed_smds.items()
    }

    web_dir = os.path.join(BASE_DIR, "data", "web")
    atomic_write_json(os.path.join(web_dir, "ancs_geo.json"), ancs_gj_slim, separators=(",", ":"))
    atomic_write_json(os.path.join(web_dir, "smds_geo.json"), smds_gj_slim, separators=(",", ":"))
    atomic_write_json(os.path.join(web_dir, "ancs_stats.json"), packed_ancs, separators=(",", ":"))
    atomic_write_json(os.path.join(web_dir, "smds_stats.json"), packed_smds, separators=(",", ":"))

    inline_geo = {
        "wards": packed_wards,
        "ancs": {},
        "smds": {},
        "map_dynamic_codes": geo["map_dynamic_codes"],
    }

    categories = [c["category"] for c in summary["categories"]]
    dynamic_codes = geo["map_dynamic_codes"]
    meta = summary.get("metadata", {})
    total_ytd = meta.get("total_2026_ytd", 0)
    city_summary = {
        "count_2026_ytd": meta.get("total_2026_ytd", 0),
        "count_2025_ytd": meta.get("total_2025_ytd", 0),
        "yoy_pct": meta.get("yoy_pct", 0.0),
        "d30_yoy_pct": meta.get("d30_yoy_pct", 0.0),
        "open_count": meta.get("open_backlog_2026", 0),
        "open_pct": round((meta.get("open_backlog_2026", 0) / total_ytd * 100.0), 1) if total_ytd else 0.0,
        "top_requests": [
            {
                "service_desc": sq.get("service_desc", ""),
                "count_2026_ytd": sq.get("count_2026_ytd", 0),
                "share_pct": round((sq.get("count_2026_ytd", 0) / total_ytd * 100.0), 1) if total_ytd else 0.0,
            }
            for sq in summary.get("service_queries", [])[:6]
        ],
    }

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>DC 311 Sentinel • Interactive Ward & ANC Map Explorer</title>
{COMMON_HEAD_FONTS}
  <link rel="stylesheet" href="assets/vendor/leaflet/leaflet.css">
  <script src="assets/vendor/leaflet/leaflet.js"></script>
  <script src="assets/vendor/jspdf/jspdf.umd.min.js"></script>
  <script src="assets/vendor/html2canvas/html2canvas.min.js"></script>
  <style>
{COMMON_CSS}
    body {{
      padding-bottom: 0;
      overflow: hidden;
      height: 100vh;
      height: 100dvh;
      display: flex;
      flex-direction: column;
    }}

    .leaflet-container, .leaflet-popup, .leaflet-control, .leaflet-tooltip {{
      font-family: var(--font-mono) !important;
    }}

    /* Full-Viewport Map Workspace */
    .map-workspace {{
      position: relative;
      flex: 1;
      width: 100%;
      min-height: 0;
      overflow: hidden;
    }}

    .map-loading-pill {{
      position: absolute;
      top: 14px;
      left: 50%;
      transform: translateX(-50%);
      z-index: 900;
      background: var(--bg-panel);
      border: 1px solid var(--border);
      border-radius: 2px;
      padding: 6px 12px;
      font-size: 11px;
      font-weight: 700;
      color: var(--text-main);
      box-shadow: var(--card-shadow);
      display: none;
    }}

    .map-loading-pill.is-visible {{
      display: block;
    }}

    #map-canvas {{
      width: 100%;
      height: 100%;
      background: var(--bg-page);
    }}

    /* Floating Left Control Panel */
    .control-panel {{
      position: absolute;
      top: 14px;
      left: 14px;
      width: 335px;
      max-height: calc(100vh - 140px);
      overflow-y: auto;
      background: var(--bg-panel);
      backdrop-filter: blur(12px);
      -webkit-backdrop-filter: blur(12px);
      border: 1px solid var(--border);
      border-radius: 2px;
      padding: 14px;
      z-index: 500;
      box-shadow: var(--card-shadow);
      transition: background 0.2s, border-color 0.2s;
    }}

    .control-divider {{
      border-top: 1px solid var(--border);
      margin: 10px 0;
    }}

    .sidebar-label {{
      font-size: 12px;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--text-main);
      display: block;
      margin-bottom: 6px;
    }}

    .sidebar-select {{
      width: 100%;
      background: var(--bg-surface);
      border: 1px solid var(--border);
      color: var(--text-main);
      padding: 5px 8px;
      border-radius: 2px;
      font-size: 11px;
      margin-bottom: 8px;
    }}

    .sidebar-select:focus {{
      outline: none;
      border-color: var(--border-focus);
    }}

    .sidebar-select:disabled {{
      opacity: 0.4;
      cursor: not-allowed;
    }}

    .search-box {{
      margin-bottom: 10px;
    }}

    .search-box input {{
      width: 100%;
      background: var(--bg-surface);
      border: 1px solid var(--border);
      color: var(--text-main);
      padding: 5px 8px;
      border-radius: 2px;
      font-size: 11px;
    }}

    .search-box input:focus {{
      outline: none;
      border-color: var(--border-focus);
    }}

    .hierarchy-container {{
      display: flex;
      flex-direction: column;
      gap: 6px;
    }}

    .hierarchy-row {{
      display: flex;
      align-items: center;
      gap: 8px;
    }}

    .hierarchy-label {{
      width: 44px;
      font-size: 10px;
      font-weight: 700;
      color: var(--text-dim);
      text-transform: uppercase;
      flex-shrink: 0;
    }}

    .hierarchy-row .sidebar-select {{
      flex: 1;
      min-width: 0;
      margin-bottom: 0;
    }}

    /* Floating Right Inspector Panel */
    .inspector-panel {{
      position: absolute;
      top: 14px;
      right: 14px;
      width: 335px;
      max-height: calc(100vh - 96px);
      overflow-y: auto;
      background: var(--bg-panel);
      backdrop-filter: blur(12px);
      -webkit-backdrop-filter: blur(12px);
      border: 1px solid var(--border);
      border-radius: 2px;
      padding: 14px;
      z-index: 500;
      box-shadow: var(--card-shadow);
      transition: background 0.2s, border-color 0.2s;
    }}

    .inspector-header {{
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      margin-bottom: 8px;
      padding-bottom: 6px;
      border-bottom: 1px solid var(--border);
    }}

    .inspector-title {{
      font-size: 15px;
      font-weight: 800;
      color: var(--text-main);
      letter-spacing: -0.01em;
    }}

    .inspector-sub {{
      font-size: 10px;
      color: var(--text-dim);
      margin-top: 2px;
    }}

    .kw-vacant {{
      color: var(--warning-color);
      font-weight: 700;
    }}

    .vacant-link {{
      color: var(--accent);
      text-decoration: underline;
      margin-left: 4px;
      font-weight: 600;
      transition: color 0.15s ease;
    }}

    .vacant-link:hover {{
      color: var(--accent-hover);
    }}

    .inspector-filter-pill {{
      font-size: 10px;
      font-weight: 700;
      color: var(--text-muted);
      background: var(--bg-input);
      border: 1px solid var(--border);
      border-radius: 2px;
      padding: 4px 8px;
      margin-bottom: 8px;
    }}

    .inspector-stat-grid {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 6px;
      margin-bottom: 10px;
    }}

    .stat-tile {{
      background: var(--bg-surface);
      border: 1px solid var(--border);
      border-radius: 2px;
      padding: 6px 8px;
    }}

    .stat-tile-lbl {{
      font-size: 9px;
      color: var(--text-dim);
      text-transform: uppercase;
      font-weight: 700;
    }}

    .stat-tile-val {{
      font-size: 15px;
      font-weight: 800;
      color: var(--text-main);
    }}

    .inspector-details {{
      font-size: 11px;
      color: var(--text-muted);
      line-height: 1.45;
    }}

    .inspector-section-title {{
      font-size: 10px;
      font-weight: 700;
      text-transform: uppercase;
      color: var(--text-muted);
      margin: 10px 0 4px 0;
      letter-spacing: 0.03em;
    }}

    .inspector-list-row {{
      display: flex;
      justify-content: space-between;
      gap: 8px;
      font-size: 11px;
      padding: 3px 0;
      border-bottom: 1px dashed var(--border);
    }}

    /* Floating Bottom-Left Legend Panel */
    .legend-panel {{
      position: absolute;
      bottom: 20px;
      left: 14px;
      background: var(--bg-panel);
      backdrop-filter: blur(12px);
      -webkit-backdrop-filter: blur(12px);
      border: 1px solid var(--border);
      border-radius: 2px;
      padding: 8px 12px;
      z-index: 500;
      font-size: 10px;
      box-shadow: var(--card-shadow);
      transition: opacity 0.2s ease, background 0.2s, border-color 0.2s;
      min-width: 190px;
      max-width: 280px;
    }}

    .legend-title {{
      font-weight: 700;
      color: var(--text-main);
      font-size: 10px;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      line-height: 1.3;
      margin-bottom: 6px;
    }}

    .legend-scale {{
      display: flex;
      align-items: center;
      gap: 2px;
      width: 100%;
    }}

    .scale-box {{
      flex: 1;
      min-width: 24px;
      height: 10px;
      border-radius: 2px;
      border: 1px solid rgba(0, 0, 0, 0.15);
    }}

    .scale-labels {{
      display: flex;
      justify-content: space-between;
      color: var(--text-dim);
      font-size: 9px;
      margin-top: 4px;
      gap: 8px;
    }}

    /* Leaflet Tooltips & Attribution */
    .leaflet-tooltip-map {{
      background: var(--bg-panel) !important;
      border: 1px solid var(--border-dark) !important;
      color: var(--text-main) !important;
      border-radius: 2px !important;
      padding: 6px 10px !important;
      font-family: var(--font-mono) !important;
      box-shadow: var(--card-shadow) !important;
    }}

    .leaflet-control-attribution {{
      background: var(--bg-panel) !important;
      backdrop-filter: blur(8px);
      color: var(--text-dim) !important;
      border: 1px solid var(--border) !important;
      border-radius: 2px !important;
      padding: 3px 8px !important;
      font-size: 10px !important;
      font-family: var(--font-mono) !important;
      margin: 0 10px 10px 0 !important;
      box-shadow: var(--card-shadow) !important;
    }}

    .leaflet-control-attribution a {{
      color: var(--accent) !important;
      text-decoration: none !important;
    }}

    .leaflet-control-attribution a:hover {{
      text-decoration: underline !important;
    }}

    /* Mobile controls hidden on desktop */
    .mobile-fab {{ display: none; }}
    .drawer-backdrop {{ display: none; }}
    .sheet-handle {{ display: none; }}
    .mobile-control-header {{ display: none; }}
    .mobile-inspector-toggle {{ display: none; }}

    @media (max-width: 768px) {{
      .site-nav {{
        padding: 8px 12px;
        flex-wrap: wrap;
        gap: 6px;
      }}
      .nav-subtitle {{
        display: none;
      }}
      .nav-links {{
        width: 100%;
        overflow-x: auto;
        padding-bottom: 2px;
        gap: 6px;
        -webkit-overflow-scrolling: touch;
      }}
      .nav-link, .btn-action {{
        font-size: 11px;
        padding: 5px 8px;
        white-space: nowrap;
        flex-shrink: 0;
      }}
      .map-workspace {{
        min-height: 0;
      }}

      /* Control Panel -> Bottom Drawer */
      .control-panel {{
        position: fixed;
        bottom: 0;
        left: 0;
        right: 0;
        top: auto;
        width: 100%;
        max-height: 82vh;
        border-radius: 2px 2px 0 0;
        border-left: none;
        border-right: none;
        border-bottom: none;
        padding: 0 14px env(safe-area-inset-bottom, 20px) 14px;
        z-index: 700;
        transform: translateY(100%);
        transition: transform 0.32s cubic-bezier(0.32, 0.72, 0, 1);
        overflow-y: auto;
        -webkit-overflow-scrolling: touch;
        will-change: transform;
      }}
      .control-panel.is-open {{
        transform: translateY(0);
      }}
      .mobile-control-header {{
        display: flex;
        flex-direction: column;
        align-items: center;
        padding-bottom: 8px;
        cursor: grab;
        user-select: none;
        -webkit-user-select: none;
        touch-action: none;
      }}
      .mobile-control-title {{
        font-size: 12px;
        font-weight: 800;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        color: var(--text-main);
      }}

      /* Inspector Panel -> Two-Snap Bottom Drawer */
      .inspector-panel {{
        position: fixed;
        bottom: 0;
        left: 0;
        right: 0;
        top: auto;
        width: 100%;
        border-radius: 2px 2px 0 0;
        border-left: none;
        border-right: none;
        border-bottom: none;
        padding: 0 14px env(safe-area-inset-bottom, 20px) 14px;
        z-index: 650;
        transform: translateY(100%);
        transition: transform 0.32s cubic-bezier(0.32, 0.72, 0, 1);
        overflow: hidden;
        will-change: transform;
        max-height: 65vh;
        box-shadow: 0 -6px 24px rgba(0, 0, 0, 0.25);
      }}
      .inspector-panel.is-peek {{
        transform: translateY(0);
        max-height: 145px;
        overflow: hidden;
      }}
      .inspector-panel.is-expanded {{
        transform: translateY(0);
        max-height: 65vh;
        overflow-y: auto;
        -webkit-overflow-scrolling: touch;
      }}
      .inspector-header {{
        align-items: center;
        cursor: pointer;
        padding-bottom: 4px;
      }}
      .mobile-inspector-toggle {{
        display: flex;
        align-items: center;
        justify-content: center;
        min-width: 44px;
        min-height: 44px;
        font-size: 13px;
        font-weight: 800;
        color: var(--accent);
      }}
      .sheet-handle {{
        display: block;
        width: 36px;
        height: 4px;
        border-radius: 2px;
        background: var(--border-dark);
        margin: 10px auto 8px auto;
        flex-shrink: 0;
        cursor: grab;
        touch-action: none;
      }}

      .mobile-fab {{
        display: flex;
        position: fixed;
        bottom: 20px;
        left: 16px;
        z-index: 800;
        background: var(--bg-panel);
        backdrop-filter: blur(12px);
        -webkit-backdrop-filter: blur(12px);
        border: 1px solid var(--border);
        border-radius: 2px;
        padding: 10px 16px;
        font-size: 12px;
        font-weight: 700;
        color: var(--text-main);
        cursor: pointer;
        box-shadow: 0 4px 16px rgba(0, 0, 0, 0.22);
        align-items: center;
        gap: 6px;
        min-height: 44px;
        min-width: 44px;
        transition: background 0.15s, transform 0.15s;
      }}
      .mobile-fab:active {{
        transform: scale(0.96);
        background: var(--bg-input);
      }}

      .drawer-backdrop {{
        display: none;
        position: fixed;
        inset: 0;
        background: rgba(0, 0, 0, 0.38);
        z-index: 600;
      }}
      .drawer-backdrop.is-visible {{
        display: block;
      }}

      .legend-panel {{
        position: fixed;
        bottom: 80px;
        left: 16px;
        right: auto;
        padding: 6px 10px;
        max-width: calc(100vw - 80px);
        z-index: 500;
      }}
      body.drawer-active .legend-panel,
      body.drawer-active .mobile-fab,
      body.drawer-active .leaflet-bottom.leaflet-right {{
        opacity: 0;
        pointer-events: none;
      }}

      .leaflet-bottom.leaflet-right {{
        display: block;
        position: fixed !important;
        bottom: 20px;
        right: 12px;
        left: auto;
        top: auto;
        z-index: 400;
        pointer-events: none;
        transition: opacity 0.2s ease;
      }}
      .leaflet-bottom.leaflet-right .leaflet-control {{
        margin: 0 0 6px 0 !important;
        pointer-events: auto;
      }}
      .leaflet-control-attribution {{
        max-width: min(240px, calc(100vw - 120px)) !important;
        text-align: right;
        font-size: 9px !important;
        margin: 0 !important;
      }}

      .sidebar-select, #geo-search, #stream-search {{
        min-height: 44px;
        font-size: 13px;
      }}
    }}

    @media print {{
      body {{
        overflow: visible !important;
        height: auto !important;
      }}
      .map-workspace {{
        height: 6.8in !important;
        width: 100% !important;
      }}
      .control-panel, .mobile-fab, .drawer-backdrop, .leaflet-control-zoom {{
        display: none !important;
      }}
      .inspector-panel {{
        position: static !important;
        width: 100% !important;
        max-height: none !important;
        margin-top: 12px;
        box-shadow: none !important;
      }}
    }}
  </style>
</head>
<body>
{render_nav("map.html", extra_buttons='<button type="button" onclick="exportMapPdf()" class="btn-action">Export Map (PDF)</button>\n      <button type="button" onclick="exportMapPng()" class="btn-action">Export Map (PNG)</button>')}

  <main class="map-workspace" id="map-interactive">
    <div id="map-canvas"></div>
    <div id="map-loading-pill" class="map-loading-pill" role="status" aria-live="polite">Loading layer...</div>

    <!-- Mobile FAB: opens Layers & Filters drawer -->
    <button type="button" class="mobile-fab" id="mobile-fab-filters" onclick="toggleDrawer('control')" aria-label="Open map layers" aria-expanded="false">
      ☰ Layers
    </button>

    <!-- Backdrop: tap to dismiss any open drawer -->
    <div class="drawer-backdrop" id="drawer-backdrop" onclick="closeAllDrawers()" aria-hidden="true"></div>

    <!-- Floating Left Control Panel -->
    <aside class="control-panel" id="control-panel">
      <div class="mobile-control-header" id="ctrl-sheet-handle">
        <div class="sheet-handle"></div>
        <div class="mobile-control-title">Filters &amp; Layers</div>
      </div>

      <label class="sidebar-label" for="stream-search">Request Types</label>
      <div class="search-box" style="margin-bottom:6px;">
        <input type="search" id="stream-search" placeholder="Search request code, name, or category..." oninput="handleStreamSearch(this.value)">
      </div>
      <select id="stream-select" class="sidebar-select" style="margin-bottom:0;" onchange="updateMapChoropleth()">
        <option value="ALL">All 311 Service Requests</option>
        <optgroup label="Operational Category Families ({len(categories)})">
          {''.join(f'<option value="CAT:{escape(c)}">Category: {escape(c)}</option>' for c in categories)}
        </optgroup>
        <optgroup label="All Specific Service Requests ({len(dynamic_codes)})">
          {''.join(f'<option value="CODE:{escape(d["service_code"])}">{escape(d["service_desc"])} [{escape(d["service_code"])}]</option>' for d in dynamic_codes)}
        </optgroup>
      </select>

      <div class="control-divider"></div>

      <label class="sidebar-label" for="metric-select">Choropleth Metric</label>
      <select id="metric-select" class="sidebar-select" style="margin-bottom:0;" onchange="updateMapChoropleth()">
        <option value="c26">2026 YTD Request Volume</option>
        <option value="lq">Location Quotient (LQ Concentration)</option>
        <option value="yoy_pct">Same-Period YoY % Change (2026 vs 2025)</option>
        <option value="d30_pct">Last 30 Days YoY % Change</option>
        <option value="open_pct">Open Backlog %</option>
      </select>

      <div class="control-divider"></div>

      <label class="sidebar-label" for="geo-search">Geographic Subset</label>
      <div class="search-box">
        <input type="search" id="geo-search" aria-label="Search SMD, ANC, or Ward" placeholder="Search SMD (e.g. 5E03), ANC, or Ward..." oninput="handleGeoSearch(this.value)">
      </div>

      <div class="hierarchy-container">
        <div class="hierarchy-row">
          <label class="hierarchy-label" for="ward-filter-select">Ward</label>
          <select class="sidebar-select" id="ward-filter-select" onchange="handleWardDropdown(this.value)">
            <option value="all">All Wards (Citywide)</option>
          </select>
        </div>
        <div class="hierarchy-row" id="anc-filter-row">
          <label class="hierarchy-label" for="anc-filter-select">ANC</label>
          <select class="sidebar-select" id="anc-filter-select" onchange="handleAncDropdown(this.value)" disabled>
            <option value="all">&mdash; Select Ward First &mdash;</option>
          </select>
        </div>
        <div class="hierarchy-row" id="smd-filter-row">
          <label class="hierarchy-label" for="smd-filter-select">SMD</label>
          <select class="sidebar-select" id="smd-filter-select" onchange="handleSmdDropdown(this.value)" disabled>
            <option value="all">&mdash; Select ANC First &mdash;</option>
          </select>
        </div>
      </div>

      <div class="control-divider"></div>

      <button type="button" id="btn-reset-default" class="btn-action" style="width:100%;text-align:center;padding:7px 10px;font-weight:700;border-radius:2px;" onclick="resetToDefault()">Reset to Default</button>
    </aside>

    <!-- Floating Right Inspector Panel -->
    <aside class="inspector-panel" id="inspector-panel">
      <div class="sheet-handle" id="insp-sheet-handle"></div>
      <div class="inspector-header" id="insp-header" onclick="handleInspectorHeaderTap()">
        <div>
          <div class="inspector-title" id="insp-title">District of Columbia</div>
          <div class="inspector-sub" id="insp-sub">Citywide Performance Summary</div>
        </div>
        <div class="mobile-inspector-toggle" id="insp-toggle-icon">▴</div>
      </div>
      <div id="insp-body">
        <!-- Populated dynamically -->
      </div>
    </aside>

    <!-- Floating Bottom-Left Legend Panel -->
    <div class="legend-panel" id="legend-panel">
      <div class="legend-title" id="legend-title">2026 YTD Request Volume</div>
      <div class="legend-scale" id="legend-scale"></div>
      <div class="scale-labels" id="legend-labels"></div>
    </div>
  </main>
  <div style="display:none;">
{render_footer(meta.get("cutoff_date"))}
  </div>

{COMMON_THEME_AND_SORT_JS}
  <script>
    const GEO_STATS = {safe_json_for_script(inline_geo)};
    const ANC_META = {safe_json_for_script(anc_meta)};
    const SMD_META = {safe_json_for_script(smd_meta)};
    const CITY_SUMMARY = {safe_json_for_script(city_summary)};
    const WARDS_GJ = {safe_json_for_script(wards_gj_slim)};
    let ANCS_GJ = null;
    let SMDS_GJ = null;

    // Colorblind-safe single-hue and diverging Blue-Grey-Orange ramps per Agents.md §3
    const RAMPS = {{
      volume: ['#dbeafe', '#93c5fd', '#60a5fa', '#2563eb', '#1e3a8a'],
      lq:     ['#f3e8ff', '#d8b4fe', '#c084fc', '#9333ea', '#581c87'],
      surge:  ['#2563eb', '#93c5fd', '#e4e4e7', '#fb923c', '#c2410c'],
      open:   ['#fef3c7', '#fde68a', '#fbbf24', '#d97706', '#92400e']
    }};

    const METRIC_ACCENTS = {{
      c26: '#2563eb',
      lq: '#7c3aed',
      yoy_pct: '#dc2626',
      d30_pct: '#dc2626',
      open_pct: '#d97706'
    }};

    const METRIC_LABELS = {{
      c26: '2026 YTD Volume',
      lq: 'Location Quotient (LQ)',
      yoy_pct: 'Same-Period YoY %',
      d30_pct: 'Last 30 Days YoY %',
      open_pct: 'Open Backlog %'
    }};

    let map = null;
    let tileLayer = null;
    let choroLayer = null;
    let wardOutlineLayer = null;
    let activeHoverLayer = null;

    let currentGeoLevel = 'WARD';
    let selectedWardNum = null;
    let selectedAncId = null;
    let selectedFeatureId = null;
    let currentQuantiles = {{ minV: 0, maxV: 1, q20: 0, q40: 0, q60: 0, q80: 0 }};

    const choroTooltip = L.tooltip({{
      sticky: true,
      direction: 'top',
      className: 'leaflet-tooltip-map',
      offset: [0, -10]
    }});

    function getTileUrl() {{
      const dark = document.documentElement.getAttribute('data-theme') === 'dark';
      return dark ? 'tiles/blacklite/{{z}}/{{x}}/{{y}}.png' : 'tiles/light/{{z}}/{{x}}/{{y}}.png';
    }}

    function initMap() {{
      map = L.map('map-canvas', {{
        center: [38.8938, -77.0145],
        zoom: 12,
        zoomControl: false,
        minZoom: 11,
        maxZoom: 17,
        scrollWheelZoom: true
      }});

      L.control.zoom({{ position: 'bottomright' }}).addTo(map);

      map.createPane('tonerBasePane');
      map.getPane('tonerBasePane').style.zIndex = 200;

      map.createPane('choroPane');
      map.getPane('choroPane').style.zIndex = 350;

      map.createPane('wardPane');
      map.getPane('wardPane').style.zIndex = 390;

      tileLayer = L.tileLayer(getTileUrl(), {{
        pane: 'tonerBasePane',
        maxNativeZoom: 17,
        maxZoom: 17,
        attribution: 'Tiles: Stamen Design (CC BY 3.0) | Data: Open Data DC'
      }}).addTo(map);

      map.attributionControl.setPrefix('<a href="https://leafletjs.com" target="_blank" rel="noopener">Leaflet</a>');

      /*
      // Contingency U.S. Census Bureau TIGERweb fallback configuration:
      // https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/tigerWMS_Current/MapServer
      */

      initStreamCatalog();
      populateWardDropdown();
      initMobileHandling();
      renderWardPermanentBoundaries();
      updateMapChoropleth();
    }}

    let streamAllOption = null;
    let streamGroupCatalog = [];

    function initStreamCatalog() {{
      const sel = document.getElementById('stream-select');
      if (!sel) return;
      const topOpt = sel.querySelector(':scope > option[value="ALL"]');
      streamAllOption = topOpt ? {{ value: topOpt.value, text: topOpt.text }} : null;
      streamGroupCatalog = Array.from(sel.querySelectorAll(':scope > optgroup')).map(og => ({{
        label: og.label,
        options: Array.from(og.querySelectorAll('option')).map(o => ({{
          value: o.value,
          text: o.text,
          search: (o.text + ' ' + o.value).toLowerCase()
        }}))
      }}));
    }}

    function handleStreamSearch(query) {{
      const sel = document.getElementById('stream-select');
      if (!sel || !streamGroupCatalog.length) return;
      const q = (query || '').trim().toLowerCase();
      const prevVal = sel.value;

      sel.innerHTML = '';
      if (!q && streamAllOption) {{
        const opt = document.createElement('option');
        opt.value = streamAllOption.value;
        opt.text = streamAllOption.text;
        sel.appendChild(opt);
      }}

      const matches = [];
      streamGroupCatalog.forEach(grp => {{
        const filtered = q ? grp.options.filter(o => o.search.includes(q)) : grp.options;
        if (!filtered.length) return;
        const og = document.createElement('optgroup');
        og.label = q ? `${{grp.label.replace(/\\s*\\(\\d+\\)$/, '')}} (${{filtered.length}})` : grp.label;
        filtered.forEach(o => {{
          const opt = document.createElement('option');
          opt.value = o.value;
          opt.text = o.text;
          og.appendChild(opt);
          matches.push(o);
        }});
        sel.appendChild(og);
      }});

      if (!q) {{
        sel.value = prevVal || 'ALL';
        if (sel.value !== prevVal) sel.value = 'ALL';
        return;
      }}

      if (!matches.length) {{
        const opt = document.createElement('option');
        opt.value = 'ALL';
        opt.text = 'No matching requests (showing All)';
        sel.appendChild(opt);
        sel.value = 'ALL';
        if (prevVal !== 'ALL') updateMapChoropleth();
        return;
      }}

      const exactCode = matches.find(o => o.value.toLowerCase() === `code:${{q}}`);
      const nextVal = exactCode ? exactCode.value : matches[0].value;
      sel.value = nextVal;
      if (nextVal !== prevVal) {{
        updateMapChoropleth();
      }}
    }}

    function formatRepName(name) {{
      if (!name) return '';
      const trimmed = name.trim();
      if (trimmed.toUpperCase() === 'VACANT') return 'Vacant';
      if (trimmed.toUpperCase() === 'ZACHARY ADAMS' || trimmed.toUpperCase() === 'ZACH ADAMS') return 'Zach Adams';
      return trimmed
        .toLowerCase()
        .replace(/(?:^|\\s|[-"'(])\\S/g, c => c.toUpperCase())
        .replace(/\\bMc([a-z])/g, (_, ch) => 'Mc' + ch.toUpperCase())
        .replace(/\\bO'([a-z])/g, (_, ch) => "O'" + ch.toUpperCase());
    }}

    function parseAncKey(anc) {{
      const s = String(anc || '').trim();
      if (s.startsWith('3/4G')) return [3, 'G', s];
      const m = s.match(/^(\\d+)([A-Z]+)(.*)$/);
      return m ? [Number(m[1]), m[2], m[3]] : [99, s, ''];
    }}

    function compareAnc(a, b) {{
      const ka = parseAncKey(a);
      const kb = parseAncKey(b);
      if (ka[0] !== kb[0]) return ka[0] - kb[0];
      if (ka[1] !== kb[1]) return ka[1].localeCompare(kb[1]);
      return ka[2].localeCompare(kb[2]);
    }}

    function compareSmd(a, b) {{
      const ka = parseAncKey(a);
      const kb = parseAncKey(b);
      if (ka[0] !== kb[0]) return ka[0] - kb[0];
      if (ka[1] !== kb[1]) return ka[1].localeCompare(kb[1]);
      return ka[2].localeCompare(kb[2]);
    }}

    const _geoLoadPromises = {{}};

    function setLoadingPill(visible, text) {{
      const pill = document.getElementById('map-loading-pill');
      if (!pill) return;
      if (text) pill.textContent = text;
      pill.classList.toggle('is-visible', !!visible);
    }}

    async function ensureGeoLevelLoaded(level) {{
      if (level === 'WARD') return;
      const isAnc = level === 'ANC';
      if (isAnc && ANCS_GJ && Object.keys(GEO_STATS.ancs || {{}}).length > 0) return;
      if (!isAnc && SMDS_GJ && Object.keys(GEO_STATS.smds || {{}}).length > 0) return;
      if (_geoLoadPromises[level]) return _geoLoadPromises[level];

      const geoUrl = isAnc ? 'data/web/ancs_geo.json' : 'data/web/smds_geo.json';
      const statsUrl = isAnc ? 'data/web/ancs_stats.json' : 'data/web/smds_stats.json';
      setLoadingPill(true, `Loading ${{isAnc ? '46 ANCs' : '345 SMDs'}}...`);

      _geoLoadPromises[level] = Promise.all([
        fetch(geoUrl).then(r => {{ if (!r.ok) throw new Error(`HTTP ${{r.status}}`); return r.json(); }}),
        fetch(statsUrl).then(r => {{ if (!r.ok) throw new Error(`HTTP ${{r.status}}`); return r.json(); }})
      ]).then(([gj, stats]) => {{
        if (isAnc) {{
          ANCS_GJ = gj;
          GEO_STATS.ancs = stats;
        }} else {{
          SMDS_GJ = gj;
          GEO_STATS.smds = stats;
        }}
      }}).catch(err => {{
        delete _geoLoadPromises[level];
        throw err;
      }}).finally(() => {{
        setLoadingPill(false);
      }});

      return _geoLoadPromises[level];
    }}

    function getGeoConfig(geoLevel) {{
      if (geoLevel === 'WARD') {{
        return {{ profilesDict: GEO_STATS.wards || {{}}, gj: WARDS_GJ, idProp: 'WARD' }};
      }}
      if (geoLevel === 'SMD') {{
        return {{ profilesDict: GEO_STATS.smds || {{}}, gj: SMDS_GJ, idProp: 'SMD_ID' }};
      }}
      return {{ profilesDict: GEO_STATS.ancs || {{}}, gj: ANCS_GJ, idProp: 'ANC_ID' }};
    }}

    function populateWardDropdown() {{
      const wSel = document.getElementById('ward-filter-select');
      if (!wSel) return;
      const wards = Object.keys(GEO_STATS.wards).sort((a, b) => Number(a) - Number(b));
      wSel.innerHTML = '<option value="all">All Wards (Citywide)</option>' +
        wards.map(w => {{
          const p = GEO_STATS.wards[w];
          return `<option value="${{escapeHtml(w)}}">Ward ${{escapeHtml(w)}} &bull; ${{escapeHtml(p.councilmember)}}</option>`;
        }}).join('');
    }}

    function populateAncDropdown(wardVal) {{
      const aSel = document.getElementById('anc-filter-select');
      if (!aSel) return;
      if (!wardVal || wardVal === 'all') {{
        aSel.innerHTML = '<option value="all">&mdash; Select Ward First &mdash;</option>';
        aSel.disabled = true;
        populateSmdDropdown('all');
        return;
      }}
      const ancSource = Object.keys(GEO_STATS.ancs || {{}}).length ? GEO_STATS.ancs : ANC_META;
      const ancs = Object.keys(ancSource)
        .filter(id => {{
          const entry = ancSource[id];
          if (Array.isArray(entry.wards) && entry.wards.length) {{
            return entry.wards.map(String).includes(String(wardVal));
          }}
          return String(entry.ward) === String(wardVal);
        }})
        .sort(compareAnc);
      aSel.innerHTML = `<option value="all">All ANCs in Ward ${{escapeHtml(wardVal)}}</option>` +
        ancs.map(id => `<option value="${{escapeHtml(id)}}">ANC ${{escapeHtml(id)}}</option>`).join('');
      aSel.disabled = false;
    }}

    function populateSmdDropdown(ancVal) {{
      const sSel = document.getElementById('smd-filter-select');
      if (!sSel) return;
      if (!ancVal || ancVal === 'all') {{
        sSel.innerHTML = '<option value="all">&mdash; Select ANC First &mdash;</option>';
        sSel.disabled = true;
        return;
      }}
      const smdSource = Object.keys(GEO_STATS.smds || {{}}).length ? GEO_STATS.smds : SMD_META;
      const smds = Object.keys(smdSource)
        .filter(id => smdSource[id].anc === ancVal)
        .sort(compareSmd);
      sSel.innerHTML = `<option value="all">All SMDs in ANC ${{escapeHtml(ancVal)}}</option>` +
        smds.map(id => {{
          const rep = formatRepName(smdSource[id].rep_name);
          const repLabel = rep ? ` &bull; ${{escapeHtml(rep)}}` : '';
          return `<option value="${{escapeHtml(id)}}">SMD ${{escapeHtml(id)}}${{repLabel}}</option>`;
        }}).join('');
      sSel.disabled = false;
    }}

    function renderWardPermanentBoundaries() {{
      if (wardOutlineLayer) map.removeLayer(wardOutlineLayer);
      const dark = document.documentElement.getAttribute('data-theme') === 'dark';
      wardOutlineLayer = L.geoJSON(WARDS_GJ, {{
        pane: 'wardPane',
        interactive: false,
        style: feature => {{
          const wid = String(feature.properties.WARD).trim();
          const isSelectedWard = selectedWardNum && String(selectedWardNum) === wid;
          return {{
            color: dark ? '#ffffff' : '#000000',
            weight: isSelectedWard ? 4.5 : 3.0,
            dashArray: '2, 5',
            lineCap: 'round',
            fillOpacity: 0
          }};
        }}
      }}).addTo(map);
    }}

    function unpackMetric(raw, fallbackLq) {{
      if (!raw) return null;
      if (Array.isArray(raw)) {{
        return {{
          c26: raw[0] ?? 0,
          c25: raw[1] ?? 0,
          yoy_pct: raw[2] ?? null,
          d30_pct: raw[3] ?? null,
          lq: raw[4] ?? fallbackLq,
          open_pct: raw[5] ?? 0
        }};
      }}
      return raw;
    }}

    function extractMetricObj(profile, streamKey) {{
      if (!profile) return {{ c26: 0, c25: 0, yoy_pct: null, d30_pct: null, lq: 1.0, open_pct: 0 }};
      if (streamKey === 'ALL') {{
        return {{
          c26: profile.count_2026_ytd,
          c25: profile.count_2025_ytd,
          yoy_pct: profile.yoy_pct ?? null,
          d30_pct: profile.d30_yoy_pct ?? null,
          lq: 1.0,
          open_pct: profile.open_pct
        }};
      }}
      if (streamKey.startsWith('CAT:')) {{
        const catName = streamKey.slice(4);
        return unpackMetric((profile.categories || {{}})[catName], 0) || {{ c26: 0, c25: 0, yoy_pct: null, d30_pct: null, lq: 0, open_pct: 0 }};
      }}
      if (streamKey.startsWith('CODE:')) {{
        const code = streamKey.slice(5);
        return unpackMetric((profile.top_codes || {{}})[code], 0) || {{ c26: 0, c25: 0, yoy_pct: null, d30_pct: null, lq: 0, open_pct: 0 }};
      }}
      return {{ c26: 0, c25: 0, yoy_pct: null, d30_pct: null, lq: 1.0, open_pct: 0 }};
    }}

    function getRampForMetric(metric) {{
      if (metric === 'lq') return RAMPS.lq;
      if (metric === 'yoy_pct' || metric === 'd30_pct') return RAMPS.surge;
      if (metric === 'open_pct') return RAMPS.open;
      return RAMPS.volume;
    }}

    function getMetricScale(metric, q) {{
      if (metric === 'c26' || metric === 'open_pct') {{
        const scaleMax = q.maxV > 0 ? q.maxV : (metric === 'c26' ? 10 : 1);
        return {{ scaleMin: 0, scaleMid: scaleMax / 2, scaleMax }};
      }}
      if (metric === 'yoy_pct' || metric === 'd30_pct') {{
        const halfSpan = Math.max(Math.abs(q.minV), Math.abs(q.maxV), 1);
        return {{ scaleMin: -halfSpan, scaleMid: 0, scaleMax: halfSpan }};
      }}
      if (metric === 'lq') {{
        const isFlatOne = q.minV === 1 && q.maxV === 1;
        const halfSpan = isFlatOne ? 1 : Math.max(1 - q.minV, q.maxV - 1, 0.1);
        return {{
          scaleMin: Math.max(0, 1 - halfSpan),
          scaleMid: 1,
          scaleMax: Math.max(q.maxV, 1 + halfSpan)
        }};
      }}
      return {{ scaleMin: q.minV, scaleMid: q.q40, scaleMax: q.maxV }};
    }}

    function pickColor(v, ramp, metric, q) {{
      if (v === null || v === undefined || !Number.isFinite(v)) {{
        const dark = document.documentElement.getAttribute('data-theme') === 'dark';
        return dark ? '#3f3f46' : '#cbd5e1';
      }}
      const {{ scaleMin, scaleMid, scaleMax }} = getMetricScale(metric, q);
      let t;
      if (v <= scaleMid) {{
        const denom = scaleMid - scaleMin;
        t = denom > 0 ? 0.5 * (v - scaleMin) / denom : 0.5;
      }} else {{
        const denom = scaleMax - scaleMid;
        t = denom > 0 ? 0.5 + 0.5 * (v - scaleMid) / denom : 0.5;
      }}
      t = Math.min(1, Math.max(0, t));
      const idx = Math.min(ramp.length - 1, Math.max(0, Math.floor(t * ramp.length)));
      return ramp[idx];
    }}

    function formatMetricValue(v, metric) {{
      if (v === null || v === undefined || !Number.isFinite(v)) return 'N/A';
      if (metric === 'c26') return Math.round(v).toLocaleString();
      if (metric === 'lq') return v.toFixed(2) + 'x';
      const prefix = (metric === 'yoy_pct' || metric === 'd30_pct') && v > 0 ? '+' : '';
      return prefix + v.toFixed(1) + '%';
    }}

    function getFeatureStyle(feature) {{
      const geoLevel = currentGeoLevel;
      const streamKey = document.getElementById('stream-select').value;
      const metric = document.getElementById('metric-select').value;
      const {{ profilesDict, idProp }} = getGeoConfig(geoLevel);

      const id = String(feature.properties[idProp]).trim();
      const p = profilesDict[id];
      const m = extractMetricObj(p, streamKey);
      const rawV = m[metric];
      const v = (rawV !== null && rawV !== undefined && Number.isFinite(rawV)) ? rawV : null;
      const ramp = getRampForMetric(metric);
      const fillColor = pickColor(v, ramp, metric, currentQuantiles);
      const accent = METRIC_ACCENTS[metric] || '#2563eb';
      const dark = document.documentElement.getAttribute('data-theme') === 'dark';
      const baseBorder = dark ? '#3f3f46' : '#18181b';

      if (selectedFeatureId) {{
        if (id === selectedFeatureId) {{
          return {{
            fillColor,
            fillOpacity: 0.92,
            color: accent,
            weight: 3.8,
            opacity: 1
          }};
        }}
        if (geoLevel === 'SMD' && selectedAncId && p && p.anc === selectedAncId) {{
          return {{
            fillColor,
            fillOpacity: 0.42,
            color: accent,
            weight: 1.0,
            opacity: 0.65
          }};
        }}
        if (geoLevel !== 'WARD' && selectedWardNum && p && String(p.ward) === String(selectedWardNum)) {{
          return {{
            fillColor,
            fillOpacity: geoLevel === 'SMD' ? 0.25 : 0.42,
            color: accent,
            weight: 1.0,
            opacity: 0.55
          }};
        }}
        return {{
          fillColor,
          fillOpacity: 0.14,
          color: baseBorder,
          weight: 0.6,
          opacity: 0.25
        }};
      }}

      if (selectedAncId && geoLevel === 'SMD' && p) {{
        if (p.anc === selectedAncId) {{
          return {{
            fillColor,
            fillOpacity: 0.80,
            color: accent,
            weight: 1.4,
            opacity: 0.95
          }};
        }}
        return {{
          fillColor,
          fillOpacity: 0.14,
          color: baseBorder,
          weight: 0.6,
          opacity: 0.25
        }};
      }}

      if (selectedWardNum && geoLevel !== 'WARD' && p) {{
        if (String(p.ward) === String(selectedWardNum)) {{
          return {{
            fillColor,
            fillOpacity: 0.80,
            color: accent,
            weight: geoLevel === 'SMD' ? 1.1 : 1.5,
            opacity: 0.95
          }};
        }}
        return {{
          fillColor,
          fillOpacity: 0.14,
          color: baseBorder,
          weight: 0.6,
          opacity: 0.25
        }};
      }}

      return {{
        fillColor,
        fillOpacity: 0.68,
        color: baseBorder,
        weight: geoLevel === 'WARD' ? 2.0 : (geoLevel === 'ANC' ? 1.1 : 0.7),
        opacity: 0.85
      }};
    }}

    function formatTooltipLocation(geoLevel, id, p) {{
      if (geoLevel === 'WARD') {{
        return {{
          title: `Ward ${{escapeHtml(id)}}`,
          sub: p ? escapeHtml(p.councilmember) : ''
        }};
      }}
      if (geoLevel === 'ANC') {{
        return {{
          title: `ANC ${{escapeHtml(id)}}`,
          sub: p ? `Ward ${{escapeHtml(p.ward)}} &bull; ${{escapeHtml(p.councilmember)}}` : ''
        }};
      }}
      return {{
        title: `SMD ${{escapeHtml(id)}}`,
        sub: p ? `ANC ${{escapeHtml(p.anc)}} &bull; Ward ${{escapeHtml(p.ward)}}` : ''
      }};
    }}

    function updateMapChoropleth() {{
      const geoLevel = currentGeoLevel;
      const streamKey = document.getElementById('stream-select').value;
      const metric = document.getElementById('metric-select').value;

      const {{ profilesDict, gj, idProp }} = getGeoConfig(geoLevel);
      if (!gj || !gj.features) return;

      const vals = [];
      gj.features.forEach(f => {{
        const id = String(f.properties[idProp]).trim();
        const m = extractMetricObj(profilesDict[id], streamKey);
        const rv = m[metric];
        if (rv !== null && rv !== undefined && Number.isFinite(rv)) {{
          vals.push(rv);
        }}
      }});
      vals.sort((a, b) => a - b);
      currentQuantiles = vals.length > 0 ? {{
        minV: vals[0],
        maxV: vals[vals.length - 1],
        q20: vals[Math.floor(vals.length * 0.2)],
        q40: vals[Math.floor(vals.length * 0.4)],
        q60: vals[Math.floor(vals.length * 0.6)],
        q80: vals[Math.floor(vals.length * 0.8)]
      }} : {{ minV: 0, maxV: 0, q20: 0, q40: 0, q60: 0, q80: 0 }};

      activeHoverLayer = null;
      if (choroLayer) map.removeLayer(choroLayer);

      choroLayer = L.geoJSON(gj, {{
        pane: 'choroPane',
        style: getFeatureStyle,
        onEachFeature: (feature, layer) => {{
          const id = String(feature.properties[idProp]).trim();
          const p = profilesDict[id];
          const m = extractMetricObj(p, streamKey);
          const loc = formatTooltipLocation(geoLevel, id, p);
          const accent = METRIC_ACCENTS[metric] || '#2563eb';

          layer.on({{
            mouseover: function(e) {{
              if (activeHoverLayer && activeHoverLayer !== layer) {{
                const prevId = String(activeHoverLayer.feature.properties[idProp]).trim();
                if (!selectedFeatureId || selectedFeatureId !== prevId) {{
                  choroLayer.resetStyle(activeHoverLayer);
                }}
              }}
              activeHoverLayer = layer;
              layer.setStyle({{ weight: 3.8, color: accent, fillOpacity: 0.90, opacity: 1 }});
              if (layer.bringToFront) layer.bringToFront();

              const metricVal = formatMetricValue(m[metric], metric);
              const areaColor = pickColor(m[metric], getRampForMetric(metric), metric, currentQuantiles);
              choroTooltip.setContent(`
                <div style="font-weight:800;font-size:12px;color:var(--text-main);">${{loc.title}}</div>
                <div style="font-size:11px;color:var(--text-dim);">${{loc.sub}}</div>
                <div style="margin-top:4px;font-size:12px;font-weight:700;color:${{areaColor}};">
                  ${{METRIC_LABELS[metric]}}: ${{metricVal}}
                </div>
              `);
              choroTooltip.setLatLng(e.latlng);
              if (!map.hasLayer(choroTooltip)) choroTooltip.openOn(map);
            }},
            mousemove: function(e) {{
              choroTooltip.setLatLng(e.latlng);
            }},
            mouseout: function() {{
              if (!selectedFeatureId || selectedFeatureId !== id) {{
                choroLayer.resetStyle(layer);
              }}
              if (activeHoverLayer === layer) activeHoverLayer = null;
              choroTooltip.close();
            }},
            click: function() {{
              if (selectedFeatureId === id) {{
                resetToDefault();
                return;
              }}
              selectFeatureById(geoLevel, id);
            }}
          }});
        }}
      }}).addTo(map);

      renderWardPermanentBoundaries();
      updateLegend(metric, streamKey);

      if (selectedFeatureId && profilesDict[selectedFeatureId]) {{
        renderSidebarInspector(geoLevel, selectedFeatureId);
      }} else if (selectedAncId && geoLevel === 'SMD') {{
        renderSidebarInspector('ANC', selectedAncId);
      }} else if (selectedWardNum && geoLevel !== 'WARD') {{
        renderWardSummaryInspector(selectedWardNum);
      }} else {{
        renderCitywideInspector();
      }}
    }}

    function updateLegend(metric, streamKey) {{
      const legendPanel = document.getElementById('legend-panel');
      if (!legendPanel) return;
      const ramp = getRampForMetric(metric);
      const streamSel = document.getElementById('stream-select');
      const streamShort = streamKey === 'ALL'
        ? 'All 311 Requests'
        : streamSel.options[streamSel.selectedIndex].text.replace(/^Category:\\s*/, '');

      document.getElementById('legend-title').innerText = `${{METRIC_LABELS[metric]}} - ${{streamShort}}`;
      document.getElementById('legend-scale').innerHTML =
        ramp.map(c => `<div class="scale-box" style="background:${{c}};"></div>`).join('');

      const {{ scaleMin, scaleMid, scaleMax }} = getMetricScale(metric, currentQuantiles);
      document.getElementById('legend-labels').innerHTML = `
        <span>${{formatMetricValue(scaleMin, metric)}}</span>
        <span>${{formatMetricValue(scaleMid, metric)}}</span>
        <span>${{formatMetricValue(scaleMax, metric)}}</span>
      `;
    }}

    function syncSelectionUiAndFocus(geoLevel, id, restyleChoropleth) {{
      if (!choroLayer) return;
      const {{ profilesDict, idProp }} = getGeoConfig(geoLevel);
      const p = profilesDict[id];
      if (!p) return;

      selectedFeatureId = id;
      const validWards = Array.isArray(p.wards) && p.wards.length ? p.wards.map(String) : [String(p.ward || id)];
      if (geoLevel === 'ANC' && selectedWardNum && validWards.includes(String(selectedWardNum))) {{
        // Preserve user's selected Ward when drilling into a multi-ward ANC (e.g., 3/4G, 8F)
      }} else {{
        selectedWardNum = String(p.ward || id);
      }}
      selectedAncId = geoLevel === 'ANC' ? id : (geoLevel === 'SMD' ? p.anc : null);

      const wSel = document.getElementById('ward-filter-select');
      if (wSel) wSel.value = selectedWardNum;
      populateAncDropdown(selectedWardNum);
      const aSel = document.getElementById('anc-filter-select');
      if (selectedAncId) {{
        if (aSel) aSel.value = selectedAncId;
        populateSmdDropdown(selectedAncId);
        const sSel = document.getElementById('smd-filter-select');
        if (sSel) sSel.value = geoLevel === 'SMD' ? id : 'all';
      }} else {{
        if (aSel) aSel.value = 'all';
        populateSmdDropdown('all');
      }}

      if (restyleChoropleth) {{
        choroLayer.setStyle(getFeatureStyle);
        renderWardPermanentBoundaries();
      }}

      let targetLayer = null;
      choroLayer.eachLayer(l => {{
        if (String(l.feature.properties[idProp]).trim() === id) targetLayer = l;
      }});
      if (targetLayer) {{
        if (targetLayer.bringToFront) targetLayer.bringToFront();
        map.fitBounds(targetLayer.getBounds(), {{
          maxZoom: geoLevel === 'WARD' ? 14 : (geoLevel === 'ANC' ? 15 : 16),
          padding: [60, 60],
          animate: true,
          duration: 0.55
        }});
      }}

      renderSidebarInspector(geoLevel, id);
      ensureMobileInspectorOpen();
    }}

    function selectFeatureById(geoLevel, id) {{
      syncSelectionUiAndFocus(geoLevel, id, true);
    }}

    function handleWardDropdown(val) {{
      if (val === 'all') {{
        resetToDefault();
        return;
      }}
      selectedWardNum = String(val);
      selectedAncId = null;
      selectedFeatureId = selectedWardNum;
      if (currentGeoLevel !== 'WARD') {{
        currentGeoLevel = 'WARD';
        updateMapChoropleth();
        syncSelectionUiAndFocus('WARD', selectedWardNum, false);
      }} else {{
        selectFeatureById('WARD', selectedWardNum);
      }}
      collapseMobileControlPanel();
    }}

    async function handleAncDropdown(val) {{
      if (val === 'all') {{
        const wVal = document.getElementById('ward-filter-select').value;
        handleWardDropdown(wVal);
        return;
      }}
      try {{
        await ensureGeoLevelLoaded('ANC');
      }} catch (err) {{
        console.error('Failed to load ANC map data:', err);
        alert('Unable to load ANC boundaries. Run via local server (python3 -m http.server 8000).');
        return;
      }}
      selectedFeatureId = val;
      selectedAncId = val;
      const meta = (GEO_STATS.ancs || {{}})[val] || ANC_META[val] || {{}};
      const validWards = Array.isArray(meta.wards) && meta.wards.length ? meta.wards.map(String) : [String(meta.ward || '')];
      if (!(selectedWardNum && validWards.includes(String(selectedWardNum))) && meta.ward) {{
        selectedWardNum = String(meta.ward);
      }}
      if (currentGeoLevel !== 'ANC') {{
        currentGeoLevel = 'ANC';
        updateMapChoropleth();
        syncSelectionUiAndFocus('ANC', val, false);
      }} else {{
        selectFeatureById('ANC', val);
      }}
      collapseMobileControlPanel();
    }}

    async function handleSmdDropdown(val) {{
      if (val === 'all') {{
        const aVal = document.getElementById('anc-filter-select').value;
        await handleAncDropdown(aVal);
        return;
      }}
      try {{
        await ensureGeoLevelLoaded('SMD');
      }} catch (err) {{
        console.error('Failed to load SMD map data:', err);
        alert('Unable to load SMD boundaries. Run via local server (python3 -m http.server 8000).');
        return;
      }}
      selectedFeatureId = val;
      const meta = (GEO_STATS.smds || {{}})[val] || SMD_META[val] || {{}};
      if (meta.anc) selectedAncId = meta.anc;
      if (meta.ward) selectedWardNum = String(meta.ward);
      if (currentGeoLevel !== 'SMD') {{
        currentGeoLevel = 'SMD';
        updateMapChoropleth();
        syncSelectionUiAndFocus('SMD', val, false);
      }} else {{
        selectFeatureById('SMD', val);
      }}
      collapseMobileControlPanel();
    }}

    let _geoSearchTimer = null;
    function handleGeoSearch(query) {{
      if (_geoSearchTimer) clearTimeout(_geoSearchTimer);
      _geoSearchTimer = setTimeout(() => _runGeoSearch(query), 200);
    }}

    async function _runGeoSearch(query) {{
      const q = (query || '').trim().toUpperCase();
      if (!q) return;

      // Exact SMD match (e.g. "5E03", "SMD 5E03")
      const smdClean = q.replace(/^SMD\\s+/, '');
      const smdMatch = Object.keys(SMD_META).find(id => id.toUpperCase() === smdClean);
      if (smdMatch) {{
        await handleSmdDropdown(smdMatch);
        return;
      }}

      // Exact ANC match (e.g. "1A", "ANC 1A")
      const ancClean = q.replace(/^ANC\\s+/, '');
      const ancMatch = Object.keys(ANC_META).find(id => id.toUpperCase() === ancClean);
      if (ancMatch) {{
        await handleAncDropdown(ancMatch);
        return;
      }}

      // Ward match (e.g. "5" or "WARD 5")
      const wardClean = q.replace(/^WARD\\s+/, '');
      if (GEO_STATS.wards[wardClean]) {{
        document.getElementById('ward-filter-select').value = wardClean;
        handleWardDropdown(wardClean);
        return;
      }}

      // Councilmember substring match (require >= 3 chars to avoid stray jumps)
      if (q.length >= 3) {{
        const cmWard = Object.keys(GEO_STATS.wards).find(w =>
          GEO_STATS.wards[w].councilmember.toUpperCase().includes(q)
        );
        if (cmWard) {{
          document.getElementById('ward-filter-select').value = cmWard;
          handleWardDropdown(cmWard);
        }}
      }}
    }}

    function resetToDefault() {{
      currentGeoLevel = 'WARD';
      selectedFeatureId = null;
      selectedAncId = null;
      selectedWardNum = null;
      document.getElementById('stream-search').value = '';
      handleStreamSearch('');
      document.getElementById('stream-select').value = 'ALL';
      document.getElementById('metric-select').value = 'c26';
      document.getElementById('geo-search').value = '';
      document.getElementById('ward-filter-select').value = 'all';
      populateAncDropdown('all');
      updateMapChoropleth();
      map.setView([38.8938, -77.0145], 12, {{ animate: true }});
      renderCitywideInspector();
      collapseMobileControlPanel();
    }}

    function renderCitywideInspector() {{
      document.getElementById('insp-title').innerText = 'District of Columbia';
      document.getElementById('insp-sub').innerText = 'Citywide Performance Summary';

      const topHtml = (CITY_SUMMARY.top_requests || []).map(r => `
        <div class="inspector-list-row">
          <span>${{escapeHtml(r.service_desc.slice(0, 30))}}</span>
          <strong>${{r.count_2026_ytd.toLocaleString()}} (${{r.share_pct}}%)</strong>
        </div>
      `).join('');

      document.getElementById('insp-body').innerHTML = `
        <div class="inspector-stat-grid">
          <div class="stat-tile">
            <div class="stat-tile-lbl">2026 YTD</div>
            <div class="stat-tile-val">${{CITY_SUMMARY.count_2026_ytd.toLocaleString()}}</div>
          </div>
          <div class="stat-tile">
            <div class="stat-tile-lbl">2025 YTD</div>
            <div class="stat-tile-val">${{CITY_SUMMARY.count_2025_ytd.toLocaleString()}}</div>
          </div>
          <div class="stat-tile">
            <div class="stat-tile-lbl">Same-Period YoY</div>
            <div class="stat-tile-val ${{CITY_SUMMARY.yoy_pct >= 15 ? 'kw-surge' : ''}}">${{CITY_SUMMARY.yoy_pct >= 0 ? '+' : ''}}${{CITY_SUMMARY.yoy_pct}}%</div>
          </div>
          <div class="stat-tile">
            <div class="stat-tile-lbl">30-Day YoY</div>
            <div class="stat-tile-val">${{CITY_SUMMARY.d30_yoy_pct >= 0 ? '+' : ''}}${{CITY_SUMMARY.d30_yoy_pct}}%</div>
          </div>
          <div class="stat-tile" style="grid-column:span 2;">
            <div class="stat-tile-lbl">Open Backlog</div>
            <div class="stat-tile-val">${{CITY_SUMMARY.open_count.toLocaleString()}} (${{CITY_SUMMARY.open_pct}}%)</div>
          </div>
        </div>
        <div class="inspector-section-title">Citywide Top Service Requests</div>
        <div>${{topHtml}}</div>
      `;
    }}

    function renderWardSummaryInspector(wardId) {{
      renderSidebarInspector('WARD', String(wardId));
    }}

    function renderSidebarInspector(geoLevel, id) {{
      const {{ profilesDict }} = getGeoConfig(geoLevel);
      const p = profilesDict[id];
      if (!p) return;

      const streamSel = document.getElementById('stream-select');
      const streamKey = streamSel.value;
      const streamLabel = streamSel.options[streamSel.selectedIndex].text;
      const m = extractMetricObj(p, streamKey);

      if (geoLevel === 'WARD') {{
        document.getElementById('insp-title').innerText = `Ward ${{id}}`;
        document.getElementById('insp-sub').innerText = `Councilmember: ${{p.councilmember}}`;
      }} else if (geoLevel === 'ANC') {{
        document.getElementById('insp-title').innerText = `ANC ${{id}}`;
        const wardLabel = (Array.isArray(p.wards) && p.wards.length > 1)
          ? `Wards ${{p.wards.join(' & ')}}`
          : `Ward ${{p.ward}}`;
        document.getElementById('insp-sub').innerText = `${{wardLabel}} \u2022 ${{p.councilmember}}`;
      }} else {{
        const rep = formatRepName(p.rep_name);
        document.getElementById('insp-title').innerText = `SMD ${{id}}`;
        if (!rep || rep === 'Vacant') {{
          document.getElementById('insp-sub').innerHTML = `Commissioner: <span class="kw-vacant">Vacant</span> <a href="https://51st.news/what-are-washington-dc-advisory-neighborhood-commissions-anc/" target="_blank" rel="noopener" class="vacant-link" onclick="event.stopPropagation()">(run for ANC!)</a>`;
        }} else {{
          document.getElementById('insp-sub').innerText = `Commissioner: ${{rep}}`;
        }}
      }}

      let topItems = (p.top_requests || []).slice(0, 6);
      let lqItems = (p.signature_concerns || []).slice(0, 5);

      if (streamKey.startsWith('CAT:')) {{
        const catName = streamKey.slice(4);
        const catTotal = m.c26 || 0;
        const minLqCount = geoLevel === 'WARD' ? 35 : (geoLevel === 'ANC' ? 15 : 5);
        const catItems = [];
        (GEO_STATS.map_dynamic_codes || []).forEach(d => {{
          if (d.category !== catName) return;
          const cm = unpackMetric((p.top_codes || {{}})[d.service_code], 0);
          if (cm && cm.c26 > 0) {{
            catItems.push({{
              service_desc: d.service_desc,
              count_2026_ytd: cm.c26,
              share_pct: catTotal > 0 ? Number((cm.c26 / catTotal * 100).toFixed(2)) : 0,
              lq: cm.lq || 0
            }});
          }}
        }});
        topItems = [...catItems].sort((a, b) => b.count_2026_ytd - a.count_2026_ytd).slice(0, 6);
        lqItems = catItems
          .filter(r => r.count_2026_ytd >= minLqCount && r.lq >= 1.25)
          .sort((a, b) => b.lq - a.lq)
          .slice(0, 5);
      }}

      const topHtml = topItems.length
        ? topItems.map(r => `
        <div class="inspector-list-row">
          <span>${{escapeHtml(r.service_desc.slice(0, 30))}}</span>
          <strong>${{r.count_2026_ytd.toLocaleString()}} (${{r.share_pct}}%)</strong>
        </div>
      `).join('')
        : '<div class="inspector-list-row"><span style="color:var(--text-dim);">None recorded in 2026 YTD</span></div>';

      const lqHtml = lqItems.length
        ? lqItems.map(r => `
        <div class="inspector-list-row">
          <span>${{escapeHtml(r.service_desc.slice(0, 30))}}</span>
          <strong class="kw-combined">${{r.lq.toFixed(2)}}x LQ (${{r.count_2026_ytd.toLocaleString()}})</strong>
        </div>
      `).join('')
        : '<div class="inspector-list-row"><span style="color:var(--text-dim);">None &gt;= 1.25x LQ</span></div>';

      const yoyTxt = m.yoy_pct != null ? `${{m.yoy_pct >= 0 ? '+' : ''}}${{m.yoy_pct}}%` : 'N/A';
      const d30Txt = m.d30_pct != null ? `${{m.d30_pct >= 0 ? '+' : ''}}${{m.d30_pct}}%` : 'N/A';
      document.getElementById('insp-body').innerHTML = `
        <div class="inspector-filter-pill">Filter: ${{escapeHtml(streamLabel)}}</div>
        <div class="inspector-stat-grid">
          <div class="stat-tile">
            <div class="stat-tile-lbl">2026 YTD</div>
            <div class="stat-tile-val">${{(m.c26 || 0).toLocaleString()}}</div>
          </div>
          <div class="stat-tile">
            <div class="stat-tile-lbl">2025 YTD</div>
            <div class="stat-tile-val">${{(m.c25 || 0).toLocaleString()}}</div>
          </div>
          <div class="stat-tile">
            <div class="stat-tile-lbl">Same-Period YoY</div>
            <div class="stat-tile-val ${{(m.yoy_pct ?? 0) >= 15 ? 'kw-surge' : ''}}">${{yoyTxt}}</div>
          </div>
          <div class="stat-tile">
            <div class="stat-tile-lbl">30-Day YoY</div>
            <div class="stat-tile-val">${{d30Txt}}</div>
          </div>
          <div class="stat-tile">
            <div class="stat-tile-lbl">Location Quotient</div>
            <div class="stat-tile-val">${{(m.lq ?? 0).toFixed(2)}}x</div>
          </div>
          <div class="stat-tile">
            <div class="stat-tile-lbl">Open Backlog</div>
            <div class="stat-tile-val">${{m.open_pct ?? 0}}%</div>
          </div>
        </div>
        <div class="inspector-section-title">Top Requests</div>
        <div>${{topHtml}}</div>
        <div class="inspector-section-title">Signature Concentrations (LQ)</div>
        <div>${{lqHtml}}</div>
      `;
    }}

    // ── Mobile Drawer & Gesture Handling ───────────────────────────────────
    let _openDrawer = null;       // null | 'control' | 'inspector'
    let _inspectorSnap = null;    // null | 'peek' | 'expanded'

    function _setDrawerActive(active) {{
      document.body.classList.toggle('drawer-active', active);
    }}

    function _setBackdrop(visible) {{
      const el = document.getElementById('drawer-backdrop');
      if (el) el.classList.toggle('is-visible', visible);
    }}

    function _openControlDrawer() {{
      if (_openDrawer === 'inspector') _closeInspectorDrawer();
      const cp = document.getElementById('control-panel');
      const fab = document.getElementById('mobile-fab-filters');
      if (cp) cp.classList.add('is-open');
      if (fab) {{
        fab.textContent = '\u00d7 Close';
        fab.setAttribute('aria-expanded', 'true');
      }}
      _setBackdrop(true);
      _setDrawerActive(true);
      _openDrawer = 'control';
    }}

    function _closeControlDrawer() {{
      const cp = document.getElementById('control-panel');
      const fab = document.getElementById('mobile-fab-filters');
      if (cp) cp.classList.remove('is-open');
      if (fab) {{
        fab.textContent = '☰ Layers';
        fab.setAttribute('aria-expanded', 'false');
      }}
      if (_openDrawer === 'control') {{
        _openDrawer = null;
        _setBackdrop(false);
        _setDrawerActive(false);
      }}
    }}

    function _openInspectorPeek() {{
      if (_openDrawer === 'control') _closeControlDrawer();
      const insp = document.getElementById('inspector-panel');
      if (!insp) return;
      insp.classList.remove('is-expanded');
      insp.classList.add('is-peek');
      _inspectorSnap = 'peek';
      const icon = document.getElementById('insp-toggle-icon');
      if (icon) icon.textContent = '▴';
      _setBackdrop(true);
      _setDrawerActive(true);
      _openDrawer = 'inspector';
    }}

    function _expandInspector() {{
      const insp = document.getElementById('inspector-panel');
      if (!insp) return;
      insp.classList.remove('is-peek');
      insp.classList.add('is-expanded');
      _inspectorSnap = 'expanded';
      const icon = document.getElementById('insp-toggle-icon');
      if (icon) icon.textContent = '▾';
    }}

    function _closeInspectorDrawer() {{
      const insp = document.getElementById('inspector-panel');
      if (!insp) return;
      insp.classList.remove('is-peek', 'is-expanded');
      _inspectorSnap = null;
      const icon = document.getElementById('insp-toggle-icon');
      if (icon) icon.textContent = '▴';
      if (_openDrawer === 'inspector') {{
        _openDrawer = null;
        _setBackdrop(false);
        _setDrawerActive(false);
      }}
    }}

    function handleInspectorHeaderTap() {{
      if (window.innerWidth > 768) return;
      if (_inspectorSnap === 'peek') {{
        _expandInspector();
      }} else if (_inspectorSnap === 'expanded') {{
        _closeInspectorDrawer();
      }}
    }}

    function toggleDrawer(type) {{
      if (window.innerWidth > 768) return;
      if (type === 'control') {{
        if (_openDrawer === 'control') _closeControlDrawer();
        else _openControlDrawer();
      }}
    }}

    function closeAllDrawers() {{
      if (window.innerWidth > 768) return;
      _closeControlDrawer();
      _closeInspectorDrawer();
      _setBackdrop(false);
      _setDrawerActive(false);
      _openDrawer = null;
    }}

    function ensureMobileInspectorOpen() {{
      if (window.innerWidth <= 768 && _openDrawer !== 'control') {{
        _openInspectorPeek();
      }}
    }}

    function collapseMobileControlPanel() {{
      if (window.innerWidth <= 768) _closeControlDrawer();
    }}

    function initDrawerSwipeToDismiss(panelId, getType) {{
      const el = document.getElementById(panelId);
      if (!el) return;
      let startY = 0, dragY = 0, pointerDown = false, dragging = false, activePointerId = null;

      el.addEventListener('pointerdown', function(e) {{
        if (window.innerWidth > 768) return;
        if (e.target.closest('a, button, input, select')) return;
        const handle = el.querySelector('.sheet-handle');
        const header = el.querySelector('.mobile-control-header') || el.querySelector('.inspector-header');
        const isHandle = (handle && handle.contains(e.target)) || (header && header.contains(e.target));
        if (!isHandle) return;
        startY = e.clientY;
        dragY = 0;
        pointerDown = true;
        dragging = false;
        activePointerId = e.pointerId;
      }});

      el.addEventListener('pointermove', function(e) {{
        if (!pointerDown) return;
        const dy = e.clientY - startY;
        if (!dragging) {{
          if (Math.abs(dy) <= 6) return;
          dragging = true;
          el.style.transition = 'none';
          try {{ el.setPointerCapture(activePointerId); }} catch (_) {{}}
        }}
        dragY = dy;
        if (dragY > 0) el.style.transform = 'translateY(' + dragY + 'px)';
      }});

      function onEnd() {{
        pointerDown = false;
        if (!dragging) {{
          dragY = 0;
          return;
        }}
        dragging = false;
        el.style.transition = '';
        el.style.transform = '';
        const type = getType();
        if (dragY > 90) {{
          if (type === 'control') _closeControlDrawer();
          else if (type === 'inspector') _closeInspectorDrawer();
        }}
        dragY = 0;
      }}

      el.addEventListener('pointerup', onEnd);
      el.addEventListener('pointercancel', onEnd);
    }}

    function initMobileHandling() {{
      const cp = document.getElementById('control-panel');
      const insp = document.getElementById('inspector-panel');
      const leg = document.getElementById('legend-panel');

      [cp, insp, leg].forEach(el => {{
        if (el) {{
          L.DomEvent.disableClickPropagation(el);
          L.DomEvent.disableScrollPropagation(el);
        }}
      }});

      initDrawerSwipeToDismiss('control-panel', () => 'control');
      initDrawerSwipeToDismiss('inspector-panel', () => 'inspector');

      let wasMobile = window.innerWidth <= 768;
      window.addEventListener('resize', () => {{
        if (map) map.invalidateSize();
        const isMobile = window.innerWidth <= 768;
        if (isMobile !== wasMobile) {{
          wasMobile = isMobile;
          if (cp) {{ cp.classList.remove('is-open'); cp.style.transform = ''; cp.style.maxHeight = ''; }}
          if (insp) {{ insp.classList.remove('is-peek', 'is-expanded'); insp.style.transform = ''; }}
          _openDrawer = null;
          _inspectorSnap = null;
          _setBackdrop(false);
          _setDrawerActive(false);
          const fab = document.getElementById('mobile-fab-filters');
          if (fab) {{
            fab.textContent = '☰ Layers';
            fab.setAttribute('aria-expanded', 'false');
          }}
        }}
      }});

      if (window.visualViewport) {{
        window.visualViewport.addEventListener('resize', () => {{
          if (window.innerWidth <= 768 && _openDrawer === 'control' && cp) {{
            cp.style.maxHeight = Math.max(160, Math.floor(window.visualViewport.height - 20)) + 'px';
          }}
        }});
      }}

      ['stream-search', 'geo-search'].forEach(inputId => {{
        const searchInput = document.getElementById(inputId);
        if (!searchInput) return;
        searchInput.addEventListener('focus', () => {{
          if (window.innerWidth <= 768) {{
            setTimeout(() => {{
              searchInput.scrollIntoView({{ behavior: 'smooth', block: 'nearest' }});
            }}, 300);
          }}
        }});
        searchInput.addEventListener('blur', () => {{
          if (window.innerWidth <= 768 && cp) {{
            cp.style.maxHeight = '';
          }}
        }});
      }});
    }}

    function getExportMetadata() {{
      const streamSel = document.getElementById('stream-select');
      const streamKey = streamSel.value;
      const streamLabel = streamKey === 'ALL'
        ? 'All 311 Requests'
        : streamSel.options[streamSel.selectedIndex].text.replace(/^Category:\\s*/, '');
      const metric = document.getElementById('metric-select').value;
      const metricLabel = METRIC_LABELS[metric] || metric;
      const sanitizeSlug = s => String(s || '').replace(/[^a-zA-Z0-9._-]+/g, '-');

      if (currentGeoLevel === 'SMD' && selectedFeatureId) {{
        const p = (GEO_STATS.smds || {{}})[selectedFeatureId] || {{}};
        const m = extractMetricObj(p, streamKey);
        const wardInfo = GEO_STATS.wards[String(p.ward || selectedWardNum || '')];
        return {{
          title: `Single Member District Report: SMD ${{selectedFeatureId}}`,
          subtitle: `ANC ${{p.anc || selectedAncId || ''}} \u2022 Ward ${{p.ward || selectedWardNum || ''}} \u2022 Councilmember: ${{wardInfo ? wardInfo.councilmember : ''}}`,
          metrics: `${{streamLabel}} | ${{metricLabel}}: ${{formatMetricValue(m[metric], metric)}} (2026 YTD: ${{(m.c26 || 0).toLocaleString()}})`,
          filename: sanitizeSlug(`dc-311-map-smd-${{selectedFeatureId}}-${{metric}}`)
        }};
      }}
      if (currentGeoLevel === 'ANC' && selectedFeatureId) {{
        const p = GEO_STATS.ancs[selectedFeatureId] || {{}};
        const m = extractMetricObj(p, streamKey);
        const wardLabel = (Array.isArray(p.wards) && p.wards.length > 1)
          ? `Wards ${{p.wards.join(' & ')}}`
          : `Ward ${{p.ward || selectedWardNum || ''}}`;
        return {{
          title: `Advisory Neighborhood Commission Report: ANC ${{selectedFeatureId}}`,
          subtitle: `${{wardLabel}} \u2022 Councilmember: ${{p.councilmember || ''}}`,
          metrics: `${{streamLabel}} | ${{metricLabel}}: ${{formatMetricValue(m[metric], metric)}} (2026 YTD: ${{(m.c26 || 0).toLocaleString()}})`,
          filename: sanitizeSlug(`dc-311-map-anc-${{selectedFeatureId}}-${{metric}}`)
        }};
      }}
      if (selectedWardNum) {{
        const p = GEO_STATS.wards[selectedWardNum] || {{}};
        const m = extractMetricObj(p, streamKey);
        return {{
          title: `Ward Operational Report: Ward ${{selectedWardNum}}`,
          subtitle: `Councilmember: ${{p.councilmember || ''}}`,
          metrics: `${{streamLabel}} | ${{metricLabel}}: ${{formatMetricValue(m[metric], metric)}} (2026 YTD: ${{(m.c26 || 0).toLocaleString()}})`,
          filename: sanitizeSlug(`dc-311-map-ward-${{selectedWardNum}}-${{metric}}`)
        }};
      }}
      return {{
        title: 'DC 311 Sentinel Spatial Explorer',
        subtitle: 'Citywide Analysis across all 8 Wards, 46 ANCs, and 345 SMDs',
        metrics: `Filter: ${{streamLabel}} | Metric: ${{metricLabel}}`,
        filename: sanitizeSlug(`dc-311-map-citywide-${{metric}}`)
      }};
    }}

    async function captureCleanMapCanvas() {{
      const mapEl = document.getElementById('map-interactive');
      const hiddenEls = [];
      document.querySelectorAll('.control-panel, .inspector-panel, .mobile-fab, .leaflet-control-zoom').forEach(el => {{
        hiddenEls.push([el, el.style.visibility]);
        el.style.visibility = 'hidden';
      }});
      try {{
        return await html2canvas(mapEl, {{
          useCORS: true,
          allowTaint: false,
          scale: 2.0
        }});
      }} finally {{
        hiddenEls.forEach(([el, prev]) => {{ el.style.visibility = prev; }});
      }}
    }}

    async function exportMapPdf() {{
      try {{
        const meta = getExportMetadata();
        const canvas = await captureCleanMapCanvas();

        const {{ jsPDF }} = window.jspdf;
        // US Letter Landscape: 11" x 8.5"
        const doc = new jsPDF({{ orientation: 'landscape', format: 'letter', unit: 'in' }});
        const imgData = canvas.toDataURL('image/png');

        doc.setFont('Courier', 'bold');
        doc.setFontSize(15);
        doc.setTextColor(15, 23, 42);
        doc.text(meta.title, 0.5, 0.6);

        doc.setFont('Courier', 'normal');
        doc.setFontSize(10);
        doc.setTextColor(51, 65, 85);
        doc.text(meta.subtitle, 0.5, 0.82);

        doc.setFontSize(9);
        doc.setTextColor(100, 116, 139);
        doc.text(meta.metrics, 0.5, 1.02);
        doc.text(`Generated: ${{new Date().toLocaleDateString()}} \u2022 Stamen Toner Basemap`, 10.5, 1.02, {{ align: 'right' }});

        const maxW = 10.0;
        const maxH = 6.75;
        const ratio = canvas.width / canvas.height;
        let w = maxW;
        let h = w / ratio;
        if (h > maxH) {{
          h = maxH;
          w = h * ratio;
        }}
        const x = 0.5 + (maxW - w) / 2;
        doc.addImage(imgData, 'PNG', x, 1.15, w, h);
        doc.save(`${{meta.filename}}.pdf`);
      }} catch (err) {{
        console.error('Failed to export map PDF:', err);
        alert('Map PDF export failed: ' + (err.message || 'canvas render error'));
      }}
    }}

    async function exportMapPng() {{
      try {{
        const meta = getExportMetadata();
        const canvas = await captureCleanMapCanvas();
        canvas.toBlob(blob => {{
          if (!blob) return;
          const url = URL.createObjectURL(blob);
          const a = document.createElement('a');
          a.href = url;
          a.download = `${{meta.filename}}.png`;
          a.click();
          setTimeout(() => URL.revokeObjectURL(url), 1000);
        }}, 'image/png');
      }} catch (err) {{
        console.error('Failed to export map PNG:', err);
        alert('Map PNG export failed: ' + (err.message || 'canvas render error'));
      }}
    }}

    window.onThemeChange = function() {{
      if (tileLayer) tileLayer.setUrl(getTileUrl());
      if (choroLayer) choroLayer.setStyle(getFeatureStyle);
      renderWardPermanentBoundaries();
    }};

    document.addEventListener('DOMContentLoaded', initMap);
  </script>
</body>
</html>
"""

    out_path = os.path.join(BASE_DIR, "map.html")
    atomic_write_text(out_path, html)
    print(f"Compiled {out_path}")


if __name__ == "__main__":
    build_map()
