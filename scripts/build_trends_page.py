#!/usr/bin/env python3
"""
Compiles the Trends & Geographic Subset Monitor (tables.html).
Evaluates specific 311 service requests using:
- YTD Same-Period YoY Ratio & Completion Times
- Recent 30-Day YoY Ratio & Completion Times
- Geographic subset filtering across Citywide, Wards, ANCs, and SMDs
- Monthly request volume and completion time comparative trajectories

Strictly adheres to Agents.md:
- Primary monospace font (IBM Plex Mono)
- Lo-fi black & white aesthetic with light/dark theme toggle
- Zero emojis anywhere
- No 90-day window
"""

import json
import os
from datetime import datetime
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

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def build_trends():
    with open(os.path.join(BASE_DIR, "data", "emerging_issues.json"), "r", encoding="utf-8") as f:
        emerging = json.load(f)
    with open(os.path.join(BASE_DIR, "data", "operational_patterns.json"), "r", encoding="utf-8") as f:
        patterns = json.load(f)

    items = emerging["items"]
    full_geo_trends = emerging.get("geo_trends", {})
    full_geo_data = full_geo_trends.get("geo_data", {})
    temporal = patterns["temporal"]

    web_dir = os.path.join(BASE_DIR, "data", "web")
    ward_geo_data = {k: v for k, v in full_geo_data.items() if k.startswith("W:")}
    anc_geo_data = {k: v for k, v in full_geo_data.items() if k.startswith("A:")}
    smd_geo_data = {k: v for k, v in full_geo_data.items() if k.startswith("S:")}
    atomic_write_json(os.path.join(web_dir, "trends_wards.json"), ward_geo_data, separators=(",", ":"))
    atomic_write_json(os.path.join(web_dir, "trends_ancs.json"), anc_geo_data, separators=(",", ":"))
    atomic_write_json(os.path.join(web_dir, "trends_smds.json"), smd_geo_data, separators=(",", ":"))

    geo_trends = dict(full_geo_trends)
    geo_trends["geo_data"] = {
        k: v for k, v in full_geo_data.items() if k == "CITY"
    }

    # Build initial Citywide YTD table rows for immediate SSR / first paint
    table_rows_html = []
    for x in items:
        yoy_val = x["ytd_yoy_pct"]
        yoy_str = f"{yoy_val:+.1f}%" if yoy_val is not None else "NEW"
        yoy_cls = "kw-surge" if (yoy_val or 0) >= 20 else ("kw-decline" if (yoy_val or 0) <= -15 else "")

        t26_val = x.get("ytd_res_days_2026")
        t25_val = x.get("ytd_res_days_2025")
        t26_str = f"{t26_val} {'day' if t26_val == 1 else 'days'}" if t26_val is not None else "N/A"
        t25_str = f"{t25_val} {'day' if t25_val == 1 else 'days'}" if t25_val is not None else "N/A"

        tpct_val = x.get("ytd_res_pct")
        tpct_str = f"{tpct_val:+.1f}%" if tpct_val is not None else "N/A"
        tpct_cls = "kw-surge" if (tpct_val or 0) >= 20 else ("kw-decline" if (tpct_val or 0) <= -15 else "")

        table_rows_html.append(
            f'<tr data-code="{escape(x["service_code"])}" data-cat="{escape(x["category"])}">'
            f'<td><code>{escape(x["service_code"])}</code></td>'
            f'<td><a href="#chart-anchor" class="traj-select-link" style="color:var(--text-main);font-weight:700;">{escape(x["service_desc"])}</a></td>'
            f'<td>{escape(x["category"])}</td>'
            f'<td class="num" data-val="{x["ytd_2026"]}">{x["ytd_2026"]:,}</td>'
            f'<td class="num" data-val="{x["ytd_2025"]}">{x["ytd_2025"]:,}</td>'
            f'<td class="num {yoy_cls}" data-val="{yoy_val if yoy_val is not None else "NEW"}">{yoy_str}</td>'
            f'<td class="num" data-val="{t26_val if t26_val is not None else "N/A"}">{t26_str}</td>'
            f'<td class="num" data-val="{t25_val if t25_val is not None else "N/A"}">{t25_str}</td>'
            f'<td class="num {tpct_cls}" data-val="{tpct_val if tpct_val is not None else "N/A"}">{tpct_str}</td>'
            '</tr>'
        )

    categories_unique = sorted({x["category"] for x in items})

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>DC 311 Sentinel • Trends</title>
{COMMON_HEAD_FONTS}
  <script src="assets/vendor/chartjs/chart.umd.min.js"></script>
  <script src="assets/vendor/jspdf/jspdf.umd.min.js"></script>
  <script src="assets/vendor/jspdf-autotable/jspdf.plugin.autotable.min.js"></script>
  <script src="assets/vendor/html2canvas/html2canvas.min.js"></script>
  <style>
{COMMON_CSS}
    .grid-cards {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(270px, 1fr));
      gap: 12px;
    }}
    .req-selector-grid {{
      display: grid;
      grid-template-columns: minmax(0, 3fr) minmax(0, 2fr);
      gap: 16px;
      align-items: center;
    }}
    .geo-selector-grid {{
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 16px;
      align-items: center;
    }}
    .grid-2col {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 16px;
    }}
    @media (max-width: 860px) {{
      .grid-2col {{
        grid-template-columns: 1fr;
      }}
    }}
    @media (max-width: 768px) {{
      .req-selector-grid,
      .geo-selector-grid {{
        grid-template-columns: 1fr;
        gap: 10px;
      }}
    }}
  </style>
