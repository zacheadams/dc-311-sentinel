#!/usr/bin/env python3
"""
Thin compatibility shim re-exporting dc_shared.spatial_utils.
Strictly zero emojis.
"""

import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from dc_shared.spatial_utils import (  # noqa: E402, F401
    anc_sort_key,
    build_geo_hierarchy,
    compute_polygon_interior_point,
    get_bbox,
    get_poly_rings_list,
    is_point_in_poly,
    is_point_in_ring,
)
