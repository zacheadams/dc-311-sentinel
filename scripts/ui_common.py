#!/usr/bin/env python3
"""
Shared UI styles, navigation bar, and theme management for DC 311 Sentinel.
Strictly adheres to Agents.md:
- Primary monospace font (IBM Plex Mono)
- Lo-fi black & white aesthetic with light/dark theme toggle
- 2px border radius on buttons, cards, badges, inputs, and tables
- US Letter print sizing (@page { size: letter; })
- Strictly zero emojis anywhere
"""

import os
import sys
from datetime import datetime
from html import escape

_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _BASE_DIR not in sys.path:
    sys.path.insert(0, _BASE_DIR)

from dc_shared.ui_helpers import (  # noqa: E402
    BASE_RESET_CSS,
    FONT_FACE_CSS,
    FOOTER_CSS,
    NAV_CSS,
    PRINT_BASE_CSS,
    SAFE_STORAGE_JS,
    render_theme_init_script,
    safe_json_for_script as _shared_safe_json,
)

COMMON_HEAD_FONTS = (
    "  <!-- Self-hosted IBM Plex Mono (loaded via @font-face in CSS) -->\n"
    + render_theme_init_script("dc_311_sentinel_theme")
)

COMMON_CSS = "\n".join([
    FONT_FACE_CSS,
    """
    :root {
      --font-mono: 'IBM Plex Mono', monospace;

      /* Light Theme (Default) */
      --bg-page: #f8fafc;
      --bg-surface: #ffffff;
      --bg-card: #ffffff;
      --bg-panel: rgba(255, 255, 255, 0.95);
      --bg-input: #f1f5f9;
      --border: #d4d4d8;
      --border-dark: #18181b;
      --border-focus: #09090b;
      --text-main: #09090b;
      --text-muted: #52525b;
      --text-dim: #71717a;
      --accent: #2563eb;
      --accent-hover: #1d4ed8;
      --surge-color: #dc2626;
      --decline-color: #16a34a;
      --combined-color: #2563eb;
      --warning-color: #d97706;
      --ward-boundary: #7c3aed;
      --card-shadow: 0 4px 12px rgba(0, 0, 0, 0.05);
      --badge-bg: rgba(37, 99, 235, 0.08);
      --badge-border: rgba(37, 99, 235, 0.25);
    }

    [data-theme="dark"] {
      /* Dark Theme */
      --bg-page: #09090b;
      --bg-surface: #121215;
      --bg-card: #121215;
      --bg-panel: rgba(18, 18, 21, 0.95);
      --bg-input: #18181b;
      --border: #27272a;
      --border-dark: #3f3f46;
      --border-focus: #f4f4f5;
      --text-main: #f4f4f5;
      --text-muted: #a1a1aa;
      --text-dim: #71717a;
      --accent: #38bdf8;
      --accent-hover: #0284c7;
      --surge-color: #ef4444;
      --decline-color: #22c55e;
      --combined-color: #38bdf8;
      --warning-color: #f59e0b;
      --ward-boundary: #c084fc;
      --card-shadow: 0 8px 24px rgba(0, 0, 0, 0.5);
      --badge-bg: rgba(56, 189, 248, 0.12);
      --badge-border: rgba(56, 189, 248, 0.3);
    }""",
    BASE_RESET_CSS,
    """
    body {
      background-color: var(--bg-page);
      color: var(--text-main);
      font-family: var(--font-mono);
      line-height: 1.5;
      padding-bottom: 64px;
      -webkit-font-smoothing: antialiased;
    }

    .kw-surge { color: var(--surge-color); font-weight: 700; }
    .kw-decline { color: var(--decline-color); font-weight: 700; }
    .kw-combined { color: var(--combined-color); font-weight: 700; }
    .kw-warn { color: var(--warning-color); font-weight: 700; }""",
    NAV_CSS,
    """
    .page-container {
      max-width: 1220px;
      margin: 0 auto;
      padding: 28px 20px;
    }

    .section-block {
      margin-bottom: 40px;
    }

    .section-header {
      border-bottom: 1px solid var(--border);
      padding-bottom: 10px;
      margin-bottom: 18px;
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      flex-wrap: wrap;
      gap: 10px;
    }

    .section-title {
      font-size: 16px;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.03em;
    }

    .section-subtitle {
      font-size: 12px;
      color: var(--text-muted);
    }

    .kpi-row {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(185px, 1fr));
      gap: 12px;
      margin-bottom: 32px;
    }

    .kpi-box {
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: 2px;
      padding: 16px;
      box-shadow: var(--card-shadow);
    }

    .kpi-num {
      font-size: 24px;
      font-weight: 800;
      color: var(--text-main);
      line-height: 1.15;
      margin-bottom: 4px;
    }

    .kpi-label {
      font-size: 11px;
      font-weight: 700;
      text-transform: uppercase;
      color: var(--text-muted);
      letter-spacing: 0.03em;
    }

    .kpi-sub {
      font-size: 11px;
      color: var(--text-dim);
      margin-top: 4px;
    }

    .card {
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: 2px;
      padding: 18px;
      box-shadow: var(--card-shadow);
    }

    .controls-bar {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      align-items: center;
      margin-bottom: 16px;
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: 2px;
      padding: 12px;
    }

    .control-group {
      display: flex;
      align-items: center;
      gap: 6px;
      font-size: 12px;
    }

    .control-label {
      font-size: 11px;
      font-weight: 700;
      text-transform: uppercase;
      color: var(--text-muted);
    }

    select, input[type="text"], input[type="search"] {
      background: var(--bg-input);
      color: var(--text-main);
      border: 1px solid var(--border);
      border-radius: 2px;
      padding: 6px 10px;
      font-size: 12px;
    }

    select:focus, input:focus {
      outline: none;
      border-color: var(--border-focus);
    }

    /* Tables */
    .table-wrap {
      overflow-x: auto;
      border: 1px solid var(--border);
      border-radius: 2px;
      background: var(--bg-card);
    }

    table.data-table {
      width: 100%;
      border-collapse: collapse;
      font-size: 12px;
    }

    table.data-table th,
    table.data-table td {
      padding: 8px 10px;
      border-bottom: 1px solid var(--border);
      text-align: left;
      vertical-align: top;
    }

    table.data-table th {
      background: var(--bg-input);
      font-size: 11px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.02em;
      color: var(--text-main);
      cursor: pointer;
      user-select: none;
      white-space: nowrap;
    }

    table.data-table th:hover {
      background: var(--badge-bg);
    }

    table.data-table th[data-sort-dir="asc"]::after {
      content: " \\2191";
      opacity: 0.7;
      font-size: 10px;
    }

    table.data-table th[data-sort-dir="desc"]::after {
      content: " \\2193";
      opacity: 0.7;
      font-size: 10px;
    }

    table.data-table tr:hover td {
      background: rgba(37, 99, 235, 0.03);
    }

    .num {
      text-align: right !important;
      font-variant-numeric: tabular-nums;
    }

    .badge {
      display: inline-block;
      padding: 2px 6px;
      font-size: 10px;
      font-weight: 700;
      border-radius: 2px;
      border: 1px solid var(--border);
      text-transform: uppercase;
      white-space: nowrap;
    }

    .badge-surge {
      color: var(--surge-color);
      border-color: var(--surge-color);
      background: rgba(220, 38, 38, 0.08);
    }

    .badge-decline {
      color: var(--decline-color);
      border-color: var(--decline-color);
      background: rgba(22, 163, 74, 0.08);
    }

    .badge-weather {
      color: var(--warning-color);
      border-color: var(--warning-color);
      background: rgba(217, 119, 6, 0.08);
    }

    .badge-neutral {
      color: var(--text-muted);
      border-color: var(--border);
      background: var(--bg-input);
    }

    .tag-pill {
      display: inline-block;
      padding: 1px 6px;
      margin: 1px 3px 1px 0;
      font-size: 10px;
      border: 1px solid var(--border);
      border-radius: 2px;
      background: var(--bg-input);
      color: var(--text-main);
    }""",
    FOOTER_CSS,
    PRINT_BASE_CSS,
])