</head>
<body>
{render_nav("tables.html")}

  <main class="page-container">
    <!-- Monthly Comparative Trajectory -->
    <section class="section-block" id="chart-anchor">
      <div class="section-header">
        <div>
          <h2 class="section-title">Trends by Request</h2>
        </div>
        <div>
          <button type="button" class="btn-action" onclick="exportTrendsChartPng()">Export PNG</button>
          <button type="button" class="btn-action" onclick="exportTrendsChartPdf()">Export PDF</button>
        </div>
      </div>
      <!-- Request Subset Selector Card -->
      <div class="card" style="margin-bottom:12px;padding:12px 14px;">
        <div style="font-size:11px;font-weight:700;color:var(--text-muted);text-transform:uppercase;letter-spacing:0.5px;margin-bottom:10px;">Request Subset</div>
        <div style="margin-bottom:12px;">
          <input type="search" id="traj-search" aria-label="Search service request, category, or code" placeholder="Search service request, category, or code (e.g. Sanitation, Abandoned Vehicle, S0031)..." style="width:100%;max-width:540px;" oninput="handleTrajSearch(this.value)" onsearch="handleTrajSearch(this.value)">
        </div>
        <div class="req-selector-grid">
          <div class="control-group" style="min-width:0;flex:1;">
            <label class="control-label" for="traj-code-select" style="min-width:130px;flex-shrink:0;">Service Request:</label>
            <select id="traj-code-select" style="flex:1;min-width:0;width:100%;text-overflow:ellipsis;" onchange="renderTrajectoryChart()"></select>
          </div>
          <div class="control-group" style="min-width:0;flex:1;">
            <label class="control-label" for="traj-cat-select" style="min-width:75px;flex-shrink:0;">Category:</label>
            <select id="traj-cat-select" style="flex:1;min-width:0;width:100%;text-overflow:ellipsis;" onchange="handleTrajCategoryChange(this.value)">
              <option value="ALL">All Categories</option>
              {''.join(f'<option value="{escape(c)}">{escape(c)}</option>' for c in categories_unique)}
            </select>
          </div>
        </div>
      </div>
      <div class="card" id="traj-chart-card">
        <div id="traj-chart-title" style="text-align:center;font-weight:700;font-size:13px;color:var(--text-main);margin-bottom:8px;"></div>
        <div id="traj-legend" style="display:grid;grid-template-columns:repeat(2, minmax(180px, max-content));justify-content:center;column-gap:36px;row-gap:8px;margin:4px 0 14px 0;font-size:11px;"></div>
        <div style="height:480px;">
          <canvas id="trajectoryChart"></canvas>
        </div>
        <div id="traj-summary-strip" style="margin-top:12px;padding-top:10px;border-top:1px solid var(--border);font-size:12px;display:flex;flex-wrap:wrap;gap:18px;"></div>
      </div>
    </section>

    <!-- Trends by Day and Time -->
    <section class="section-block">
      <div class="section-header">
        <div>
          <h2 class="section-title">Trends by Day and Time</h2>
          <p class="section-subtitle">Day-of-week and hour-of-day submission distributions across 2026 YTD vs. 2025 YTD service requests</p>
        </div>
      </div>
      <div class="grid-2col">
        <div class="card">
          <div style="text-align:center;font-weight:700;font-size:12px;color:var(--text-main);margin-bottom:8px;">Requests by Day of Week</div>
          <div style="height:260px;">
            <canvas id="dowChart"></canvas>
          </div>
        </div>
        <div class="card">
          <div style="text-align:center;font-weight:700;font-size:12px;color:var(--text-main);margin-bottom:8px;">Requests by Hour of Day (ET)</div>
          <div style="height:260px;">
            <canvas id="hourChart"></canvas>
          </div>
        </div>
      </div>
    </section>

    <!-- Main Trends by Geography Table -->
    <section class="section-block">
      <div class="section-header">
        <div>
          <h2 class="section-title">Trends by Geography</h2>
        </div>
        <div>
          <button type="button" class="btn-action" onclick="exportTrendsTableCsv()">Export CSV</button>
          <button type="button" class="btn-action" onclick="exportTrendsTablePdf()">Export PDF</button>
        </div>
      </div>

      <!-- Geographic Subset Selector Card -->
      <div class="card" style="margin-bottom:12px;padding:12px 14px;">
        <div style="font-size:11px;font-weight:700;color:var(--text-muted);text-transform:uppercase;letter-spacing:0.5px;margin-bottom:10px;">Geographic Subset</div>
        <div style="margin-bottom:12px;">
          <input type="search" id="smd-search" aria-label="Search SMD, ANC, or Ward" placeholder="Search SMD (e.g. 5E03), ANC, or Ward..." style="width:100%;max-width:540px;" oninput="handleGeoSearch(this.value)">
        </div>
        <div class="geo-selector-grid">
          <div class="control-group" style="min-width:0;flex:1;">
            <label class="control-label" for="ward-select" style="min-width:40px;flex-shrink:0;">Ward:</label>
            <select id="ward-select" style="flex:1;min-width:0;width:100%;text-overflow:ellipsis;" onchange="handleWardDropdown(this.value)">
              <option value="all">All Wards (Citywide)</option>
              <option value="1">Ward 1 • Brianne Nadeau</option>
              <option value="2">Ward 2 • Brooke Pinto</option>
              <option value="3">Ward 3 • Matthew Frumin</option>
              <option value="4">Ward 4 • Janeese Lewis George</option>
              <option value="5">Ward 5 • Zachary Parker</option>
              <option value="6">Ward 6 • Charles Allen</option>
              <option value="7">Ward 7 • Wendell Felder</option>
              <option value="8">Ward 8 • Trayon White, Sr.</option>
            </select>
          </div>
          <div class="control-group" style="min-width:0;flex:1;">
            <label class="control-label" for="anc-select" style="min-width:40px;flex-shrink:0;">ANC:</label>
            <select id="anc-select" style="flex:1;min-width:0;width:100%;text-overflow:ellipsis;" onchange="handleAncDropdown(this.value)" disabled>
              <option value="all">— Select Ward First —</option>
            </select>
          </div>
          <div class="control-group" style="min-width:0;flex:1;">
            <label class="control-label" for="smd-select" style="min-width:40px;flex-shrink:0;">SMD:</label>
            <select id="smd-select" style="flex:1;min-width:0;width:100%;text-overflow:ellipsis;" onchange="handleSmdDropdown(this.value)" disabled>
              <option value="all">— Select ANC First —</option>
            </select>
          </div>
        </div>
      </div>

      <div class="controls-bar">
        <div class="control-group">
          <label class="control-label" for="filter-period">Period:</label>
          <select id="filter-period" onchange="renderTrendsTable()">
            <option value="YTD" selected>Year-to-Date (YTD)</option>
            <option value="30D">Last 30 Days</option>
          </select>
        </div>
        <div class="control-group">
          <label class="control-label" for="filter-cat">Category:</label>
          <select id="filter-cat" onchange="filterTrendsTable()">
            <option value="ALL">All Categories</option>
            {''.join(f'<option value="{escape(c)}">{escape(c)}</option>' for c in categories_unique)}
          </select>
        </div>
        <div class="control-group" style="flex:1;min-width:180px;">
          <input type="search" id="filter-search" aria-label="Filter trends table by code or description" placeholder="Search code or description..." style="width:100%;" oninput="filterTrendsTable()">
        </div>
        <div>
          <button type="button" class="btn-action" onclick="resetGeoFilter()">Reset Geography</button>
        </div>
      </div>

      <div class="table-wrap">
        <table class="data-table" id="emerging-table">
          <thead>
            <tr>
              <th>Code</th>
              <th>Service Request</th>
              <th>Category</th>
              <th class="num" id="th-c26">2026 #</th>
              <th class="num" id="th-c25">2025 #</th>
              <th class="num" id="th-cpct"># % Change</th>
              <th class="num" id="th-t26">2026 Time</th>
              <th class="num" id="th-t25">2025 Time</th>
              <th class="num" id="th-tpct">Time % Change</th>
            </tr>
          </thead>
          <tbody>
{chr(10).join(table_rows_html)}
          </tbody>
        </table>
      </div>
    </section>

