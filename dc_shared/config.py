"""
Shared configuration loader reading dc-311-sentinel/data/config.json.
Strictly zero emojis.
"""

import json
import os

_DEFAULT_SENTINEL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_sentinel_config(sentinel_dir=None):
    """Load and return the parsed dc-311-sentinel/data/config.json dictionary."""
    base = sentinel_dir or os.environ.get("SENTINEL_DIR") or _DEFAULT_SENTINEL_DIR
    config_path = os.path.join(base, "data", "config.json")
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)


def get_ward_councilmembers(sentinel_dir=None):
    """Return {ward_str: councilmember_name} mapping from shared config.json."""
    cfg = load_sentinel_config(sentinel_dir)
    return dict(cfg.get("ward_councilmembers", {}))