def safe_json_for_script(obj):
    return _shared_safe_json(obj)


def render_footer(cutoff_date=None):
    dt = None
    if cutoff_date:
        try:
            dt = datetime.strptime(str(cutoff_date)[:10], "%Y-%m-%d")
        except ValueError:
            dt = None
    if dt is None:
        dt = datetime.now()
    return f"""    <footer class="site-footer">
      <p>Last Updated {dt.strftime('%B %d, %Y')}</p>
    </footer>"""


def render_nav(active_page, subtitle="Keeping track of a lot more than just bulk trash.", extra_buttons=""):
    pages = [
        ("index.html", "Index"),
        ("map.html", "Map"),
        ("tables.html", "Trends"),
    ]
    links_html = []
    for href, label in pages:
        if href == active_page:
            links_html.append(f'<a href="{href}" class="nav-link active" aria-current="page">{label}</a>')
        else:
            links_html.append(f'<a href="{href}" class="nav-link">{label}</a>')
    links_joined = "\n      ".join(links_html)
    extra_html = f"\n      {extra_buttons}" if extra_buttons else ""

    return f"""  <nav class="site-nav" aria-label="Primary navigation">
    <div class="nav-brand">
      <a href="index.html" class="nav-title">DC 311 Sentinel Monitoring System</a>
      <span class="nav-subtitle">{escape(subtitle)}</span>
    </div>
    <div class="nav-links">
      {links_joined}
      <button type="button" id="theme-toggle-btn" class="btn-action" aria-pressed="false" onclick="toggleTheme()">Theme: Light</button>{extra_html}
    </div>
  </nav>"""


