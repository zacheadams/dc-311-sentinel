#!/usr/bin/env python3
"""
Master data refresh and static site compilation pipeline for DC 311 Sentinel.
Usage:
  .venv/bin/python scripts/update_pipeline.py                         # Incremental fetch + full rebuild
  .venv/bin/python scripts/update_pipeline.py --full                  # Full 2025+2026 fetch + full rebuild
  .venv/bin/python scripts/update_pipeline.py --skip-fetch            # Rebuild warehouse, JSON, and HTML from local Parquet
  .venv/bin/python scripts/update_pipeline.py --sync-gdrive           # Also sync raw Parquet & warehouse to Google Drive
  .venv/bin/python scripts/update_pipeline.py --with-missed-collections  # Also rebuild sibling dc-missed-collections from warehouse
  .venv/bin/python scripts/update_pipeline.py --deploy                # Opt-in: update zach-online timestamp & deploy via Wrangler

Strictly adheres to Agents.md:
- Strictly zero emojis across code, logs, and outputs
"""

import argparse
import os
import subprocess
import sys
import time

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS_DIR = os.path.join(BASE_DIR, "scripts")
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from dc_shared.deploy import deploy_zach_online, update_thought_timestamp
from dc_shared.io_utils import atomic_write_text


def build_redirects():
    """Ensure legacy redirect pages (emerging.html, trends.html) stay in sync."""
    trends_redirect = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta http-equiv="refresh" content="0; url=tables.html">
  <link rel="canonical" href="tables.html">
  <title>DC 311 Sentinel • Redirecting to Trends</title>
</head>
<body>
  <p>This page has moved to <a href="tables.html">Trends</a>. Redirecting...</p>
</body>
</html>
"""
    for fname in ("emerging.html", "trends.html"):
        atomic_write_text(os.path.join(BASE_DIR, fname), trends_redirect)


def run_step(script_name, extra_args=None):
    cmd = [sys.executable, os.path.join(SCRIPTS_DIR, script_name)]
    if extra_args:
        cmd.extend(extra_args)
    print(f"=== Running {script_name} {' '.join(extra_args or [])} ===")
    t0 = time.time()
    subprocess.run(cmd, check=True)
    print(f"=== Completed {script_name} in {time.time() - t0:.1f}s ===\n")


def run_tests():
    print("=== Running DC 311 Sentinel test suite ===")
    t0 = time.time()
    subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"], cwd=BASE_DIR, check=True)
    print(f"=== Tests passed in {time.time() - t0:.1f}s ===\n")


def main():
    parser = argparse.ArgumentParser(description="DC 311 Sentinel data refresh and site build pipeline.")
    parser.add_argument("--full", action="store_true", help="Run full 2025+2026 ArcGIS fetch.")
    parser.add_argument("--skip-fetch", action="store_true", help="Rebuild from existing local Parquet files.")
    parser.add_argument("--sync-gdrive", action="store_true", help="Push raw Parquet and warehouse to Google Drive.")
    parser.add_argument("--with-missed-collections", action="store_true", help="Also rebuild sibling dc-missed-collections.")
    parser.add_argument("--deploy", action="store_true", help="Opt-in: update zach-online thought date and deploy via Wrangler.")
    parser.add_argument("--skip-deploy", action="store_true", help="Deprecated compatibility flag (deploy is now opt-in).")
    args = parser.parse_args()

    do_deploy = args.deploy and not args.skip_deploy and os.environ.get("SKIP_ZACH_ONLINE_DEPLOY") != "1"

    t_start = time.time()

    if not args.skip_fetch:
        run_step("fetch_boundaries.py")
        run_step("fetch_weather.py")
        run_step("fetch_311_data.py", ["--full"] if args.full else [])

    run_step("build_warehouse.py")
    run_step("analyze_311.py")
    run_step("build_index_page.py")
    run_step("build_trends_page.py")
    run_step("build_map_page.py")
    run_step("build_tables_page.py")
    run_step("build_wrapped_page.py")
    run_step("build_wards_page.py")
    build_redirects()

    if args.with_missed_collections:
        missed_dir = os.path.join(os.path.dirname(BASE_DIR), "dc-missed-collections")
        missed_script = os.path.join(missed_dir, "scripts", "update_pipeline.py")
        if not os.path.exists(missed_script):
            raise FileNotFoundError(f"Missing sibling dc-missed-collections pipeline at {missed_script}")
        print("=== Running sibling dc-missed-collections/scripts/update_pipeline.py ===")
        t0 = time.time()
        env = dict(os.environ)
        env["SENTINEL_DIR"] = BASE_DIR
        env["SKIP_ZACH_ONLINE_DEPLOY"] = "1"
        subprocess.run([sys.executable, missed_script], cwd=missed_dir, env=env, check=True)
        print(f"=== Completed dc-missed-collections pipeline in {time.time() - t0:.1f}s ===\n")

    if do_deploy or args.sync_gdrive:
        run_tests()

    if do_deploy:
        update_thought_timestamp(BASE_DIR, "311-sentinel")
        deploy_zach_online(BASE_DIR)

    if args.sync_gdrive:
        run_step("sync_gdrive.py", ["push"])

    print(f"Pipeline finished in {time.time() - t_start:.1f}s.")


if __name__ == "__main__":
    main()
