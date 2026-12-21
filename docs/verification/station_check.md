# Hand Verification of Live OpenAQ Hourly Station Calculation

- **Station:** Sector-10, Gandhinagar - GPCB (location ID `6937`)
- **Reference `now` (UTC):** `2026-12-20T06:02:47.959725+00:00`
- **Station `datetimeLast.utc`:** `2026-12-20T04:30:00Z`
- **OpenAQ `/hours` freshness note:** At the time of this check (`2026-12-20T06:02:47.959725+00:00`), the newest hour across Ahmedabad's `/v3/sensors/{id}/hours` responses was `2026-12-20T02:30:00+00:00` (213 minutes old). Because `/zone-status` drops averaged readings older than `max_age_minutes=120`, the live `/zone-status` endpoint returned `air: null` with a staleness error — even though the station's 24h mean met CPCB's `≥16` valid-hour rule. The raw values below come directly from that live `/v3/sensors/{id}/hours` capture.
- Note on `o3` (sensor `12235729`): `5` valid hours in the last 8 hours (required ≥ 6 prototype assumption) — OpenAQ `/hours` endpoint lagged past the 8h window at check time (total raw records returned: `6`).


---

## `pm25` — sensor `12235731` (µg/m³, 24h window)

- **Valid hours counted:** `21` (required: ≥ `16`)
- **Window:** `2026-12-19T06:02:47.959725+00:00` to `2026-12-20T06:02:47.959725+00:00`

| # | Period End (UTC) | Value (`µg/m³`) |
| ---: | --- | ---: |
| 1 | `2026-12-19T06:30:00+00:00` | 53.90 |
| 2 | `2026-12-19T07:30:00+00:00` | 48.50 |
| 3 | `2026-12-19T08:30:00+00:00` | 38.60 |
| 4 | `2026-12-19T09:30:00+00:00` | 36.50 |
| 5 | `2026-12-19T10:30:00+00:00` | 30.50 |
| 6 | `2026-12-19T11:30:00+00:00` | 23.40 |
| 7 | `2026-12-19T12:30:00+00:00` | 25.40 |
| 8 | `2026-12-19T13:30:00+00:00` | 26.70 |
| 9 | `2026-12-19T14:30:00+00:00` | 39.90 |
| 10 | `2026-12-19T15:30:00+00:00` | 55.30 |
| 11 | `2026-12-19T16:30:00+00:00` | 61.90 |
| 12 | `2026-12-19T17:30:00+00:00` | 70.20 |
| 13 | `2026-12-19T18:30:00+00:00` | 77.60 |
| 14 | `2026-12-19T19:30:00+00:00` | 65.80 |
| 15 | `2026-12-19T20:30:00+00:00` | 63.80 |
| 16 | `2026-12-19T21:30:00+00:00` | 54.40 |
| 17 | `2026-12-19T22:30:00+00:00` | 44.80 |
| 18 | `2026-12-19T23:30:00+00:00` | 40.20 |
| 19 | `2026-12-20T00:30:00+00:00` | 42.90 |
| 20 | `2026-12-20T01:30:00+00:00` | 34.10 |
| 21 | `2026-12-20T02:30:00+00:00` | 30.20 |

### Hand Calculation
- Sum of 21 valid hourly values: `964.6000` µg/m³
- 24h mean: `964.6000 / 21 = 45.9333` µg/m³
- Rounded half-up to `0` decimal(s) (prototype assumption): **`46.0`** µg/m³
- Matching CPCB band (Table 3.11): **Satisfactory** (`B_LO=31`, `B_HI=60`, `I_LO=51`, `I_HI=100`)
- Section 3.5 adjustment (`I_LO' = I_LO - 1` if `I_LO > 50`): `I_LO' = 50`
- Formula: `I = ((100 - 50) / (60 - 31)) * (46.0 - 31) + 50 = 75.8621`
- Rounded sub-index: **`76`**
- Backend `app.aqi.pollutant_sub_index("pm25", 45.9333)` returned: **`76`** (`exceeds_scale=False`)
- Match: **YES**

## `pm10` — sensor `12235730` (µg/m³, 24h window)

- **Valid hours counted:** `21` (required: ≥ `16`)
- **Window:** `2026-12-19T06:02:47.959725+00:00` to `2026-12-20T06:02:47.959725+00:00`

