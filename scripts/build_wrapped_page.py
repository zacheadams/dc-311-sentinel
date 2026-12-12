#!/usr/bin/env python3
"""
Compiles the Standalone Unlisted 2026 Wrapped Placeholder Page (wrapped.html).
Strictly adheres to Agents.md:
- Primary monospace font (IBM Plex Mono)
- Lo-fi black & white aesthetic with light/dark theme toggle
- 2px border radius on buttons, cards, badges, inputs, and tables
- US Letter print sizing (@page { size: letter; })
- Zero emojis across code, markup, and UI
"""

import json
import os
from datetime import datetime
from html import escape

from ui_common import (
    COMMON_CSS,
    COMMON_HEAD_FONTS,
    COMMON_THEME_AND_SORT_JS,
    render_footer,
)
from dc_shared.io_utils import atomic_write_text

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

MONTH_NAMES = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]


def _format_hour_12(hour_idx):
    """Format 0-23 hour index into a readable 12-hour label."""
    if hour_idx == 0:
        return "12:00 AM"
    if hour_idx < 12:
        return f"{hour_idx}:00 AM"
    if hour_idx == 12:
        return "12:00 PM"
    return f"{hour_idx - 12}:00 PM"


def _render_standalone_nav(subtitle):
    """Render standalone header without Index/Map/Trends navigation links."""
    return f"""  <nav class="site-nav" aria-label="Primary navigation">
    <div class="nav-brand">
      <span class="nav-title">DC 311 Sentinel • 2026 Wrapped</span>
      <span class="nav-subtitle">{escape(subtitle)}</span>
    </div>
    <div class="nav-links">
      <button type="button" id="theme-toggle-btn" class="btn-action" aria-pressed="false" onclick="toggleTheme()">Theme: Light</button>
    </div>
  </nav>"""


