# OpenAQ v3 Parameter Coverage — Ahmedabad

- **Checked at (UTC):** `2026-12-20T05:32:19.606037+00:00`
- **Query point:** `lat=23.0225, lon=72.5714`
- **Radius:** `25000 m` (25 km)
- **Total locations returned:** `14`

> **Note on freshness counts:** `datetimeLast.utc` on `/v3/locations` is station-level across *all* sensors at that location, not per-sensor. Exact per-parameter hourly availability must be confirmed via `/v3/sensors/{id}/hours`.

## Parameter counts

| Parameter | CPCB-8? | Stations | Station updated ≤24h | Station updated ≤2h | Reported sensor units |
| --- | --- | ---: | ---: | ---: | --- |
| `pm25` | Yes | 14 | 10 | 9 | `µg/m³` |
| `co` | Yes | 13 | 9 | 8 | `µg/m³` |
| `no2` | Yes | 13 | 9 | 8 | `µg/m³` |
| `o3` | Yes | 13 | 9 | 8 | `µg/m³` |
| `pm10` | Yes | 13 | 9 | 8 | `µg/m³` |
| `so2` | Yes | 13 | 9 | 8 | `µg/m³` |
| `relativehumidity` | No | 13 | 10 | 9 | `%` |
| `temperature` | No | 13 | 10 | 9 | `c` |
| `no` | No | 12 | 9 | 8 | `µg/m³` |
| `nox` | No | 12 | 9 | 8 | `ppb` |
| `wind_direction` | No | 12 | 9 | 8 | `deg` |
| `wind_speed` | No | 12 | 9 | 8 | `m/s` |
| `pm1` | No | 1 | 1 | 1 | `µg/m³` |
| `um003` | No | 1 | 1 | 1 | `particles/cm³` |

### Missing CPCB-8 parameters

`nh3`, `pb`

### Summary notes

- **CPCB-8 stations updated ≤2h:** `9` total stations for `pm25` (**8** CPCB/IITM stations + **1** AirGradient station, `IIMA Ventures`, PM2.5 only). The other five present CPCB-8 parameters (`pm10`, `no2`, `o3`, `so2`, `co`) appear on those **8** CPCB/IITM stations updated ≤2h (**9** ≤24h, **13** total).
- **Reported units for gases:** `no2` = `µg/m³`, `o3` = `µg/m³`, `so2` = `µg/m³`, `co` = `µg/m³` (note: CPCB Table 3.11 uses `mg/m³` for CO, i.e., `÷ 1000`).
- **`nox` is not `no2`:** `nox` (`ppb`) is listed only as a non-CPCB-8 parameter and must **not** be substituted for `no2` (`µg/m³`).

## Stations found