COMMON_THEME_AND_SORT_JS = f"""  <script>
    function escapeHtml(str) {{
      if (str === null || str === undefined) return '';
      return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
    }}

{SAFE_STORAGE_JS}

    let currentTheme = document.documentElement.getAttribute('data-theme');
    if (currentTheme !== 'dark' && currentTheme !== 'light') {{
      const savedTheme = safeGetStorage('dc_311_sentinel_theme');
      if (savedTheme === 'dark' || savedTheme === 'light') {{
        currentTheme = savedTheme;
      }} else if (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) {{
        currentTheme = 'dark';
      }} else {{
        currentTheme = 'light';
      }}
      document.documentElement.setAttribute('data-theme', currentTheme);
    }}
    const themeBtn = document.getElementById('theme-toggle-btn');
    if (themeBtn) {{
      themeBtn.innerText = currentTheme === 'dark' ? 'Theme: Dark' : 'Theme: Light';
      themeBtn.setAttribute('aria-pressed', String(currentTheme === 'dark'));
    }}

    function toggleTheme() {{
      const nextTheme = currentTheme === 'dark' ? 'light' : 'dark';
      currentTheme = nextTheme;
      document.documentElement.setAttribute('data-theme', nextTheme);
      safeSetStorage('dc_311_sentinel_theme', nextTheme);
      const btn = document.getElementById('theme-toggle-btn');
      if (btn) {{
        btn.innerText = nextTheme === 'dark' ? 'Theme: Dark' : 'Theme: Light';
        btn.setAttribute('aria-pressed', String(nextTheme === 'dark'));
      }}
      if (typeof window.onThemeChange === 'function') {{
        window.onThemeChange(nextTheme);
      }}
    }}

    // Bidirectional Sortable Table Helper
    function sortTableByHeader(tableEl, th, dir) {{
      if (!tableEl || !th) return;
      const headers = Array.from(tableEl.querySelectorAll('thead th'));
      const colIdx = headers.indexOf(th);
      if (colIdx === -1) return;
      const tbody = tableEl.querySelector('tbody');
      if (!tbody) return;
      const rows = Array.from(tbody.querySelectorAll('tr'));

      headers.forEach(h => {{
        h.removeAttribute('data-sort-dir');
        h.setAttribute('aria-sort', 'none');
      }});
      th.setAttribute('data-sort-dir', dir);
      th.setAttribute('aria-sort', dir === 'asc' ? 'ascending' : 'descending');

      const isBottom = v => {{
        if (v === null || v === undefined) return true;
        const s = String(v).trim().toUpperCase();
        return s === '' || s === 'NEW' || s === 'N/A' || s === 'NULL' || s === 'UNDEFINED' || s === '-' || s === 'NONE';
      }};

      const getRowTieKey = row => {{
        const c1 = row.children[1] ? row.children[1].textContent.trim() : '';
        const c0 = row.children[0] ? row.children[0].textContent.trim() : '';
        return c1 || c0;
      }};

      rows.sort((a, b) => {{
        const cellA = a.children[colIdx];
        const cellB = b.children[colIdx];
        if (!cellA || !cellB) return 0;
        const rawA = cellA.getAttribute('data-val');
        const rawB = cellB.getAttribute('data-val');
        const txtCellA = cellA.textContent.trim();
        const txtCellB = cellB.textContent.trim();
        const valA = rawA !== null ? rawA : txtCellA;
        const valB = rawB !== null ? rawB : txtCellB;

        const aBottom = isBottom(valA) || isBottom(txtCellA);
        const bBottom = isBottom(valB) || isBottom(txtCellB);

        if (aBottom && !bBottom) return 1;
        if (!aBottom && bBottom) return -1;
        if (aBottom && bBottom) {{
          const aIsNew = String(valA).trim().toUpperCase() === 'NEW' || txtCellA.toUpperCase() === 'NEW';
          const bIsNew = String(valB).trim().toUpperCase() === 'NEW' || txtCellB.toUpperCase() === 'NEW';
          if (aIsNew && !bIsNew) return -1;
          if (!aIsNew && bIsNew) return 1;
          return getRowTieKey(a).localeCompare(getRowTieKey(b));
        }}

        const numA = parseFloat(String(valA).replace(/[,%+$x]/g, ''));
        const numB = parseFloat(String(valB).replace(/[,%+$x]/g, ''));
        const bothNum = !isNaN(numA) && !isNaN(numB) && String(valA).match(/^-?[0-9.,%+$x]+$/) && String(valB).match(/^-?[0-9.,%+$x]+$/);
        let cmp = 0;
        if (bothNum) {{
          cmp = numA - numB;
        }} else {{
          cmp = String(valA).localeCompare(String(valB), undefined, {{ numeric: true, sensitivity: 'base' }});
        }}
        if (cmp === 0) {{
          return getRowTieKey(a).localeCompare(getRowTieKey(b));
        }}
        return dir === 'asc' ? cmp : -cmp;
      }});

      rows.forEach(r => tbody.appendChild(r));
    }}

    function makeTableSortable(tableEl) {{
      if (!tableEl) return;
      const headers = tableEl.querySelectorAll('thead th');
      headers.forEach((th) => {{
        th.setAttribute('tabindex', '0');
        th.setAttribute('role', 'button');
        th.setAttribute('aria-sort', 'none');
        const triggerSort = () => {{
          const cur = th.getAttribute('data-sort-dir');
          let nextDir;
          if (!cur) {{
            nextDir = th.classList.contains('num') ? 'desc' : 'asc';
          }} else {{
            nextDir = cur === 'asc' ? 'desc' : 'asc';
          }}
          sortTableByHeader(tableEl, th, nextDir);
        }};
        th.addEventListener('click', triggerSort);
        th.addEventListener('keydown', (e) => {{
          if (e.key === 'Enter' || e.key === ' ') {{
            e.preventDefault();
            triggerSort();
          }}
        }});
      }});
    }}

    function exportTableToCSV(tableId, filename) {{
      const table = document.getElementById(tableId);
      if (!table) return;
      const rows = Array.from(table.querySelectorAll('tr'));
      const csvLines = rows.filter(r => r.style.display !== 'none').map(row => {{
        const cells = Array.from(row.querySelectorAll('th, td'));
        return cells.map(c => {{
          const clone = c.cloneNode(true);
          clone.querySelectorAll('.sort-indicator').forEach(el => el.remove());
          let val = clone.textContent.replace(/\\s+/g, ' ').trim();
          if (/^[=@\\t\\r]|^[+-](?!\\d+(\\.\\d+)?%?$)/.test(val)) val = "'" + val;
          return '"' + val.replace(/"/g, '""') + '"';
        }}).join(',');
      }});
      const blob = new Blob([csvLines.join('\\n')], {{ type: 'text/csv;charset=utf-8;' }});
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    }}

    function exportTableToPDF(tableId, title, filename) {{
      if (!window.jspdf || !window.jspdf.jsPDF) {{
        window.print();
        return;
      }}
      const {{ jsPDF }} = window.jspdf;
      const doc = new jsPDF({{ orientation: 'landscape', unit: 'in', format: 'letter' }});
      if (typeof doc.autoTable !== 'function') {{
        window.print();
        return;
      }}
      doc.setFont('courier', 'bold');
      doc.setFontSize(12);
      doc.text(title, 0.5, 0.55);
      doc.autoTable({{
        html: '#' + tableId,
        startY: 0.75,
        margin: {{ left: 0.5, right: 0.5, top: 0.5, bottom: 0.5 }},
        styles: {{ font: 'courier', fontSize: 7.5, cellPadding: 0.04 }},
        headStyles: {{ fillColor: [24, 24, 27], textColor: [255, 255, 255] }}
      }});
      doc.save(filename);
    }}

    document.addEventListener('DOMContentLoaded', () => {{
      document.querySelectorAll('table.data-table').forEach(makeTableSortable);
    }});
  </script>"""