| # | Period End (UTC) | Value (`µg/m³`) |
| ---: | --- | ---: |
| 1 | `2026-12-19T06:30:00+00:00` | 111.00 |
| 2 | `2026-12-19T07:30:00+00:00` | 103.00 |
| 3 | `2026-12-19T08:30:00+00:00` | 97.10 |
| 4 | `2026-12-19T09:30:00+00:00` | 102.00 |
| 5 | `2026-12-19T10:30:00+00:00` | 96.60 |
| 6 | `2026-12-19T11:30:00+00:00` | 88.50 |
| 7 | `2026-12-19T12:30:00+00:00` | 87.20 |
| 8 | `2026-12-19T13:30:00+00:00` | 94.40 |
| 9 | `2026-12-19T14:30:00+00:00` | 123.00 |
| 10 | `2026-12-19T15:30:00+00:00` | 150.00 |
| 11 | `2026-12-19T16:30:00+00:00` | 162.00 |
| 12 | `2026-12-19T17:30:00+00:00` | 193.00 |
| 13 | `2026-12-19T18:30:00+00:00` | 200.00 |
| 14 | `2026-12-19T19:30:00+00:00` | 163.00 |
| 15 | `2026-12-19T20:30:00+00:00` | 140.00 |
| 16 | `2026-12-19T21:30:00+00:00` | 101.00 |
| 17 | `2026-12-19T22:30:00+00:00` | 76.30 |
| 18 | `2026-12-19T23:30:00+00:00` | 70.60 |
| 19 | `2026-12-20T00:30:00+00:00` | 66.30 |
| 20 | `2026-12-20T01:30:00+00:00` | 63.60 |
| 21 | `2026-12-20T02:30:00+00:00` | 62.40 |

### Hand Calculation
- Sum of 21 valid hourly values: `2351.0000` µg/m³
- 24h mean: `2351.0000 / 21 = 111.9524` µg/m³
- Rounded half-up to `0` decimal(s) (prototype assumption): **`112.0`** µg/m³
- Matching CPCB band (Table 3.11): **Moderate** (`B_LO=101`, `B_HI=250`, `I_LO=101`, `I_HI=200`)
- Section 3.5 adjustment (`I_LO' = I_LO - 1` if `I_LO > 50`): `I_LO' = 100`
- Formula: `I = ((200 - 100) / (250 - 101)) * (112.0 - 101) + 100 = 107.3826`
- Rounded sub-index: **`107`**
- Backend `app.aqi.pollutant_sub_index("pm10", 111.9524)` returned: **`107`** (`exceeds_scale=False`)
- Match: **YES**

## `no2` — sensor `12235728` (µg/m³, 24h window)

- **Valid hours counted:** `21` (required: ≥ `16`)
- **Window:** `2026-12-19T06:02:47.959725+00:00` to `2026-12-20T06:02:47.959725+00:00`

| # | Period End (UTC) | Value (`µg/m³`) |
| ---: | --- | ---: |
| 1 | `2026-12-19T06:30:00+00:00` | 9.49 |
| 2 | `2026-12-19T07:30:00+00:00` | 9.44 |
| 3 | `2026-12-19T08:30:00+00:00` | 8.50 |
| 4 | `2026-12-19T09:30:00+00:00` | 8.19 |
| 5 | `2026-12-19T10:30:00+00:00` | 8.13 |
| 6 | `2026-12-19T11:30:00+00:00` | 8.28 |
| 7 | `2026-12-19T12:30:00+00:00` | 8.19 |
| 8 | `2026-12-19T13:30:00+00:00` | 8.26 |
| 9 | `2026-12-19T14:30:00+00:00` | 8.06 |
| 10 | `2026-12-19T15:30:00+00:00` | 8.29 |
| 11 | `2026-12-19T16:30:00+00:00` | 11.80 |
| 12 | `2026-12-19T17:30:00+00:00` | 12.30 |
| 13 | `2026-12-19T18:30:00+00:00` | 12.40 |
| 14 | `2026-12-19T19:30:00+00:00` | 12.10 |
| 15 | `2026-12-19T20:30:00+00:00` | 12.40 |
| 16 | `2026-12-19T21:30:00+00:00` | 12.40 |
| 17 | `2026-12-19T22:30:00+00:00` | 12.30 |
| 18 | `2026-12-19T23:30:00+00:00` | 12.30 |
| 19 | `2026-12-20T00:30:00+00:00` | 12.50 |
| 20 | `2026-12-20T01:30:00+00:00` | 12.50 |
| 21 | `2026-12-20T02:30:00+00:00` | 10.90 |

### Hand Calculation
- Sum of 21 valid hourly values: `218.7300` µg/m³
- 24h mean: `218.7300 / 21 = 10.4157` µg/m³
- Rounded half-up to `0` decimal(s) (prototype assumption): **`10.0`** µg/m³
- Matching CPCB band (Table 3.11): **Good** (`B_LO=0`, `B_HI=40`, `I_LO=0`, `I_HI=50`)
- Section 3.5 adjustment (`I_LO' = I_LO - 1` if `I_LO > 50`): `I_LO' = 0`
- Formula: `I = ((50 - 0) / (40 - 0)) * (10.0 - 0) + 0 = 12.5000`
- Rounded sub-index: **`12`**
- Backend `app.aqi.pollutant_sub_index("no2", 10.4157)` returned: **`12`** (`exceeds_scale=False`)
- Match: **YES**

---

## Station AQI Summary

| Pollutant | Sub-Index |
| --- | ---: |
| `pm25` | `76` |
| `pm10` | `107` |
| `no2` | `12` |

- **Overall station AQI (`max`):** **`107`** (Moderate)
- **Dominant pollutant:** **`pm10`**
- **Label (`cpcb_method` gate):** **`cpcb_method`** (3 valid pollutants: `no2`, `pm10`, `pm25`; ≥1 PM; all meet `≥16/24` valid hours)