| ID | Name | Provider | Station `datetimeLast.utc` | Sensors (unit) |
| ---: | --- | --- | --- | --- |
| `5057509` | IIMA Ventures | AirGradient | `2026-12-20T05:00:00Z` | pm1 (µg/m³), pm25 (µg/m³), relativehumidity (%), temperature (c), um003 (particles/cm³) |
| `6937` | Sector-10, Gandhinagar - GPCB | CPCB | `2026-12-20T04:30:00Z` | co (µg/m³), no (µg/m³), no2 (µg/m³), nox (ppb), o3 (µg/m³), pm10 (µg/m³), pm25 (µg/m³), relativehumidity (%), so2 (µg/m³), temperature (c), wind_direction (deg), wind_speed (m/s) |
| `6942` | Phase-4 GIDC, Vatva - GPCB | CPCB | `2026-12-20T04:30:00Z` | co (µg/m³), no (µg/m³), no2 (µg/m³), nox (ppb), o3 (µg/m³), pm10 (µg/m³), pm25 (µg/m³), relativehumidity (%), so2 (µg/m³), temperature (c), wind_direction (deg), wind_speed (m/s) |
| `5631` | Maninagar, Ahmedabad - GPCB | CPCB | `2026-12-20T04:15:00Z` | co (µg/m³), no (µg/m³), no2 (µg/m³), nox (ppb), o3 (µg/m³), pm10 (µg/m³), pm25 (µg/m³), relativehumidity (%), so2 (µg/m³), temperature (c), wind_direction (deg), wind_speed (m/s) |
| `227533` | Rakhial, Ahmedabad - IITM | CPCB | `2026-12-20T04:15:00Z` | co (µg/m³), no (µg/m³), no2 (µg/m³), nox (ppb), o3 (µg/m³), pm10 (µg/m³), pm25 (µg/m³), relativehumidity (%), so2 (µg/m³), temperature (c), wind_direction (deg), wind_speed (m/s) |
| `227534` | Gyaspur, Ahmedabad - IITM | CPCB | `2026-12-20T04:00:00Z` | co (µg/m³), no (µg/m³), no2 (µg/m³), nox (ppb), o3 (µg/m³), pm10 (µg/m³), pm25 (µg/m³), relativehumidity (%), so2 (µg/m³), temperature (c), wind_direction (deg), wind_speed (m/s) |
| `301387` | Raikhad, Ahmedabad - IITM | CPCB | `2026-12-20T04:00:00Z` | co (µg/m³), no (µg/m³), no2 (µg/m³), nox (ppb), o3 (µg/m³), pm10 (µg/m³), pm25 (µg/m³), relativehumidity (%), so2 (µg/m³), temperature (c), wind_direction (deg), wind_speed (m/s) |
| `3409336` | GIFT City, Gandhinagar - IITM | CPCB | `2026-12-20T04:00:00Z` | co (µg/m³), no (µg/m³), no2 (µg/m³), nox (ppb), o3 (µg/m³), pm10 (µg/m³), pm25 (µg/m³), relativehumidity (%), so2 (µg/m³), temperature (c), wind_direction (deg), wind_speed (m/s) |
| `227536` | Chandkheda, Ahmedabad - IITM | CPCB | `2026-12-20T03:45:00Z` | co (µg/m³), no (µg/m³), no2 (µg/m³), nox (ppb), o3 (µg/m³), pm10 (µg/m³), pm25 (µg/m³), relativehumidity (%), so2 (µg/m³), temperature (c), wind_direction (deg), wind_speed (m/s) |
| `228300` | SAC ISRO Satellite, Ahmedabad - IITM | CPCB | `2026-12-19T18:00:00Z` | co (µg/m³), no (µg/m³), no2 (µg/m³), nox (ppb), o3 (µg/m³), pm10 (µg/m³), pm25 (µg/m³), relativehumidity (%), so2 (µg/m³), temperature (c), wind_direction (deg), wind_speed (m/s) |
| `228303` | SAC ISRO Bopal, Ahmedabad - IITM | CPCB | `2026-12-18T17:30:00Z` | co (µg/m³), no (µg/m³), no2 (µg/m³), nox (ppb), o3 (µg/m³), pm10 (µg/m³), pm25 (µg/m³), relativehumidity (%), so2 (µg/m³), temperature (c), wind_direction (deg), wind_speed (m/s) |
| `228297` | SVPI Airport Hansol, Ahmedabad - IITM | CPCB | `2026-12-17T05:30:00Z` | co (µg/m³), no (µg/m³), no2 (µg/m³), nox (ppb), o3 (µg/m³), pm10 (µg/m³), pm25 (µg/m³), relativehumidity (%), so2 (µg/m³), temperature (c), wind_direction (deg), wind_speed (m/s) |
| `228298` | Sardar Vallabhbhai Patel Stadium, Ahmedabad - IITM | CPCB | `2025-08-29T16:00:00Z` | co (µg/m³), no (µg/m³), no2 (µg/m³), nox (ppb), o3 (µg/m³), pm10 (µg/m³), pm25 (µg/m³), relativehumidity (%), so2 (µg/m³), temperature (c), wind_direction (deg), wind_speed (m/s) |
| `228299` | GIFT City, Gandhinagar - IITM | caaqm | `2022-07-07T09:00:00Z` | co (µg/m³), no2 (µg/m³), o3 (µg/m³), pm10 (µg/m³), pm25 (µg/m³), so2 (µg/m³) |
