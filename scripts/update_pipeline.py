#!/usr/bin/env python3
"""
Master data refresh and static site compilation pipeline for DC 311 Sentinel.
Usage:
  .venv/bin/python scripts/update_pipeline.py                         # Incremental fetch + full rebuild
  .venv/bin/python scripts/update_pipeline.py --full                  # Full 2025+2026 fetch + full rebuild
  .venv/bin/python scripts/update_pipeline.py --skip-fetch            # Rebuild warehouse, JSON, and HTML from local Parquet
  .venv/bin/python scripts/update_pipeline.py --sync-gdrive           # Also sync raw Parquet & warehouse to Google Drive
  .venv/bin/python scripts/update_pipeline.py --with-missed-collections  # Also rebuild sibling dc-missed-collections from warehouse
  .venv/bin/python scripts/update_pipeline.py --skip-deploy              # Skip building/deploying sibling zach-online via Wrangler

Strictly adheres to Agents.md:
- Strictly zero emojis across code, logs, and outputs
"""

import os
import re
import subprocess
import sys
import time
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS_DIR = os.path.join(BASE_DIR, "scripts")


def run_step(script_name, extra_args=None):
    cmd = [sys.executable, os.path.join(SCRIPTS_DIR, script_name)]
    if extra_args:
        cmd.extend(extra_args)
    print(f"=== Running {script_name} {' '.join(extra_args or [])} ===")
    t0 = time.time()
    subprocess.run(cmd, check=True)
    print(f"=== Completed {script_name} in {time.time() - t0:.1f}s ===\n")


def update_thought_timestamp(slug):
    """Update updatedDate in sibling zach-online/src/content/thoughts/<slug>.md if present."""
    thought_path = os.path.join(
        os.path.dirname(BASE_DIR), "zach-online", "src", "content", "thoughts", f"{slug}.md"
    )
    if not os.path.exists(thought_path):
        return
    with open(thought_path, "r", encoding="utf-8") as f:
        content = f.read()
    now_iso = datetime.now().astimezone().isoformat(timespec="seconds")
    updated, count = re.subn(
        r"^updatedDate:\s*.*$",
        f"updatedDate: {now_iso}",
        content,
        count=1,
        flags=re.MULTILINE,
    )
    if count:
        with open(thought_path, "w", encoding="utf-8") as f:
            f.write(updated)
        print(f"Updated {thought_path} updatedDate -> {now_iso}")


def deploy_zach_online():
    """Build and deploy sibling zach-online via Wrangler if present."""
    zach_dir = os.path.join(os.path.dirname(BASE_DIR), "zach-online")
    if not os.path.exists(zach_dir):
        return
    print("=== Building and deploying sibling zach-online via Wrangler ===")
    t0 = time.time()
    env = dict(os.environ)
    env["ASTRO_TELEMETRY_DISABLED"] = "1"
    env.setdefault("CLOUDFLARE_ACCOUNT_ID", "9261ac50c4efaedd4ac813c9aad0590f")
    subprocess.run(["npm", "run", "build"], cwd=zach_dir, env=env, check=True)
    subprocess.run(
        ["npx", "-y", "wrangler", "pages", "deploy", "dist", "--project-name=zach-online", "--branch=main"],
        cwd=zach_dir,
        env=env,
        check=True,
    )
    print(f"=== Deployed zach-online in {time.time() - t0:.1f}s ===\n")


def main():
    t_start = time.time()
    skip_fetch = "--skip-fetch" in sys.argv
    full_fetch = "--full" in sys.argv
    sync_gdrive = "--sync-gdrive" in sys.argv
    with_missed_collections = "--with-missed-collections" in sys.argv
    skip_deploy = "--skip-deploy" in sys.argv or os.environ.get("SKIP_ZACH_ONLINE_DEPLOY") == "1"

    if not skip_fetch:
        run_step("fetch_boundaries.py")
        run_step("fetch_weather.py")
        run_step("fetch_311_data.py", ["--full"] if full_fetch else [])

    run_step("build_warehouse.py")
    run_step("analyze_311.py")
    run_step("build_index_page.py")
    run_step("build_trends_page.py")
    run_step("build_map_page.py")
    run_step("build_tables_page.py")
    run_step("build_wrapped_page.py")
    update_thought_timestamp("311-sentinel")

    if with_missed_collections:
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

    if not skip_deploy:
        deploy_zach_online()

    if sync_gdrive:
        run_step("sync_gdrive.py", ["push"])

    print(f"Pipeline finished in {time.time() - t_start:.1f}s.")


if __name__ == "__main__":
    main()
