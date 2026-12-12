"""
Shared frontend/HTML serialization helpers.
Strictly zero emojis.
"""

import json

FONT_FACE_CSS = """    @font-face {
      font-family: 'IBM Plex Mono';
      font-style: normal;
      font-weight: 400;
      font-display: swap;
      src: url('assets/fonts/IBMPlexMono-Regular.woff2') format('woff2');
    }
    @font-face {
      font-family: 'IBM Plex Mono';
      font-style: italic;
      font-weight: 400;
      font-display: swap;
      src: url('assets/fonts/IBMPlexMono-Italic.woff2') format('woff2');
    }
    @font-face {
      font-family: 'IBM Plex Mono';
      font-style: normal;
      font-weight: 500;
      font-display: swap;
      src: url('assets/fonts/IBMPlexMono-Medium.woff2') format('woff2');
    }
    @font-face {
      font-family: 'IBM Plex Mono';
      font-style: normal;
      font-weight: 600;
      font-display: swap;
      src: url('assets/fonts/IBMPlexMono-SemiBold.woff2') format('woff2');
    }
    @font-face {
      font-family: 'IBM Plex Mono';
      font-style: normal;
      font-weight: 700;
      font-display: swap;
      src: url('assets/fonts/IBMPlexMono-Bold.woff2') format('woff2');
    }
    @font-face {
      font-family: 'IBM Plex Mono';
      font-style: normal;
      font-weight: 800;
      font-display: swap;
      src: url('assets/fonts/IBMPlexMono-Bold.woff2') format('woff2');
    }"""

BASE_RESET_CSS = """    *, *::before, *::after {
      box-sizing: border-box;
      margin: 0;
      padding: 0;
      font-family: inherit;
    }

    input, button, select, textarea, optgroup {
      font-family: var(--font-mono) !important;
    }

    a:focus-visible, button:focus-visible, input:focus-visible, select:focus-visible, textarea:focus-visible, [tabindex]:focus-visible {
      outline: 2px solid var(--accent);
      outline-offset: 2px;
    }"""

NAV_CSS = """    /* Top Navigation Bar */
    .site-nav {
      background: var(--bg-panel);
      backdrop-filter: blur(12px);
      border-bottom: 1px solid var(--border);
      position: sticky;
      top: 0;
      z-index: 1000;
      padding: 10px 20px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      flex-wrap: wrap;
    }

    .nav-brand {
      display: flex;
      flex-direction: column;
    }

    .nav-title {
      font-size: 14px;
      font-weight: 800;
      color: var(--text-main);
      letter-spacing: -0.01em;
      text-decoration: none;
    }

    .nav-subtitle {
      font-size: 11px;
      color: var(--text-muted);
    }

    .nav-links {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
    }

    .nav-link {
      color: var(--text-muted);
      text-decoration: none;
      font-size: 12px;
      font-weight: 600;
      padding: 5px 10px;
      border-radius: 2px;
      border: 1px solid transparent;
      transition: all 0.15s ease;
    }

    .nav-link:hover {
      color: var(--text-main);
      border-color: var(--border);
      background: var(--bg-input);
    }

    .nav-link.active {
      color: var(--text-main);
      background: var(--badge-bg);
      border-color: var(--badge-border);
      font-weight: 700;
    }

    .btn-action {
      background: var(--bg-surface);
      border: 1px solid var(--border);
      color: var(--text-main);
      padding: 5px 10px;
      border-radius: 2px;
      font-size: 11px;
      font-weight: 700;
      cursor: pointer;
      font-family: var(--font-mono);
      transition: all 0.15s ease;
    }

    .btn-action:hover {
      border-color: var(--text-main);
      background: var(--bg-input);
    }"""

FOOTER_CSS = """    .site-footer {
      margin-top: 56px;
      padding-top: 20px;
      padding-bottom: 24px;
      border-top: 1px solid var(--border);
      font-size: 11px;
      color: var(--text-muted);
      text-align: center;
    }
    .site-footer p {
      margin: 0;
    }"""

PRINT_BASE_CSS = """    @page {
      size: letter;
      margin: 0.5in;
    }

    @media print {
      .site-nav, .controls-bar, .no-print {
        display: none !important;
      }
      body {
        background: #ffffff !important;
        color: #000000 !important;
        padding-bottom: 0;
      }
      .page-container {
        max-width: 100%;
        padding: 0;
      }
      .card, .kpi-box, .table-wrap {
        box-shadow: none !important;
        border-color: #000000 !important;
      }
    }"""

SAFE_STORAGE_JS = """    function safeGetStorage(key) {
      try { return localStorage.getItem(key); } catch (_) { return null; }
    }
    function safeSetStorage(key, val) {
      try { localStorage.setItem(key, val); } catch (_) {}
    }"""


def render_theme_init_script(storage_key):
    """Return an inline head script that applies saved/system data-theme before first paint."""
    key_json = json.dumps(str(storage_key))
    return (
        "  <script>\n"
        "    (function() {\n"
        "      var theme = 'light';\n"
        "      try {\n"
        f"        var saved = localStorage.getItem({key_json});\n"
        "        if (saved === 'dark' || saved === 'light') {\n"
        "          theme = saved;\n"
        "        } else if (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) {\n"
        "          theme = 'dark';\n"
        "        }\n"
        "      } catch (_) {\n"
        "        if (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) {\n"
        "          theme = 'dark';\n"
        "        }\n"
        "      }\n"
        "      document.documentElement.setAttribute('data-theme', theme);\n"
        "    })();\n"
        "  </script>"
    )


def safe_json_for_script(obj):
    """
    Serialize obj as compact JSON safe for embedding directly inside HTML <script> tags.
    Escapes <, >, &, U+2028, U+2029 and rejects NaN/Infinity tokens.
    """
    return (
        json.dumps(obj, separators=(",", ":"), allow_nan=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )
