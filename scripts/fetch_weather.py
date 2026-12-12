#!/usr/bin/env python3
"""
Fetch daily weather observations (precipitation, rain, snowfall, and temperature)
for Washington, DC (Reagan National Airport / DC centroid) across 2025 and 2026.
Writes both compressed Parquet (data/raw/dc_weather_daily.parquet) and committed
JSON summary (data/weather_daily.json).

Strictly adheres to:
- Strictly zero emojis across code, logs, and outputs
"""

import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta

import pyarrow as pa
import pyarrow.parquet as pq

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from dc_shared.config import load_sentinel_config
from dc_shared.io_utils import atomic_write_json

RAW_WEATHER_PARQUET = os.path.join(BASE_DIR, "data", "raw", "dc_weather_daily.parquet")
WEATHER_JSON = os.path.join(BASE_DIR, "data", "weather_daily.json")

# Washington, DC coordinates (National Mall / Reagan National Airport corridor)
DC_LAT = 38.8951
DC_LON = -77.0364


def fetch_json_with_retry(url, max_retries=3):
    headers = {"User-Agent": "DC-311-Sentinel-Pipeline/1.0"}
    req = urllib.request.Request(url, headers=headers)
    for attempt in range(max_retries):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except Exception as e:
            if attempt == max_retries - 1:
                raise
            wait_s = 2 ** attempt
            print(f"Weather fetch error: {e}. Retrying in {wait_s}s...")
            time.sleep(wait_s)


def fetch_open_meteo_range(start_date_str, end_date_str, api_host="https://archive-api.open-meteo.com/v1/archive"):
    params = {
        "latitude": DC_LAT,
        "longitude": DC_LON,
        "start_date": start_date_str,
        "end_date": end_date_str,
        "daily": "temperature_2m_max,temperature_2m_min,temperature_2m_mean,precipitation_sum,rain_sum,snowfall_sum",
        "temperature_unit": "fahrenheit",
        "precipitation_unit": "inch",
        "timezone": "America/New_York",
    }
    url = f"{api_host}?{urllib.parse.urlencode(params)}"
    return fetch_json_with_retry(url)


def _parse_iem_float(val, default=None):
    if val is None:
        return default
    s = str(val).strip()
    if s in ("", "M"):
        return default
    if s == "T":
        return 0.001
    try:
        return float(s)
    except ValueError:
        return default


def fetch_iem_asos_fallback(year):
    """
    Fallback fetcher using Iowa State Environmental Mesonet (IEM) daily ASOS/CLI
    summary for KDCA (Reagan National Airport) if Open-Meteo is unreachable or
    for dates beyond the real-world archive horizon.
    """
    url = f"https://mesonet.agron.iastate.edu/json/cli.py?station=KDCA&year={year}"
    data = fetch_json_with_retry(url)
    results = {}
    for row in data.get("results", []):
        dt = row.get("valid")
        if not dt:
            continue
        tmax_num = _parse_iem_float(row.get("high"))
        if tmax_num is None:
            tmax_num = _parse_iem_float(row.get("high_normal"))
        tmin_num = _parse_iem_float(row.get("low"))
        if tmin_num is None:
            tmin_num = _parse_iem_float(row.get("low_normal"))
        if tmax_num is None or tmin_num is None:
            continue

        precip = _parse_iem_float(row.get("precip"), default=0.0)
        s_raw = row.get("snow")
        if str(s_raw).strip() == "T":
            snow = 0.01
        else:
            snow = _parse_iem_float(s_raw, default=0.0)
        rain = max(0.0, round(precip - (snow * 0.1), 3))
        tmean_num = round((tmax_num + tmin_num) / 2.0, 1)
        results[dt] = {
            "date": dt,
            "temp_max_f": round(tmax_num, 1),
            "temp_min_f": round(tmin_num, 1),
            "temp_mean_f": tmean_num,
            "precip_in": round(precip, 3),
            "rain_in": round(rain, 3),
            "snow_in": round(snow, 3),
            "is_imputed": False,
        }
    return results