{render_footer(emerging.get("cutoff_date"))}
  </main>

{COMMON_THEME_AND_SORT_JS}
  <script>
    const GEO_TRENDS = {safe_json_for_script(geo_trends)};
    const TRAJECTORIES = {safe_json_for_script(emerging.get('monthly_trajectories', emerging.get('weekly_trajectories', {})))};
    const TEMPORAL = {safe_json_for_script(temporal)};
    const MONTH_LABELS = [
      'January', 'February', 'March', 'April', 'May', 'June',
      'July', 'August', 'September', 'October', 'November', 'December'
    ];

    let trajChart = null;
    let dowChart = null;
    let hourChart = null;
    let currentGeoKey = 'CITY';
    let currentGeoLabel = 'Citywide (All Wards)';
    let _allSmdMap = null;

    function getChartColors() {{
      const dark = document.documentElement.getAttribute('data-theme') === 'dark';
      return {{
        text: dark ? '#f4f4f5' : '#09090b',
        muted: dark ? '#a1a1aa' : '#52525b',
        grid: dark ? '#27272a' : '#e4e4e7',
        bgCard: dark ? '#121215' : '#ffffff',
        red: dark ? '#ef4444' : '#dc2626',
        blue: dark ? '#38bdf8' : '#2563eb',
        redBarBg: dark ? 'rgba(239, 68, 68, 0.28)' : 'rgba(220, 38, 38, 0.22)',
        redBarBorder: dark ? '#ef4444' : '#dc2626',
        blueBarBg: dark ? 'rgba(56, 189, 248, 0.28)' : 'rgba(37, 99, 235, 0.22)',
        blueBarBorder: dark ? '#38bdf8' : '#2563eb'
      }};
    }}

    function initTrajectorySelect() {{
      const catSel = document.getElementById('traj-cat-select');
      const allCats = [...new Set(Object.values(GEO_TRENDS.code_info || {{}}).map(x => x.cat).filter(Boolean))].sort();
      if (catSel && catSel.options.length <= 1) {{
        catSel.innerHTML = '<option value="ALL">All Categories</option>';
        allCats.forEach(c => {{
          const opt = document.createElement('option');
          opt.value = c;
          opt.textContent = c;
          catSel.appendChild(opt);
        }});
      }}
      updateTrajectoryOptions(true, 'DOCVEH2022');
    }}

    function handleTrajCategoryChange(val) {{
      const searchInput = document.getElementById('traj-search');
      if (searchInput) searchInput.value = '';
      updateTrajectoryOptions(false);
    }}

    function handleTrajSearch(query) {{
      updateTrajectoryOptions(true);
    }}

    function updateTrajectoryOptions(keepCurrentIfPossible, defaultCode) {{
      const catSel = document.getElementById('traj-cat-select');
      const searchInput = document.getElementById('traj-search');
      const codeSel = document.getElementById('traj-code-select');
      if (!codeSel) return;

      const activeCat = catSel ? catSel.value : 'ALL';
      const q = searchInput ? (searchInput.value || '').trim().toLowerCase() : '';
      const currentVal = defaultCode || codeSel.value;
      const codes = Object.keys(GEO_TRENDS.code_info || {{}});
      const qStem = q.endsWith('s') && q.length > 3 ? q.slice(0, -1) : q;

      function scoreMatch(code) {{
        const info = GEO_TRENDS.code_info[code] || {{}};
        const cat = info.cat || '';
        const inActiveCat = (activeCat === 'ALL' || cat === activeCat);

        if (!q) {{
          return inActiveCat ? 100 : 0;
        }}

        const desc = (info.desc || '').toLowerCase();
        const c = code.toLowerCase();
        const catLc = cat.toLowerCase();

        // Exact match on desc or code
        if (desc === q || c === q) return 100;
        // Exact match on category
        if (catLc === q || catLc === qStem) return inActiveCat ? 95 : 90;

        // Word starts with query in description
        const words = desc.split(/[^a-z0-9]+/);
        if (words.some(w => w.startsWith(q) || (qStem && w.startsWith(qStem)))) return inActiveCat ? 85 : 75;
        if (desc.includes(q)) return inActiveCat ? 70 : 60;

        // Code matches
        if (c.startsWith(q)) return inActiveCat ? 65 : 55;
        if (c.includes(q)) return inActiveCat ? 50 : 40;

        // Category matches
        const catWords = catLc.split(/[^a-z0-9]+/);
        if (catWords.some(w => w.startsWith(q) || (qStem && w.startsWith(qStem)))) return inActiveCat ? 45 : 35;
        if (catLc.includes(q)) return inActiveCat ? 30 : 20;

        return 0;
      }}

      const scored = codes
        .map(code => ({{ code, score: scoreMatch(code) }}))
        .filter(x => x.score > 0);

      scored.sort((a, b) => {{
        if (!q) {{
          const da = (GEO_TRENDS.code_info[a.code] && GEO_TRENDS.code_info[a.code].desc) || a.code;
          const db = (GEO_TRENDS.code_info[b.code] && GEO_TRENDS.code_info[b.code].desc) || b.code;
          return da.localeCompare(db);
        }}
        if (b.score !== a.score) return b.score - a.score;
        const da = (GEO_TRENDS.code_info[a.code] && GEO_TRENDS.code_info[a.code].desc) || a.code;
        const db = (GEO_TRENDS.code_info[b.code] && GEO_TRENDS.code_info[b.code].desc) || b.code;
        return da.localeCompare(db);
      }});

      const matchingCodes = scored.map(x => x.code);

      codeSel.innerHTML = '';
      if (matchingCodes.length === 0) {{
        const opt = document.createElement('option');
        opt.value = '';
        opt.textContent = 'No matching service requests';
        opt.disabled = true;
        codeSel.appendChild(opt);
        return;
      }}

      matchingCodes.forEach(code => {{
        const info = GEO_TRENDS.code_info[code];
        const opt = document.createElement('option');
        opt.value = code;
        opt.textContent = `${{info.desc}} [${{code}}]`;
        codeSel.appendChild(opt);
      }});

      if (defaultCode && matchingCodes.includes(defaultCode)) {{
        codeSel.value = defaultCode;
      }} else if (keepCurrentIfPossible && matchingCodes.includes(currentVal)) {{
        codeSel.value = currentVal;
      }} else {{
        codeSel.value = matchingCodes[0];
      }}
      renderTrajectoryChart();
    }}

    function selectTrajectoryCode(code) {{
      const searchInput = document.getElementById('traj-search');
      if (searchInput && searchInput.value) {{
        searchInput.value = '';
      }}
      const catSel = document.getElementById('traj-cat-select');
      const info = GEO_TRENDS.code_info && GEO_TRENDS.code_info[code];
      if (catSel && info && info.cat && catSel.value !== 'ALL' && catSel.value !== info.cat) {{
        catSel.value = info.cat;
      }}
      updateTrajectoryOptions(true, code);
    }}

    function toggleTrajDataset(idx) {{
      if (!trajChart) return;
      const isVisible = trajChart.isDatasetVisible(idx);
      trajChart.setDatasetVisibility(idx, !isVisible);
      trajChart.update();
      renderTrajLegend(getChartColors());
    }}

    function renderTrajLegend(colors) {{
      if (!trajChart) return;
      const legendEl = document.getElementById('traj-legend');
      if (!legendEl) return;

      const items = [
        {{ idx: 0, label: '2025 Time to Completion', type: 'line', color: colors.red }},
        {{ idx: 1, label: '2026 Time to Completion', type: 'line', color: colors.blue }},
        {{ idx: 2, label: '2025 Monthly Requests', type: 'bar', bg: colors.redBarBg, border: colors.redBarBorder }},
        {{ idx: 3, label: '2026 Monthly Requests', type: 'bar', bg: colors.blueBarBg, border: colors.blueBarBorder }}
      ];

      legendEl.innerHTML = items.map(it => {{
        const vis = trajChart.isDatasetVisible(it.idx);
        const iconSvg = it.type === 'line'
          ? `<svg width="28" height="12" style="margin-right:8px;flex-shrink:0;" aria-hidden="true"><line x1="0" y1="6" x2="28" y2="6" stroke="${{it.color}}" stroke-width="2.2" stroke-dasharray="3,3"/><circle cx="14" cy="6" r="3.5" fill="${{it.color}}" stroke="${{colors.bgCard}}" stroke-width="1"/></svg>`
          : `<svg width="28" height="12" style="margin-right:8px;flex-shrink:0;" aria-hidden="true"><rect x="0" y="2" width="28" height="8" rx="2" fill="${{it.bg}}" stroke="${{it.border}}" stroke-width="1"/></svg>`;
        return `
          <button type="button" aria-pressed="${{vis}}" onclick="toggleTrajDataset(${{it.idx}})" style="background:none;border:none;padding:2px 4px;font:inherit;display:flex;align-items:center;cursor:pointer;opacity:${{vis ? 1 : 0.35}};text-decoration:${{vis ? 'none' : 'line-through'}};user-select:none;">
            ${{iconSvg}}
            <span style="color:var(--text-main);font-weight:600;">${{it.label}}</span>
          </button>
        `;
      }}).join('');
    }}

    function renderTrajectoryChart() {{
      const code = document.getElementById('traj-code-select').value;
      const info = (GEO_TRENDS.code_info && GEO_TRENDS.code_info[code]) || {{ desc: code, cat: 'General', agency: 'DC' }};
      const series = TRAJECTORIES[code] || {{ m2025: [], m2026: [], res_days_2025: [], res_days_2026: [] }};

      const colors = getChartColors();
      const ctx = document.getElementById('trajectoryChart').getContext('2d');
      if (trajChart) trajChart.destroy();

      document.getElementById('traj-chart-title').textContent = `${{info.desc}} [${{code}}]`;

      const datasets = [
        {{
          type: 'line',
          label: '2025 Time to Completion',
          data: series.res_days_2025 || [],
          yAxisID: 'y1',
          borderColor: colors.red,
          backgroundColor: colors.red,
          pointBackgroundColor: colors.red,
          pointBorderColor: colors.bgCard,
          pointBorderWidth: 1,
          borderWidth: 2.2,
          borderDash: [3, 3],
          pointStyle: 'circle',
          pointRadius: 4,
          pointHoverRadius: 6,
          tension: 0.2,
          order: 1,
          spanGaps: false
        }},
        {{
          type: 'line',
          label: '2026 Time to Completion',
          data: series.res_days_2026 || [],
          yAxisID: 'y1',
          borderColor: colors.blue,
          backgroundColor: colors.blue,
          pointBackgroundColor: colors.blue,
          pointBorderColor: colors.bgCard,
          pointBorderWidth: 1,
          borderWidth: 2.5,
          borderDash: [3, 3],
          pointStyle: 'circle',
          pointRadius: 4,
          pointHoverRadius: 6,
          tension: 0.2,
          order: 1,
          spanGaps: false
        }},
        {{
          type: 'bar',
          label: '2025 Monthly Requests',
          data: series.m2025 || series.w2025 || [],
          yAxisID: 'y',
          backgroundColor: colors.redBarBg,
          borderColor: colors.redBarBorder,
          borderWidth: 1,
          borderRadius: 2,
          order: 2
        }},
        {{
          type: 'bar',
          label: '2026 Monthly Requests',
          data: series.m2026 || series.w2026 || [],
          yAxisID: 'y',
          backgroundColor: colors.blueBarBg,
          borderColor: colors.blueBarBorder,
          borderWidth: 1,
          borderRadius: 2,
          order: 2
        }}
      ];

      trajChart = new Chart(ctx, {{
        data: {{
          labels: MONTH_LABELS,
          datasets: datasets
        }},
        options: {{
          responsive: true,
          maintainAspectRatio: false,
          plugins: {{
            legend: {{ display: false }},
            title: {{ display: false }},
            tooltip: {{
              callbacks: {{
                label: function(context) {{
                  const val = context.parsed.y;
                  if (val === null || val === undefined) return ` ${{context.dataset.label}}: N/A`;
                  if (context.dataset.yAxisID === 'y1') {{
                    return ` ${{context.dataset.label}}: ${{val}} ${{val === 1 ? 'day' : 'days'}}`;
                  }}
                  return ` ${{context.dataset.label}}: ${{val.toLocaleString()}} requests`;
                }}
              }}
            }}
          }},
          scales: {{
            x: {{
              ticks: {{
                color: colors.muted,
                font: {{ family: 'IBM Plex Mono', size: 10 }},
                minRotation: 45,
                maxRotation: 45,
                autoSkip: false
              }},
              grid: {{ color: colors.grid }},
              title: {{
                display: true,
                text: 'Request Month',
                color: colors.muted,
                font: {{ family: 'IBM Plex Mono', size: 10 }}
              }}
            }},
            y: {{
              type: 'linear',
              position: 'left',
              beginAtZero: true,
              title: {{
                display: true,
                text: '311 Requests',
                color: colors.text,
                font: {{ family: 'IBM Plex Mono', size: 11 }}
              }},
              ticks: {{
                precision: 0,
                color: colors.muted,
                font: {{ family: 'IBM Plex Mono', size: 11 }},
                callback: function(val) {{ return Number.isInteger(val) ? val.toLocaleString() : ''; }}
              }},
              grid: {{ color: colors.grid }}
            }},
            y1: {{
              type: 'linear',
              position: 'right',
              beginAtZero: true,
              title: {{
                display: true,
                text: 'Completion Time',
                color: colors.text,
                font: {{ family: 'IBM Plex Mono', size: 11 }}
              }},
              ticks: {{
                precision: 0,
                color: colors.muted,
                font: {{ family: 'IBM Plex Mono', size: 11 }},
                callback: function(val) {{ return Number.isInteger(val) ? val + 'd' : ''; }}
              }},
              grid: {{ drawOnChartArea: false }}
            }}
          }}
        }}
      }});

      renderTrajLegend(colors);

      const strip = document.getElementById('traj-summary-strip');
      strip.innerHTML = `
        <div><strong>Category:</strong> ${{escapeHtml(info.cat)}} • <strong>Agency:</strong> ${{escapeHtml(info.agency)}}</div>
      `;
    }}

    function getAllSmds() {{
      if (!_allSmdMap) {{
        _allSmdMap = {{}};
        if (GEO_TRENDS.hierarchy && GEO_TRENDS.hierarchy.ancs) {{
          Object.entries(GEO_TRENDS.hierarchy.ancs).forEach(([anc, info]) => {{
            (info.smds || []).forEach(s => {{ _allSmdMap[s] = anc; }});
          }});
        }}
      }}
      return _allSmdMap;
    }}

    const _trendLoadPromises = {{}};

    async function ensureTrendGeoLoaded(prefix) {{
      const urlMap = {{
        'W:': 'data/web/trends_wards.json',
        'A:': 'data/web/trends_ancs.json',
        'S:': 'data/web/trends_smds.json'
      }};
      const url = urlMap[prefix];
      if (!url) return;
      if (_trendLoadPromises[prefix]) return _trendLoadPromises[prefix];
      _trendLoadPromises[prefix] = fetch(url)
        .then(res => {{
          if (!res.ok) throw new Error(`HTTP ${{res.status}}`);
          return res.json();
        }})
        .then(chunk => {{
          if (!GEO_TRENDS.geo_data) GEO_TRENDS.geo_data = {{}};
          Object.assign(GEO_TRENDS.geo_data, chunk);
        }})
        .catch(err => {{
          delete _trendLoadPromises[prefix];
          throw err;
        }});
      return _trendLoadPromises[prefix];
    }}

    function showTrendsLoadingRow(label) {{
      const tbody = document.querySelector('#emerging-table tbody');
      if (tbody) {{
        tbody.innerHTML = `<tr><td colspan="9" style="text-align:center;padding:18px;color:var(--text-muted);">Loading ${{escapeHtml(label)}} trends...</td></tr>`;
      }}
    }}

    async function handleWardDropdown(val) {{
      const ancSel = document.getElementById('anc-select');
      const smdSel = document.getElementById('smd-select');

      if (val === 'all') {{
        currentGeoKey = 'CITY';
        currentGeoLabel = 'Citywide (All Wards)';
        ancSel.innerHTML = '<option value="all">— Select Ward First —</option>';
        ancSel.disabled = true;
        smdSel.innerHTML = '<option value="all">— Select ANC First —</option>';
        smdSel.disabled = true;
      }} else {{
        currentGeoKey = 'W:' + val;
        const wInfo = GEO_TRENDS.hierarchy && GEO_TRENDS.hierarchy.wards && GEO_TRENDS.hierarchy.wards[val];
        currentGeoLabel = wInfo ? wInfo.name : `Ward ${{val}}`;

        ancSel.disabled = false;
        ancSel.innerHTML = `<option value="all">All ANCs in Ward ${{escapeHtml(val)}}</option>`;
        if (wInfo && wInfo.ancs) {{
          wInfo.ancs.forEach(a => {{
            const opt = document.createElement('option');
            opt.value = a;
            opt.textContent = `ANC ${{a}}`;
            ancSel.appendChild(opt);
          }});
        }}
        smdSel.innerHTML = '<option value="all">— Select ANC First —</option>';
        smdSel.disabled = true;
        if (!(GEO_TRENDS.geo_data && GEO_TRENDS.geo_data[currentGeoKey])) {{
          showTrendsLoadingRow(`Ward ${{val}}`);
          try {{
            await ensureTrendGeoLoaded('W:');
          }} catch (err) {{
            console.error('Failed to load Ward trends:', err);
          }}
        }}
      }}

      renderTrendsTable();
    }}

    async function handleAncDropdown(val) {{
      const wardVal = document.getElementById('ward-select').value;
      const smdSel = document.getElementById('smd-select');

      if (val === 'all') {{
        currentGeoKey = 'W:' + wardVal;
        const wInfo = GEO_TRENDS.hierarchy && GEO_TRENDS.hierarchy.wards && GEO_TRENDS.hierarchy.wards[wardVal];
        currentGeoLabel = wInfo ? wInfo.name : `Ward ${{wardVal}}`;
        smdSel.innerHTML = '<option value="all">— Select ANC First —</option>';
        smdSel.disabled = true;
        if (!(GEO_TRENDS.geo_data && GEO_TRENDS.geo_data[currentGeoKey])) {{
          showTrendsLoadingRow(`Ward ${{wardVal}}`);
          try {{
            await ensureTrendGeoLoaded('W:');
          }} catch (err) {{
            console.error('Failed to load Ward trends:', err);
          }}
        }}
      }} else {{
        currentGeoKey = 'A:' + val;
        const aInfo = GEO_TRENDS.hierarchy && GEO_TRENDS.hierarchy.ancs && GEO_TRENDS.hierarchy.ancs[val];
        const ancWards = (aInfo && aInfo.wards && aInfo.wards.length) ? aInfo.wards : (wardVal && wardVal !== 'all' ? [wardVal] : []);
        currentGeoLabel = ancWards.length > 1
          ? `ANC ${{val}} (Wards ${{ancWards.join(' & ')}})`
          : `ANC ${{val}} (Ward ${{wardVal !== 'all' ? wardVal : (aInfo ? aInfo.ward : '')}})`;
        smdSel.disabled = false;
        smdSel.innerHTML = `<option value="all">All SMDs in ANC ${{escapeHtml(val)}}</option>`;
        if (aInfo && aInfo.smds) {{
          aInfo.smds.forEach(s => {{
            const opt = document.createElement('option');
            opt.value = s;
            opt.textContent = `SMD ${{s}}`;
            smdSel.appendChild(opt);
          }});
        }}
        if (!(GEO_TRENDS.geo_data && GEO_TRENDS.geo_data[currentGeoKey])) {{
          showTrendsLoadingRow(`ANC ${{val}}`);
          try {{
            await ensureTrendGeoLoaded('A:');
          }} catch (err) {{
            console.error('Failed to load ANC trends:', err);
          }}
        }}
      }}

      renderTrendsTable();
    }}

    async function handleSmdDropdown(val) {{
      const ancVal = document.getElementById('anc-select').value;

      if (val === 'all') {{
        currentGeoKey = 'A:' + ancVal;
        const wardVal = document.getElementById('ward-select').value;
        const aInfo = GEO_TRENDS.hierarchy && GEO_TRENDS.hierarchy.ancs && GEO_TRENDS.hierarchy.ancs[ancVal];
        const ancWards = (aInfo && aInfo.wards && aInfo.wards.length) ? aInfo.wards : (aInfo && aInfo.ward ? [aInfo.ward] : []);
        currentGeoLabel = ancWards.length > 1
          ? `ANC ${{ancVal}} (Wards ${{ancWards.join(' & ')}})`
          : `ANC ${{ancVal}} (Ward ${{wardVal !== 'all' ? wardVal : (aInfo ? aInfo.ward : '')}})`;
      }} else {{
        currentGeoKey = 'S:' + val;
        currentGeoLabel = `SMD ${{val}}`;
        if (!(GEO_TRENDS.geo_data && GEO_TRENDS.geo_data[currentGeoKey])) {{
          showTrendsLoadingRow(`SMD ${{val}}`);
          try {{
            await ensureTrendGeoLoaded('S:');
          }} catch (err) {{
            console.error('Failed to load SMD trends:', err);
          }}
        }}
      }}

      renderTrendsTable();
    }}

    let _geoSearchTimer = null;
    function handleGeoSearch(query) {{
      if (_geoSearchTimer) clearTimeout(_geoSearchTimer);
      _geoSearchTimer = setTimeout(() => _runGeoSearch(query), 180);
    }}

    async function _runGeoSearch(query) {{
      const q = (query || '').trim().toUpperCase();
      if (!q) return;

      const smdMap = getAllSmds();
      const smdClean = q.replace(/^SMD[ \t]*/i, '');
      if (smdClean in smdMap) {{
        const anc = smdMap[smdClean];
        const aInfo = GEO_TRENDS.hierarchy.ancs[anc];
        const smdWardMap = GEO_TRENDS.hierarchy.smd_ward || {{}};
        const ward = smdWardMap[smdClean] || (aInfo ? aInfo.ward : anc[0]);
        document.getElementById('ward-select').value = ward;
        await handleWardDropdown(ward);
        document.getElementById('anc-select').value = anc;
        await handleAncDropdown(anc);
        document.getElementById('smd-select').value = smdClean;
        await handleSmdDropdown(smdClean);
        return;
      }}

      const ancClean = q.replace(/^ANC[ \t]*/i, '');
      if (GEO_TRENDS.hierarchy && GEO_TRENDS.hierarchy.ancs && GEO_TRENDS.hierarchy.ancs[ancClean]) {{
        const ward = GEO_TRENDS.hierarchy.ancs[ancClean].ward;
        document.getElementById('ward-select').value = ward;
        await handleWardDropdown(ward);
        document.getElementById('anc-select').value = ancClean;
        await handleAncDropdown(ancClean);
        return;
      }}

      const wardClean = q.replace(/^WARD[ \t]*/i, '');
      if (['1','2','3','4','5','6','7','8'].includes(wardClean)) {{
        document.getElementById('ward-select').value = wardClean;
        await handleWardDropdown(wardClean);
      }}
    }}

    function resetGeoFilter() {{
      document.getElementById('smd-search').value = '';
      document.getElementById('ward-select').value = 'all';
      handleWardDropdown('all');
      document.getElementById('filter-search').value = '';
      document.getElementById('filter-cat').value = 'ALL';
      filterTrendsTable();
    }}

    function renderTrendsTable() {{
      const isYTD = (document.getElementById('filter-period').value === 'YTD');
      const thC26 = document.getElementById('th-c26');
      const thC25 = document.getElementById('th-c25');
      const thT26 = document.getElementById('th-t26');
      const thT25 = document.getElementById('th-t25');
      if (thC26) thC26.textContent = isYTD ? '2026 #' : '2026 30d #';
      if (thC25) thC25.textContent = isYTD ? '2025 #' : '2025 30d #';
      if (thT26) thT26.textContent = isYTD ? '2026 Time' : '2026 30d Time';
      if (thT25) thT25.textContent = isYTD ? '2025 Time' : '2025 30d Time';

      const rawRows = (GEO_TRENDS.geo_data && GEO_TRENDS.geo_data[currentGeoKey]) || [];
      const tbody = document.querySelector('#emerging-table tbody');

      tbody.innerHTML = rawRows.map(row => {{
        const [scode, c26_ytd, c25_ytd, cpct_ytd, t26_ytd, t25_ytd, tpct_ytd, c26_30d, c25_30d, cpct_30d, t26_30d, t25_30d, tpct_30d] = row;
        const info = (GEO_TRENDS.code_info && GEO_TRENDS.code_info[scode]) || {{ desc: scode, cat: 'Other', agency: '' }};

        const c26 = isYTD ? c26_ytd : c26_30d;
        const c25 = isYTD ? c25_ytd : c25_30d;
        const cpct = isYTD ? cpct_ytd : cpct_30d;
        const t26 = isYTD ? t26_ytd : t26_30d;
        const t25 = isYTD ? t25_ytd : t25_30d;
        const tpct = isYTD ? tpct_ytd : tpct_30d;

        const cpctStr = (cpct !== null && cpct !== undefined) ? ((cpct >= 0 ? '+' : '') + cpct.toFixed(1) + '%') : (isYTD ? 'NEW' : 'N/A');
        const cpctCls = (cpct || 0) >= 20 ? 'kw-surge' : ((cpct || 0) <= -15 ? 'kw-decline' : '');

        const t26Str = (t26 !== null && t26 !== undefined) ? `${{t26}} ${{t26 === 1 ? 'day' : 'days'}}` : 'N/A';
        const t25Str = (t25 !== null && t25 !== undefined) ? `${{t25}} ${{t25 === 1 ? 'day' : 'days'}}` : 'N/A';

        const tpctStr = (tpct !== null && tpct !== undefined) ? ((tpct >= 0 ? '+' : '') + tpct.toFixed(1) + '%') : 'N/A';
        const tpctCls = (tpct || 0) >= 20 ? 'kw-surge' : ((tpct || 0) <= -15 ? 'kw-decline' : '');

        const cpctVal = (cpct !== null && cpct !== undefined) ? cpct : cpctStr;
        const t26Val = (t26 !== null && t26 !== undefined) ? t26 : 'N/A';
        const t25Val = (t25 !== null && t25 !== undefined) ? t25 : 'N/A';
        const tpctVal = (tpct !== null && tpct !== undefined) ? tpct : 'N/A';

        return `<tr data-code="${{escapeHtml(scode)}}" data-cat="${{escapeHtml(info.cat)}}">
          <td><code>${{escapeHtml(scode)}}</code></td>
          <td><a href="#chart-anchor" class="traj-select-link" style="color:var(--text-main);font-weight:700;">${{escapeHtml(info.desc)}}</a></td>
          <td>${{escapeHtml(info.cat)}}</td>
          <td class="num" data-val="${{c26 ?? 0}}">${{(c26 ?? 0).toLocaleString()}}</td>
          <td class="num" data-val="${{c25 ?? 0}}">${{(c25 ?? 0).toLocaleString()}}</td>
          <td class="num ${{cpctCls}}" data-val="${{cpctVal}}">${{cpctStr}}</td>
          <td class="num" data-val="${{t26Val}}">${{t26Str}}</td>
          <td class="num" data-val="${{t25Val}}">${{t25Str}}</td>
          <td class="num ${{tpctCls}}" data-val="${{tpctVal}}">${{tpctStr}}</td>
        </tr>`;
      }}).join('');

      const tableEl = document.getElementById('emerging-table');
      const activeTh = tableEl ? tableEl.querySelector('thead th[data-sort-dir]') : null;
      if (tableEl && activeTh && typeof sortTableByHeader === 'function') {{
        const dir = activeTh.getAttribute('data-sort-dir') || 'desc';
        sortTableByHeader(tableEl, activeTh, dir);
      }}

      filterTrendsTable();
    }}

    function filterTrendsTable() {{
      const cat = document.getElementById('filter-cat').value;
      const q = document.getElementById('filter-search').value.trim().toLowerCase();

      const rows = document.querySelectorAll('#emerging-table tbody tr');
      rows.forEach(r => {{
        const rCat = r.getAttribute('data-cat');
        const txt = r.textContent.toLowerCase();

        const matchCat = (cat === 'ALL' || rCat === cat);
        const matchQ = (!q || txt.includes(q));

        r.style.display = (matchCat && matchQ) ? '' : 'none';
      }});
    }}

    function getTrendsTableExportMeta() {{
      const period = document.getElementById('filter-period').value || 'YTD';
      const periodLabel = period === 'YTD' ? 'Year-to-Date' : 'Last 30 Days';
      const slug = String(currentGeoKey || 'CITY').toLowerCase().replace(/[^a-z0-9_-]+/g, '-');
      return {{
        title: `DC 311 Trends \u2022 ${{currentGeoLabel}} (${{periodLabel}})`,
        filename: `dc_311_trends_${{slug}}_${{period.toLowerCase()}}`
      }};
    }}

    function exportTrendsTableCsv() {{
      const meta = getTrendsTableExportMeta();
      exportTableToCSV('emerging-table', `${{meta.filename}}.csv`);
    }}

    function exportTrendsTablePdf() {{
      const meta = getTrendsTableExportMeta();
      exportTableToPDF('emerging-table', meta.title, `${{meta.filename}}.pdf`);
    }}

    function getTrendsChartExportMeta() {{
      const sel = document.getElementById('traj-code-select');
      const code = sel ? sel.value : 'ALL';
      const label = sel && sel.selectedIndex >= 0 ? sel.options[sel.selectedIndex].text : 'All 311 Requests';
      const safeCode = String(code || 'all').toLowerCase().replace(/[^a-z0-9_-]+/g, '-');
      return {{
        title: 'DC 311 Sentinel \u2022 Trends by Request',
        subtitle: label,
        filename: `dc-311-trends-${{safeCode}}`
      }};
    }}

    function renderOpaqueCardCanvas(cardEl) {{
      const colors = getChartColors();
      return html2canvas(cardEl, {{
        useCORS: true,
        backgroundColor: colors.bgCard,
        scale: 2.0
      }});
    }}

    async function exportTrendsChartPng() {{
      try {{
        const meta = getTrendsChartExportMeta();
        const cardEl = document.getElementById('traj-chart-card');
        const canvas = await renderOpaqueCardCanvas(cardEl);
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
        console.error('Failed to export trends PNG:', err);
        alert('PNG export failed: ' + (err.message || 'canvas render error'));
      }}
    }}

    async function exportTrendsChartPdf() {{
      try {{
        const meta = getTrendsChartExportMeta();
        const cardEl = document.getElementById('traj-chart-card');
        const canvas = await renderOpaqueCardCanvas(cardEl);
        const {{ jsPDF }} = window.jspdf;
        // US Letter Landscape: 11" x 8.5"
        const doc = new jsPDF({{ orientation: 'landscape', format: 'letter', unit: 'in' }});
        const imgData = canvas.toDataURL('image/png');

        doc.setFont('Courier', 'bold');
        doc.setFontSize(14);
        doc.setTextColor(15, 23, 42);
        doc.text(meta.title, 0.5, 0.55);

        doc.setFont('Courier', 'normal');
        doc.setFontSize(10);
        doc.setTextColor(51, 65, 85);
        doc.text(meta.subtitle, 0.5, 0.77);
        doc.text(`Generated: ${{new Date().toLocaleDateString()}}`, 10.5, 0.77, {{ align: 'right' }});

        const maxW = 10.0;
        const maxH = 6.9;
        const ratio = canvas.width / canvas.height;
        let w = maxW;
        let h = w / ratio;
        if (h > maxH) {{
          h = maxH;
          w = h * ratio;
        }}
        const x = 0.5 + (maxW - w) / 2;
        doc.addImage(imgData, 'PNG', x, 0.95, w, h);
        doc.save(`${{meta.filename}}.pdf`);
      }} catch (err) {{
        console.error('Failed to export trends PDF:', err);
        alert('PDF export failed: ' + (err.message || 'canvas render error'));
      }}
    }}

    function renderTemporalCharts() {{
      const colors = getChartColors();
      if (dowChart) dowChart.destroy();
      if (hourChart) hourChart.destroy();

      const makeTemporalOptions = (xFontSize) => ({{
        responsive: true,
        maintainAspectRatio: false,
        plugins: {{
          legend: {{
            labels: {{
              color: colors.text,
              font: {{ family: 'IBM Plex Mono', size: 11 }},
              boxWidth: 18,
              boxHeight: 8
            }}
          }},
          tooltip: {{
            callbacks: {{
              label: function(context) {{
                const val = context.parsed.y;
                if (val === null || val === undefined) return ` ${{context.dataset.label}}: N/A`;
                return ` ${{context.dataset.label}}: ${{val.toLocaleString()}} requests`;
              }}
            }}
          }}
        }},
        scales: {{
          x: {{
            ticks: {{ color: colors.text, font: {{ family: 'IBM Plex Mono', size: xFontSize }} }},
            grid: {{ display: false }}
          }},
          y: {{
            beginAtZero: true,
            ticks: {{
              color: colors.muted,
              font: {{ family: 'IBM Plex Mono', size: 11 }},
              callback: v => Number(v).toLocaleString()
            }},
            grid: {{ color: colors.grid }}
          }}
        }}
      }});

      dowChart = new Chart(document.getElementById('dowChart').getContext('2d'), {{
        type: 'bar',
        data: {{
          labels: TEMPORAL.dow_labels,
          datasets: [
            {{
              label: '2025 YTD Requests',
              data: TEMPORAL.dow_counts_2025 || [],
              backgroundColor: colors.redBarBg,
              borderColor: colors.redBarBorder,
              borderWidth: 1,
              borderRadius: 2
            }},
            {{
              label: '2026 YTD Requests',
              data: TEMPORAL.dow_counts_2026 || [],
              backgroundColor: colors.blueBarBg,
              borderColor: colors.blueBarBorder,
              borderWidth: 1,
              borderRadius: 2
            }}
          ]
        }},
        options: makeTemporalOptions(11)
      }});

      hourChart = new Chart(document.getElementById('hourChart').getContext('2d'), {{
        type: 'bar',
        data: {{
          labels: Array.from({{ length: 24 }}, (_, i) => `${{String(i).padStart(2, '0')}}:00`),
          datasets: [
            {{
              label: '2025 YTD Requests',
              data: TEMPORAL.hour_counts_2025 || [],
              backgroundColor: colors.redBarBg,
              borderColor: colors.redBarBorder,
              borderWidth: 1,
              borderRadius: 2
            }},
            {{
              label: '2026 YTD Requests',
              data: TEMPORAL.hour_counts_2026 || [],
              backgroundColor: colors.blueBarBg,
              borderColor: colors.blueBarBorder,
              borderWidth: 1,
              borderRadius: 2
            }}
          ]
        }},
        options: makeTemporalOptions(10)
      }});
    }}

    window.onThemeChange = function() {{
      renderTrajectoryChart();
      renderTemporalCharts();
    }};

    document.addEventListener('DOMContentLoaded', () => {{
      const tbody = document.querySelector('#emerging-table tbody');
      if (tbody) {{
        tbody.addEventListener('click', (e) => {{
          const link = e.target.closest('a.traj-select-link');
          if (!link) return;
          const tr = link.closest('tr');
          if (tr && tr.dataset && tr.dataset.code) {{
            selectTrajectoryCode(tr.dataset.code);
          }}
        }});
      }}
      initTrajectorySelect();
      renderTemporalCharts();
    }});
  </script>
</body>
</html>
"""

    out_path = os.path.join(BASE_DIR, "tables.html")
    atomic_write_text(out_path, html)
    print(f"Compiled {out_path}")


if __name__ == "__main__":
    build_trends()
