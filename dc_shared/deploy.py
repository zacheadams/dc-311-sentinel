"""
Shared opt-in deployment helpers for sibling zach-online integration.
Requires CLOUDFLARE_ACCOUNT_ID in environment; never hardcodes account IDs.
Strictly zero emojis.
"""

import os
import re
import subprocess
from datetime import datetime


def update_thought_timestamp(base_dir, slug):
    """Update updatedDate in sibling zach-online/src/content/thoughts/<slug>.md if present."""
    thought_path = os.path.join(
        os.path.dirname(os.path.abspath(base_dir)),
        "zach-online",
        "src",
        "content",
        "thoughts",
        f"{slug}.md",
    )
    if not os.path.exists(thought_path):
        return False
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
        return True
    return False


def deploy_zach_online(base_dir):
    """Build and deploy sibling zach-online via Wrangler (opt-in only)."""
    zach_dir = os.path.join(os.path.dirname(os.path.abspath(base_dir)), "zach-online")
    if not os.path.exists(zach_dir):
        print(f"Sibling zach-online directory not found at {zach_dir}; skipping deploy.")
        return

    account_id = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
    if not account_id:
        raise RuntimeError(
            "CLOUDFLARE_ACCOUNT_ID environment variable must be set to deploy zach-online."
        )

    local_wrangler = os.path.join(zach_dir, "node_modules", ".bin", "wrangler")
    wrangler_cmd = (
        [local_wrangler]
        if os.path.isfile(local_wrangler) and os.access(local_wrangler, os.X_OK)
        else ["npx", "--no-install", "wrangler"]
    )

    print("=== Building and deploying sibling zach-online via Wrangler ===")
    env = dict(os.environ)
    env["ASTRO_TELEMETRY_DISABLED"] = "1"
    env["CLOUDFLARE_ACCOUNT_ID"] = account_id
    subprocess.run(["npm", "run", "build"], cwd=zach_dir, env=env, check=True)
    subprocess.run(
        wrangler_cmd + ["pages", "deploy", "dist", "--project-name=zach-online", "--branch=main"],
        cwd=zach_dir,
        env=env,
        check=True,
    )
    print("=== Deployed zach-online ===")
