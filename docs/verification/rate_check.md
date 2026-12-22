# Live OpenAQ Rate-Budget Check — Ahmedabad

- **Endpoint:** `GET /zone-status?lat=23.0225&lon=72.5714`
- **Config:** `DEFAULT_HOURLY_MAX_STATIONS = 14`, `DEFAULT_PER_MINUTE = 40`, `BATCH_SIZE = 6`, `BATCH_PAUSE_S = 1.0`, `MAX_RETRIES_429 = 3`
- **Checked at (UTC):** `2026-12-22T06:13:33.067527+00:00` (cold), `2026-12-22T06:15:35.099637+00:00` (warm)

## Results

| Run | HTTP | Wall-clock time | `cache.air` / `cache.weather` | New OpenAQ HTTP calls | `http_calls` (in response `air`) | `rate_limited_429` | `sensors_queried` | `sensors_cached` | `stations_found` / `stations_used` | AQI (`aqi_label`) |
| --- | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| **Cold** | 200 | `122.055 s` | `false` / `false` | `80` (`1` `/locations` + `79` `/sensors/{id}/hours`) | `80` | `0` | `79` | `0` | `14` / `10` | `121` (`cpcb_method`) |
| **Warm** | 200 | `0.006 s` | `true` / `true` | `0` (served from `aq_cache` + `wx_cache`) | `80` (cached `aq_meta`) | `0` | `79` | `0` (cached `aq_meta`) | `14` / `10` | `121` (`cpcb_method`) |

## Notes
- All 14 PM stations within 25 km were queried (`79` realtime sensors, `0` failed, `0` rate-limited `429`s, `errors: []`).
- On the warm request, `aq_cache` hit immediately (`0.006 s`, `0` new HTTP calls), so `air` reflects the cached `aq_meta` from the cold run.