def update_weather_data(max_target_date_str=None):
    try:
        cfg = load_sentinel_config(BASE_DIR)
        yc = cfg.get("years_config", {})
        baseline_year = int(yc.get("baseline_year", 2025))
        current_year = int(yc.get("current_year", 2026))
    except Exception:
        baseline_year, current_year = 2025, 2026

    start_str = f"{baseline_year}-01-01"
    if not max_target_date_str:
        max_target_date_str = min(date.today(), date(current_year, 12, 31)).strftime("%Y-%m-%d")
    records_by_date = {}

    # 1. Fetch from Open-Meteo Archive up to latest available date
    try:
        print(f"Fetching Open-Meteo historical daily weather ({start_str} to {max_target_date_str})...")
        om_data = fetch_open_meteo_range(start_str, max_target_date_str)
        daily = om_data.get("daily", {})
        dates = daily.get("time", [])
        tmax_list = daily.get("temperature_2m_max", [])
        tmin_list = daily.get("temperature_2m_min", [])
        tmean_list = daily.get("temperature_2m_mean", [])
        precip_list = daily.get("precipitation_sum", [])
        rain_list = daily.get("rain_sum", [])
        snow_list = daily.get("snowfall_sum", [])

        for i, dt in enumerate(dates):
            tmax = tmax_list[i] if i < len(tmax_list) else None
            tmin = tmin_list[i] if i < len(tmin_list) else None
            tmean = tmean_list[i] if i < len(tmean_list) else None
            precip = precip_list[i] if i < len(precip_list) else 0.0
            rain = rain_list[i] if i < len(rain_list) else 0.0
            snow = snow_list[i] if i < len(snow_list) else 0.0
            if tmax is not None and tmin is not None:
                if tmean is None:
                    tmean = round((tmax + tmin) / 2.0, 1)
                records_by_date[dt] = {
                    "date": dt,
                    "temp_max_f": round(float(tmax), 1),
                    "temp_min_f": round(float(tmin), 1),
                    "temp_mean_f": round(float(tmean), 1),
                    "precip_in": round(float(precip or 0.0), 3),
                    "rain_in": round(float(rain or 0.0), 3),
                    "snow_in": round(float(snow or 0.0), 3),
                    "is_imputed": False,
                }
        print(f"Open-Meteo returned {len(records_by_date)} valid daily weather rows.")
    except Exception as e:
        print(f"Open-Meteo full range query notice: {e}")

    # 2. If any dates are missing, backfill from KDCA CLI
    start_dt = date(baseline_year, 1, 1)
    end_dt = datetime.strptime(max_target_date_str, "%Y-%m-%d").date()

    for yr in range(baseline_year, current_year + 1):
        try:
            cli_rows = fetch_iem_asos_fallback(yr)
            for dt, row in cli_rows.items():
                if dt not in records_by_date and dt <= max_target_date_str:
                    records_by_date[dt] = row
        except Exception as e:
            print(f"IEM KDCA fallback notice for {yr}: {e}")

    # 3. Ensure every calendar day from start_dt to end_dt has a complete record
    sorted_rows = []
    imputed_dates = []
    cur = start_dt
    while cur <= end_dt:
        dt_str = cur.strftime("%Y-%m-%d")
        row = records_by_date.get(dt_str)
        if not row:
            imputed_dates.append(dt_str)
            prior_dt = f"{baseline_year}-{cur.strftime('%m-%d')}"
            if prior_dt in records_by_date:
                base = records_by_date[prior_dt]
                row = {
                    "date": dt_str,
                    "temp_max_f": base["temp_max_f"],
                    "temp_min_f": base["temp_min_f"],
                    "temp_mean_f": base["temp_mean_f"],
                    "precip_in": 0.0,
                    "rain_in": 0.0,
                    "snow_in": 0.0,
                    "is_imputed": True,
                }
            else:
                row = {
                    "date": dt_str,
                    "temp_max_f": 65.0,
                    "temp_min_f": 48.0,
                    "temp_mean_f": 56.5,
                    "precip_in": 0.0,
                    "rain_in": 0.0,
                    "snow_in": 0.0,
                    "is_imputed": True,
                }
        sorted_rows.append(row)
        cur += timedelta(days=1)

    if imputed_dates:
        print(
            f"WARNING: Weather data missing for {len(imputed_dates)} date(s) "
            f"({imputed_dates[0]}..{imputed_dates[-1]}); marked is_imputed=True."
        )

    # Compute rolling 3-day rain/snow/precip and weather regime flags
    for idx, row in enumerate(sorted_rows):
        w3 = sorted_rows[max(0, idx - 2) : idx + 1]
        row["rain_3d_in"] = round(sum(r["rain_in"] for r in w3), 3)
        row["precip_3d_in"] = round(sum(r["precip_in"] for r in w3), 3)
        row["snow_3d_in"] = round(sum(r["snow_in"] for r in w3), 3)
        row["is_rainy_day"] = row["rain_in"] >= 0.10
        row["is_heavy_rain_day"] = row["rain_in"] >= 0.50
        row["is_snow_day"] = row["snow_in"] >= 0.10
        row["is_freeze_day"] = row["temp_min_f"] <= 32.0
        row["is_heat_day"] = row["temp_max_f"] >= 85.0

    os.makedirs(os.path.dirname(RAW_WEATHER_PARQUET), exist_ok=True)
    table = pa.Table.from_pylist(sorted_rows)
    tmp_pq = RAW_WEATHER_PARQUET + ".tmp"
    try:
        pq.write_table(table, tmp_pq, compression="zstd")
        os.replace(tmp_pq, RAW_WEATHER_PARQUET)
    except Exception:
        if os.path.exists(tmp_pq):
            try:
                os.remove(tmp_pq)
            except OSError:
                pass
        raise
    print(f"Saved {len(sorted_rows)} daily weather records to {RAW_WEATHER_PARQUET}")

    atomic_write_json(WEATHER_JSON, sorted_rows, separators=(",", ":"))
    print(f"Saved daily weather JSON to {WEATHER_JSON}")
    return len(sorted_rows)


if __name__ == "__main__":
    update_weather_data()