def build_wrapped():
    with open(os.path.join(BASE_DIR, "data", "summary_top.json"), "r", encoding="utf-8") as f:
        summary = json.load(f)
    with open(os.path.join(BASE_DIR, "data", "emerging_issues.json"), "r", encoding="utf-8") as f:
        emerging = json.load(f)
    with open(os.path.join(BASE_DIR, "data", "geography_stats.json"), "r", encoding="utf-8") as f:
        geo = json.load(f)
    with open(os.path.join(BASE_DIR, "data", "operational_patterns.json"), "r", encoding="utf-8") as f:
        patterns = json.load(f)

    meta = summary["metadata"]
    cutoff_dt = datetime.strptime(meta["cutoff_date"], "%Y-%m-%d")
    cutoff_label = f"{cutoff_dt.strftime('%b')} {cutoff_dt.day}, {cutoff_dt.year}"

    sla_delta = meta["sla_pct_2026"] - meta["sla_pct_2025"]
    med25 = meta.get("median_res_hours_2025")
    med26 = meta.get("median_res_hours_2026")
    med_pct = ((med26 - med25) / med25) * 100 if (med25 and med26 is not None) else 0.0
    yoy_cls = "kw-surge" if meta["yoy_pct"] > 0 else ("kw-decline" if meta["yoy_pct"] < 0 else "")
    d30_cls = "kw-surge" if meta["d30_yoy_pct"] > 0 else ("kw-decline" if meta["d30_yoy_pct"] < 0 else "")
    med_cls = "kw-decline" if med_pct < 0 else ("kw-surge" if med_pct > 0 else "")
    sla_cls = "kw-surge" if sla_delta < 0 else ("kw-decline" if sla_delta > 0 else "")

    # Chapter 02: Top 5 service requests by 2026 YTD volume
    top5_queries = summary["service_queries"][:5]
    top5_cards_html = []
    for idx, q in enumerate(top5_queries, start=1):
        yoy_val = q.get("yoy_pct")
        yoy_str = f"{yoy_val:+.1f}% YoY" if yoy_val is not None else "N/A"
        yoy_item_cls = "kw-surge" if (yoy_val or 0) >= 15 else ("kw-decline" if (yoy_val or 0) <= -10 else "")
        med_str = f"{q['median_res_hours']:.1f}h" if q.get("median_res_hours") is not None else "N/A"
        sla_str = f"{q['sla_pct']:.1f}%" if q.get("sla_pct") is not None else "N/A"
        top5_cards_html.append(
            f"""        <div class="card">
          <div class="card-meta-row">
            <span class="badge badge-neutral">Rank #{idx}</span>
            <span class="card-code"><code>{escape(q['service_code'])}</code> • {escape(q['agency'])}</span>
          </div>
          <div class="card-title">{escape(q['service_desc'])}</div>
          <div class="card-stat-big">{q['count_2026_ytd']:,} <span class="card-stat-delta {yoy_item_cls}">({yoy_str})</span></div>
          <div class="card-subline">Share: <strong>{q['share_2026_pct']:.2f}%</strong> • Median: <strong>{med_str}</strong> • SLA: <strong>{sla_str}</strong></div>
        </div>"""
        )

    # Chapter 03: Breakout surges (>=500 YTD requests) & 2026 newcomers
    surging_items = sorted(
        [
            item for item in emerging["items"]
            if item.get("ytd_2026", 0) >= 500 and item.get("ytd_yoy_pct") is not None
        ],
        key=lambda item: item["ytd_yoy_pct"],
        reverse=True,
    )[:4]

    surge_cards_html = []
    for item in surging_items:
        d30_str = f"{item['d30_yoy_pct']:+.1f}%" if item.get("d30_yoy_pct") is not None else "N/A"
        surge_cards_html.append(
            f"""        <div class="card">
          <div class="card-meta-row">
            <span class="badge badge-surge">Breakout Surge</span>
            <span class="card-code"><code>{escape(item['service_code'])}</code> • {escape(item['agency'])}</span>
          </div>
          <div class="card-title">{escape(item['service_desc'])}</div>
          <div class="card-stat-big"><span class="kw-surge">{item['ytd_yoy_pct']:+.1f}%</span> <span class="card-stat-delta">({item['ytd_2026']:,} vs. {item['ytd_2025']:,})</span></div>
          <div class="card-subline">Last 30d YoY: <strong>{d30_str}</strong> • Category: <strong>{escape(item['category'])}</strong></div>
        </div>"""
        )

    newcomers = sorted(
        [
            item for item in emerging["items"]
            if item.get("ytd_2025", 0) == 0 and item.get("ytd_2026", 0) >= 100
        ],
        key=lambda item: item["ytd_2026"],
        reverse=True,
    )[:2]
    for item in newcomers:
        surge_cards_html.append(
            f"""        <div class="card">
          <div class="card-meta-row">
            <span class="badge badge-weather">New in 2026</span>
            <span class="card-code"><code>{escape(item['service_code'])}</code> • {escape(item['agency'])}</span>
          </div>
          <div class="card-title">{escape(item['service_desc'])}</div>
          <div class="card-stat-big">{item['ytd_2026']:,} <span class="card-stat-delta">(0 in 2025)</span></div>
          <div class="card-subline">Last 30d: <strong>{item['d30_2026']:,}</strong> • Category: <strong>{escape(item['category'])}</strong></div>
        </div>"""
        )

    # Chapter 04: District Filing Rhythm (peak month, day of week, hour, and top agency)
    categories = summary["categories"]
    monthly_totals = [sum(c["monthly_2026"][i] for c in categories) for i in range(12)]
    peak_month_idx = max(range(12), key=lambda i: monthly_totals[i])
    peak_month_name = MONTH_NAMES[peak_month_idx]
    peak_month_count = monthly_totals[peak_month_idx]

    temporal = patterns["temporal"]
    dow_labels = temporal["dow_labels"]
    dow_counts = temporal["dow_counts_2026"]
    peak_dow_idx = max(range(len(dow_counts)), key=lambda i: dow_counts[i])
    peak_dow_name = dow_labels[peak_dow_idx]
    peak_dow_count = dow_counts[peak_dow_idx]

    hour_counts = temporal["hour_counts_2026"]
    peak_hour_idx = max(range(len(hour_counts)), key=lambda i: hour_counts[i])
    peak_hour_label = _format_hour_12(peak_hour_idx)
    peak_hour_count = hour_counts[peak_hour_idx]

    top_agency = patterns["agencies"][0] if patterns.get("agencies") else None
    top_agency_name = top_agency["agency"] if top_agency else "N/A"
    top_agency_share = f"{top_agency['share_2026_pct']:.1f}%" if top_agency else "N/A"
    top_agency_count = f"{top_agency['count_2026_ytd']:,}" if top_agency else "0"

    # Chapter 05: Ward 1 - 8 Snapshot
    wards = geo["wards"]
    ward_cards_html = []
    for w_num in range(1, 9):
        w = wards[str(w_num)]
        top_req = w["top_requests"][0]["service_desc"] if w.get("top_requests") else "N/A"
        sig_req = w["signature_concerns"][0] if w.get("signature_concerns") else None
        sig_str = f"{sig_req['service_desc']} ({sig_req['lq']}x LQ)" if sig_req else "N/A"
        w_yoy_cls = "kw-surge" if w["yoy_pct"] >= 15 else ("kw-decline" if w["yoy_pct"] <= -10 else "")
        ward_cards_html.append(
            f"""        <div class="card">
          <div class="card-meta-row">
            <span style="font-size:15px;font-weight:800;">Ward {w_num}</span>
            <span class="card-code">{escape(w['councilmember'])}</span>
          </div>
          <div class="card-stat-big">{w['count_2026_ytd']:,} <span class="card-stat-delta {w_yoy_cls}">({w['yoy_pct']:+.1f}% YoY)</span></div>
          <div class="card-subline">#1 Volume: <strong>{escape(top_req)}</strong></div>
          <div class="card-subline">Signature LQ: <strong>{escape(sig_str)}</strong></div>
        </div>"""
        )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="robots" content="noindex, nofollow">
  <title>DC 311 Sentinel • 2026 Wrapped (Draft)</title>
{COMMON_HEAD_FONTS}
  <style>
{COMMON_CSS}
    .page-container {{
      max-width: 1120px;
      padding: 28px 20px 16px 20px;
    }}
    .wrapped-hero {{
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: 2px;
      padding: 32px 24px;
      margin-bottom: 32px;
      box-shadow: var(--card-shadow);
    }}
    .wrapped-hero-top {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 10px;
      margin-bottom: 14px;
    }}
    .wrapped-title {{
      font-size: 28px;
      font-weight: 800;
      letter-spacing: -0.02em;
      line-height: 1.2;
      margin-bottom: 10px;
    }}
    .wrapped-desc {{
      font-size: 13px;
      color: var(--text-muted);
      line-height: 1.65;
      max-width: 780px;
    }}
    .grid-cards {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(245px, 1fr));
      gap: 12px;
    }}
    .card-meta-row {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      margin-bottom: 8px;
    }}
    .card-code {{
      font-size: 11px;
      color: var(--text-muted);
    }}
    .card-title {{
      font-size: 14px;
      font-weight: 800;
      color: var(--text-main);
      margin-bottom: 6px;
      line-height: 1.35;
    }}
    .card-stat-big {{
      font-size: 20px;
      font-weight: 800;
      color: var(--text-main);
      margin-bottom: 6px;
      font-variant-numeric: tabular-nums;
    }}
    .card-stat-delta {{
      font-size: 12px;
      font-weight: 600;
    }}
    .card-subline {{
      font-size: 11px;
      color: var(--text-muted);
      line-height: 1.5;
    }}
    .card-subline strong {{
      color: var(--text-main);
    }}
    .draft-slot {{
      margin-top: 12px;
      padding: 12px 14px;
      background: var(--bg-input);
      border: 1px dashed var(--border-dark);
      border-radius: 2px;
      font-size: 12px;
      color: var(--text-muted);
      line-height: 1.6;
    }}
    .draft-slot strong {{
      color: var(--text-main);
    }}
    .checklist-list {{
      list-style: none;
      display: grid;
      gap: 8px;
      font-size: 12px;
      color: var(--text-muted);
    }}
    .checklist-list li {{
      padding: 8px 12px;
      background: var(--bg-input);
      border-left: 3px solid var(--accent);
      border-radius: 2px;
    }}
    @media print {{
      .wrapped-hero, .card, .draft-slot {{
        box-shadow: none !important;
        break-inside: avoid;
      }}
    }}
  </style>
