# CHANGES (`all-pollutants` branch)

Extends the prototype backend from PM-only latest-hour AQI to all eight CPCB National AQI pollutants using `/v3/sensors/{id}/hours`, per-sensor 15-minute caching, unit conversion (`µg/m³` / `mg/m³`), the Section 3.5 `I_LO - 1` rule, and the `cpcb_method`/`indicative` gate. Heat logic (AMC HAP 2018), Android app, and `main` branch are unchanged.

## New CPCB Breakpoints (`config/thresholds.yaml` → `cpcb_all`)

Primary summary table: **CPCB National AQI Report (2014), Table 3.11 (PDF p. 37 / printed p. 35)**.
Severe lower bounds start just above the previous band's upper bound (`Table 3.11` writes `X+`), and `severe_top_assumption` is explicitly `null` for every pollutant (no invented ceiling; values ≥ Severe lower bound return `500` with `exceeds_scale: true` and log a warning).

| Pollutant | Unit | Period | Individual Table & Source Page | Summary Table & Source Page | Bands (`c_lo–c_hi`) |
| --- | --- | --- | --- | --- | --- |
| `pm10` | `µg/m³` | `24h` | Table 3.5 (PDF p. 31 / printed p. 29) | Table 3.11 (PDF p. 37 / printed p. 35) | 0–50, 51–100, 101–250, 251–350, 351–430, 431+ (`null`) |
| `pm25` | `µg/m³` | `24h` | Table 3.6 (PDF p. 32 / printed p. 30) | Table 3.11 (PDF p. 37 / printed p. 35) | 0–30, 31–60, 61–90, 91–120, 121–250, 251+ (`null`) |
| `no2` | `µg/m³` | `24h` | Table 3.4 (printed p. 26; PDF page unverified) | Table 3.11 (PDF p. 37 / printed p. 35) | 0–40, 41–80, 81–180, 181–280, 281–400, 401+ (`null`) |
| `o3` | `µg/m³` | `8h` (`1h` if >208) | Table 3.8 (printed p. 32; PDF page unverified) | Table 3.11 (PDF p. 37 / printed p. 35) | 0–50, 51–100, 101–168, 169–208, 209–748*, 749+* (`null`) |
| `co` | `mg/m³` | `8h` | Table 3.3 (printed p. 24; PDF page unverified) | Table 3.11 (PDF p. 37 / printed p. 35) | 0–1.0, 1.1–2.0, 2.1–10, 10.1–17, 17.1–34, 34.1+ (`null`) |
| `so2` | `µg/m³` | `24h` | Table 3.9 (printed p. 33; PDF page unverified) | Table 3.11 (PDF p. 37 / printed p. 35) | 0–40, 41–80, 81–380, 381–800, 801–1600, 1601+ (`null`) |
| `nh3` | `µg/m³` | `24h` | Table 3.10 (PDF p. 37 / printed p. 35) | Table 3.11 (PDF p. 37 / printed p. 35) | 0–200, 201–400, 401–800, 801–1200, 1201–1800, 1801+ (`null`) |
| `pb` | `µg/m³` | `24h` (manual only) | Table 3.10 (PDF p. 37 / printed p. 35) | Table 3.11 (PDF p. 37 / printed p. 35) | 0–0.5, 0.6–1.0, 1.1–2.0, 2.1–3.0, 3.1–3.5, 3.6+ (`null`) |

## Backward-Compatible API Additions
Existing fields are kept unchanged. Added to `/zone-status` and `air`:
- `aqi_label`: `"cpcb_method"` (≥3 valid pollutants, ≥1 PM, all meeting hour rules) or `"indicative"`.
- `pollutants_used`: sorted list of contributing pollutants.
- `dominant_pollutant`: pollutant with maximum sub-index (also present in `air`).
- `exceeds_scale`: `true` if any pollutant reaches Severe lower bound with `severe_top_assumption: null`.
- `newest_valid_reading_utc`: most recent valid hour used across all stations.
- `oldest_valid_reading_utc`: oldest of the used stations' newest valid hours (shows station reporting spread).
- Freshness follows the CPCB 16-hour rule over a 24-hour window (and the 6-hour rule over an 8-hour window for `o3` and `co` as our prototype assumption), with no separate 2-hour cutoff.

## Items Not Verified / Assumptions
- **`FINAL-REPORT_AQI_.pdf` not present in workspace:** Could not copy it into `docs/sources/` or visually inspect PDF pages for **Tables 3.3, 3.4, 3.8, 3.9**, or **Section 3.5** / **Section 3.7** inside this sandbox.
- **Reference temperature/pressure for `ppb`/`ppm`:** Not stated in the 2014 CPCB PDF; `ppb` and `ppm` sensors are skipped with a logged warning.
- **8-hour validity rule:** Minimum `6` of `8` valid hours is a **prototype assumption** (not stated in the 2014 CPCB PDF).
- **Rounding to table precision:** Half-up rounding (`0` decimals for PM10, PM2.5, NO2, O3, SO2, NH3; `1` decimal for CO and Pb) is a **prototype assumption**. Note: the task prompt grouped Pb with integers, but Table 3.11 Pb bounds are 1-decimal (`0.5`, `0.6`, ..., `3.5`, `3.6`), including the `0.5`–`0.6` gap.
- **`I_LO - 1` vs. About sheet:** Section 3.5 subtracts 1 from `I_LO` when `I_LO > 50` (PM2.5 `31`/`45`/`60` → `50`/`74`/`100`), whereas the CPCB *About National AQI* sheet omits `-1` (`51`/`75`/`100`).
- **Missing Ahmedabad OpenAQ sensors:** `nh3` and `pb` have 0 stations in Ahmedabad OpenAQ v3 (`docs/coverage.md`); `pb` is manual-monitoring only per CPCB report.
