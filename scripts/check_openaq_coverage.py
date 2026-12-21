"""Check OpenAQ v3 parameter coverage for Ahmedabad and save docs/coverage.md.

Usage:
    OPENAQ_API_KEY=... python scripts/check_openaq_coverage.py
"""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import sys

import httpx
import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "docs" / "coverage.md"
BASE_URL = "https://api.openaq.org/v3"

CPCB_EIGHT = {"pm10", "pm25", "no2", "o3", "co", "so2", "nh3", "pb"}


def _norm_param(sensor: dict) -> str:
    p = sensor.get("parameter") or {}
    name = p.get("name") or sensor.get("name") or ""
    return name.lower().replace(".", "")


def _parse_ts(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _load_ahmedabad_cfg() -> dict:
    data = yaml.safe_load((ROOT / "config" / "cities.yaml").read_text(encoding="utf-8"))
    return data["cities"]["ahmedabad"]


def fetch_all_locations(client: httpx.Client, lat: float, lon: float, radius_m: int) -> list[dict]:
    locations: list[dict] = []
    page = 1
    limit = 100
    while True:
        r = client.get(
            "/locations",
            params={
                "coordinates": f"{lat},{lon}",
                "radius": radius_m,
                "limit": limit,
                "page": page,
            },
        )
        r.raise_for_status()
        payload = r.json()
        batch = payload.get("results", [])
        locations.extend(batch)
        if len(batch) < limit:
            break
        page += 1
    return locations


def build_report(locations: list[dict], cfg: dict, now: datetime) -> str:
    cutoff_24h = now - timedelta(hours=24)
    cutoff_2h = now - timedelta(hours=2)

    param_stations: dict[str, set[int]] = defaultdict(set)
    param_units: dict[str, set[str]] = defaultdict(set)
    param_recent_24h: dict[str, set[int]] = defaultdict(set)
    param_recent_2h: dict[str, set[int]] = defaultdict(set)

    station_rows = []
    for loc in locations:
        sid = loc["id"]
        name = loc.get("name") or "(unnamed)"
        raw_last = (loc.get("datetimeLast") or {}).get("utc")
        last_dt = _parse_ts(raw_last)
        is_24h = last_dt is not None and last_dt >= cutoff_24h
        is_2h = last_dt is not None and last_dt >= cutoff_2h

        params_list = []
        for s in loc.get("sensors", []):
            pname = _norm_param(s)
            unit = ((s.get("parameter") or {}).get("units") or "").strip() or "(blank)"
            if not pname:
                continue
            param_stations[pname].add(sid)
            param_units[pname].add(unit)
            if is_24h:
                param_recent_24h[pname].add(sid)
            if is_2h:
                param_recent_2h[pname].add(sid)
            params_list.append(f"{pname} ({unit})")

        provider = (loc.get("provider") or {}).get("name") or "(unknown)"
        station_rows.append(
            (last_dt or datetime.min.replace(tzinfo=timezone.utc), sid, name, provider, raw_last or "none", sorted(set(params_list)))
        )

    station_rows.sort(key=lambda row: row[0], reverse=True)

    lines = [
        "# OpenAQ v3 Parameter Coverage — Ahmedabad",
        "",
        f"- **Checked at (UTC):** `{now.isoformat()}`",
        f"- **Query point:** `lat={cfg['lat']}, lon={cfg['lon']}`",
        f"- **Radius:** `{cfg['radius_m']} m` ({cfg['radius_m'] / 1000:.0f} km)",
        f"- **Total locations returned:** `{len(locations)}`",
        "",
        "> **Note on freshness counts:** `datetimeLast.utc` on `/v3/locations` is station-level across *all* sensors at that location, not per-sensor. Exact per-parameter hourly availability must be confirmed via `/v3/sensors/{id}/hours`.",
        "",
        "## Parameter counts",
        "",
        "| Parameter | CPCB-8? | Stations | Station updated ≤24h | Station updated ≤2h | Reported sensor units |",
        "| --- | --- | ---: | ---: | ---: | --- |",
    ]

    ordered_params = sorted(
        param_stations.keys(),
        key=lambda p: (0 if p in CPCB_EIGHT else 1, -len(param_stations[p]), p),
    )
    for p in ordered_params:
        units_str = ", ".join(f"`{u}`" for u in sorted(param_units[p]))
        cpcb_flag = "Yes" if p in CPCB_EIGHT else "No"
        lines.append(
            f"| `{p}` | {cpcb_flag} | {len(param_stations[p])} | {len(param_recent_24h[p])} | {len(param_recent_2h[p])} | {units_str} |"
        )

    missing_cpcb = sorted(CPCB_EIGHT - set(param_stations.keys()))
    lines.extend([
        "",
        "### Missing CPCB-8 parameters",
        "",
    ])
    if missing_cpcb:
        lines.append(", ".join(f"`{p}`" for p in missing_cpcb))
    else:
        lines.append("None — all 8 CPCB pollutants appear on at least one station in OpenAQ metadata.")

    lines.extend([
        "",
        "## Stations found",
        "",
        "| ID | Name | Provider | Station `datetimeLast.utc` | Sensors (unit) |",
        "| ---: | --- | --- | --- | --- |",
    ])
    for _, sid, name, provider, raw_last, params_list in station_rows:
        lines.append(f"| `{sid}` | {name} | {provider} | `{raw_last}` | {', '.join(params_list)} |")

    lines.append("")
    return "\n".join(lines)


def main() -> int:
    load_dotenv(ROOT / ".env")
    key = os.environ.get("OPENAQ_API_KEY")
    if not key:
        print("Error: OPENAQ_API_KEY is not set.", file=sys.stderr)
        return 1

    cfg = _load_ahmedabad_cfg()
    now = datetime.now(timezone.utc)
    with httpx.Client(base_url=BASE_URL, headers={"X-API-Key": key}, timeout=20) as client:
        locations = fetch_all_locations(client, cfg["lat"], cfg["lon"], cfg["radius_m"])

    report = build_report(locations, cfg, now)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(report, encoding="utf-8")
    print(f"Wrote {OUT_PATH} ({len(locations)} locations)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