</head>
<body>
{_render_standalone_nav(f"Placeholder Draft — 2026 Sentinel Data through {cutoff_label}")}

  <main class="page-container">
    <!-- Hero / Draft Banner -->
    <section class="wrapped-hero">
      <div class="wrapped-hero-top">
        <span class="badge badge-weather">Draft Placeholder • Unlisted</span>
        <span class="tag-pill">Coverage: Jan 1 – {escape(cutoff_label)}</span>
      </div>
      <h1 class="wrapped-title">DC 311 Wrapped: 2026 Year in Review</h1>
      <p class="wrapped-desc">
        Standalone placeholder page staged for the upcoming 2026 DC 311 Wrapped post on <strong>thoughts.zach.online</strong>.
        All metrics below are live-compiled from the DC 311 Sentinel data warehouse and will be paired with final editorial narrative and custom visuals once the post is ready.
      </p>
      <div class="draft-slot">
        <strong>[Editorial Lead Placeholder]</strong> Reserve this opening slot for the 2026 thesis, year-end framing, and direct link back to the companion essay on thoughts.zach.online.
      </div>
    </section>

    <!-- Chapter 01: District-Wide Totals -->
    <section class="section-block">
      <div class="section-header">
        <div>
          <h2 class="section-title">01. The Big Picture (2026 YTD)</h2>
          <p class="section-subtitle">District-wide 311 volume, turnaround speed, SLA compliance, and active backlog through {escape(cutoff_label)}</p>
        </div>
        <span class="tag-pill">Source: summary_top.json</span>
      </div>
      <div class="kpi-row">
        <div class="kpi-box">
          <div class="kpi-num">{meta['total_2026_ytd']:,}<br><span style="font-size:15px;" class="{yoy_cls}">({meta['yoy_pct']:+.1f}%)</span></div>
          <div class="kpi-label">2026 YTD Requests</div>
          <div class="kpi-sub">vs. {meta['total_2025_ytd']:,} in 2025</div>
        </div>
        <div class="kpi-box">
          <div class="kpi-num">{meta['d30_2026']:,}<br><span style="font-size:15px;" class="{d30_cls}">({meta['d30_yoy_pct']:+.1f}%)</span></div>
          <div class="kpi-label">Last 30 Days Requests</div>
          <div class="kpi-sub">vs. {meta['d30_2025']:,} in 2025</div>
        </div>
        <div class="kpi-box">
          <div class="kpi-num">{meta['median_res_hours_2026']:.1f}h<br><span style="font-size:15px;" class="{med_cls}">({med_pct:+.1f}%)</span></div>
          <div class="kpi-label">Median Resolution Time</div>
          <div class="kpi-sub">vs. {meta['median_res_hours_2025']:.1f}h in 2025</div>
        </div>
        <div class="kpi-box">
          <div class="kpi-num">{meta['sla_pct_2026']:.1f}%<br><span style="font-size:15px;" class="{sla_cls}">({sla_delta:+.1f} pp)</span></div>
          <div class="kpi-label">On-Time SLA Compliance</div>
          <div class="kpi-sub">vs. {meta['sla_pct_2025']:.1f}% in 2025</div>
        </div>
        <div class="kpi-box">
          <div class="kpi-num">{meta['open_backlog_2026']:,}</div>
          <div class="kpi-label">Open 2026 Backlog</div>
          <div class="kpi-sub">{meta['distinct_descriptions_2026']} active 2026 service types</div>
        </div>
      </div>
    </section>

    <!-- Chapter 02: Top 5 Requests -->
    <section class="section-block">
      <div class="section-header">
        <div>
          <h2 class="section-title">02. Top 5 Most Requested Services</h2>
          <p class="section-subtitle">Highest-volume 311 service codes filed by District residents in 2026 YTD</p>
        </div>
        <span class="tag-pill">Top 5 Leaderboard</span>
      </div>
      <div class="grid-cards">
{chr(10).join(top5_cards_html)}
      </div>
      <div class="draft-slot">
        <strong>[Narrative Placeholder — Top Requests]</strong> Add commentary on what stayed #1 and which top-five staples grew fastest in 2026.
      </div>
    </section>

    <!-- Chapter 03: Breakout Surges & Newcomers -->
    <section class="section-block">
      <div class="section-header">
        <div>
          <h2 class="section-title">03. Breakout Surges &amp; 2026 Newcomers</h2>
          <p class="section-subtitle">Fastest-growing high-volume service types (&gt;=500 YTD) alongside newly introduced 2026 categories</p>
        </div>
        <span class="tag-pill">Source: emerging_issues.json</span>
      </div>
      <div class="grid-cards">
{chr(10).join(surge_cards_html)}
      </div>
      <div class="draft-slot">
        <strong>[Narrative Placeholder — Surges &amp; Newcomers]</strong> Highlight structural shifts (dockless complaints, DMV issues, winter storm impacts, LIHEAP) vs. one-off weather spikes.
      </div>
    </section>

    <!-- Chapter 04: District Filing Rhythm -->
    <section class="section-block">
      <div class="section-header">
        <div>
          <h2 class="section-title">04. District Filing Rhythm</h2>
          <p class="section-subtitle">Peak month, day of week, hour of day, and primary responding agency in 2026 YTD</p>
        </div>
        <span class="tag-pill">Source: operational_patterns.json</span>
      </div>
      <div class="grid-cards">
        <div class="card">
          <div class="card-meta-row">
            <span class="badge badge-neutral">Peak Month</span>
            <span class="card-code">2026 YTD</span>
          </div>
          <div class="card-title">{escape(peak_month_name)}</div>
          <div class="card-stat-big">{peak_month_count:,}</div>
          <div class="card-subline">Highest single-month request volume in 2026</div>
        </div>
        <div class="card">
          <div class="card-meta-row">
            <span class="badge badge-neutral">Busiest Weekday</span>
            <span class="card-code">Day of Week</span>
          </div>
          <div class="card-title">{escape(peak_dow_name)}</div>
          <div class="card-stat-big">{peak_dow_count:,}</div>
          <div class="card-subline">Most active filing day across all 2026 tickets</div>
        </div>
        <div class="card">
          <div class="card-meta-row">
            <span class="badge badge-neutral">Peak Hour</span>
            <span class="card-code">Local DC Time</span>
          </div>
          <div class="card-title">{escape(peak_hour_label)}</div>
          <div class="card-stat-big">{peak_hour_count:,}</div>
          <div class="card-subline">Single busiest hour for incoming 311 submissions</div>
        </div>
        <div class="card">
          <div class="card-meta-row">
            <span class="badge badge-neutral">Top Agency</span>
            <span class="card-code">Workload Share</span>
          </div>
          <div class="card-title">{escape(top_agency_name)}</div>
          <div class="card-stat-big">{top_agency_share}</div>
          <div class="card-subline">{top_agency_count} requests routed in 2026 YTD</div>
        </div>
      </div>
      <div class="draft-slot">
        <strong>[Narrative Placeholder — Temporal &amp; Agency Notes]</strong> Add seasonal storm context, weekday/hour behavior, and agency workload takeaways.
      </div>
    </section>

    <!-- Chapter 05: Around the 8 Wards -->
    <section class="section-block">
      <div class="section-header">
        <div>
          <h2 class="section-title">05. Around the 8 Wards</h2>
          <p class="section-subtitle">2026 YTD request volume, #1 service request, and top disproportionate Location Quotient per Ward</p>
        </div>
        <span class="tag-pill">Source: geography_stats.json</span>
      </div>
      <div class="grid-cards">
{chr(10).join(ward_cards_html)}
      </div>
      <div class="draft-slot">
        <strong>[Narrative Placeholder — Ward Takeaways]</strong> Expand on neighborhood contrasts and Ward-specific stories for the final post.
      </div>
    </section>

    <!-- Editorial Placeholder Checklist -->
    <section class="section-block">
      <div class="card">
        <div class="card-meta-row">
          <span class="badge badge-neutral">Post Preparation</span>
          <span class="card-code">thoughts.zach.online</span>
        </div>
        <div class="card-title" style="margin-bottom:10px;">Reserved Slots for Final 2026 Wrapped Publication</div>
        <ul class="checklist-list">
          <li>1. Replace draft narrative placeholders with final 2026 analysis and full-year closeout figures once December completes.</li>
          <li>2. Add custom Wrapped charts, corridor callouts, or interactive card sharing if needed for the post.</li>
          <li>3. Link this standalone page from the new DC 311 Wrapped post on thoughts.zach.online when published.</li>
        </ul>
      </div>
    </section>

{render_footer(meta.get("cutoff_date"))}
  </main>

{COMMON_THEME_AND_SORT_JS}
</body>
</html>
"""

    out_path = os.path.join(BASE_DIR, "wrapped.html")
    atomic_write_text(out_path, html)
    print(f"Compiled {out_path}")


if __name__ == "__main__":
    build_wrapped()
