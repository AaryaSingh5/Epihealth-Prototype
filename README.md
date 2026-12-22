# EpiHealth Prototype (Ahmedabad)

A FastAPI backend and a Kotlin Android screen. The app takes a one-time GPS fix on request, sends it to the backend, and shows a zone status with advice.

## What it does
- Takes a latitude and longitude, defaulting to Ahmedabad.
- Pulls PM2.5, PM10, NO₂, SO₂, O₃ and CO readings from OpenAQ monitoring stations within 25 km.
- Gets temperature, humidity, UV and today's forecast maximum from Open-Meteo.
- Returns an air-quality result, a heat colour, a zone status (Safe, Caution, Avoid outdoor exposure) and advice.

## AQI method
- **Data:** hourly values from OpenAQ v3 (`/v3/sensors/{id}/hours`), cached per sensor for 15 minutes.
- **Averaging:** 24-hour mean for PM2.5, PM10, NO₂, SO₂, NH₃ and Pb. 8-hour mean for O₃ and CO.
- **Validity and freshness:** a station's pollutant is used only if it has enough valid hours in the window: 16 of the last 24 for the 24-hour pollutants (CPCB report, PDF p.46), and 6 of the last 8 for O₃ and CO (our assumption, since the report gives no minimum for 8-hour means). There is no separate time cutoff. A station that stops reporting drops out once its valid hours run out.
- **O₃ above 208 µg/m³:** if the 8-hour mean is above 208, the latest 1-hour value is used (Table 3.11 footnote).
- **Sub-index:** CPCB linear formula (report Section 3.5), with the lower bound reduced by 1 when it is above 50. The CPCB About sheet omits this step and differs by one point: PM2.5 at 31, 45 and 60 gives 50, 74 and 100 here, against 51, 75 and 100 on the sheet.
- **Rounding:** concentrations are rounded half-up to table precision before lookup (whole numbers, or one decimal for CO and Pb). This is our assumption.
- **Station level:** each station gets a sub-index for each valid pollutant. Station entries carry `aqi: null` and `aqi_label: sub_indices_only`, because the overall value is calculated at city level only.
- **City level:**
  1. The city sub-index for each pollutant is the median of the station sub-indices that report it.
  2. The overall AQI is the maximum city sub-index, but only if the combined pollutant set passes the gate.
- **Gate:** the overall AQI is calculated only with at least three pollutants, one of them PM2.5 or PM10 (CPCB report, foreword and Section 3.7).
- **Dominant pollutant:** at each station, the pollutant with the highest sub-index; at city level, the pollutant with the highest city sub-index.
- **CO units:** CO reported in µg/m³ is converted to mg/m³ by dividing by 1000. Sensors reporting ppb or ppm are skipped and logged, because the reference condition for that conversion is not confirmed.
- **Pb:** CPCB treats it as manual-only, so it is not used in real-time results. No Pb stations were reported for Ahmedabad.

## Results and what the app shows

| Case | `aqi_label` | API `aqi` | App headline | App body |
|---|---|---|---|---|
| Gate passed (three or more pollutants, one of them PM2.5 or PM10) | `cpcb_method` | Number, with `category` | Zone status (Safe, Caution or Avoid outdoor exposure) | "AQI (CPCB method): category (value)", "24-hour averages", station count |
| Gate failed (fewer than three pollutants, or no PM) | `overall_not_calculable` | `null` | Zone status (Safe, Caution or Avoid outdoor exposure) | "Overall AQI: not calculable", then the sub-index for each pollutant |

In both cases the `sub_indices` field lists the city sub-index for each pollutant with valid data. The heat colour, temperature, data time and advice are shown in both cases.

## Station coverage
- All PM stations in range within 25 km are queried, up to the fetch limit set in code (`DEFAULT_HOURLY_MAX_STATIONS`). The current limit covers every PM station in range for this point.
- `stations_found` counts the stations fetched.
- `stations_used` counts the stations that contributed at least one pollutant meeting its valid-hour rule. A station counts if at least one of its pollutants has enough valid hours. The three-pollutant gate applies to the city as a whole, not to each station.
- A station with a single pollutant, such as IIMA Ventures, contributes to that pollutant's median only.
- The response reports the newest and oldest valid reading times across the stations used, so the spread is visible.

## Rate limits and batching
- Requests go through a budget of 40 per minute, below the free-tier limit, with a minimum gap between calls.
- Sensor calls run in batches of 6, with a 1-second pause between batches.
- A 429 response is retried up to 3 times, waiting for the `Retry-After` value if one is given, otherwise backing off exponentially, capped at 60 seconds.

## Live check
Captured from `GET /zone-status?lat=23.0225&lon=72.5714`. Timestamps and full output are in `docs/verification/rate_check.md`.

| Run | Wall-clock time | New OpenAQ calls | `rate_limited_429` | Served from |
|---|---|---|---|---|
| Cold | 122.1 s | 80 (one `/locations` plus 79 `/sensors/{id}/hours`) | 0 | Live OpenAQ and Open-Meteo |
| Warm | 0.006 s | 0 | 0 | Air and weather caches from the cold run |

The cold-run time comes from the request budget, not from slow responses. The warm run made no new calls.

## Heat thresholds
Heat colours follow the Ahmedabad Heat Action Plan 2018 (AMC), section IV.A, "Color Signals for Heat Alert" (printed p.2):

| Colour | Temperature (°C) | Meaning |
| --- | --- | --- |
| White | ≤41.0 | No alert |
| Yellow | 41.1–43.0 | Hot day advisory |
| Orange | 43.1–44.9 | Heat alert day |
| Red | ≥45.0 | Extreme heat alert day |

The prototype applies these to the Open-Meteo forecast daily maximum. Values between printed ranges go to the higher colour.

## Known limitations
- **Weighting:** every station counts equally for each pollutant, including non-regulatory sensors. IIMA Ventures, for example, reports PM2.5 only.
- **Cold-start time:** a cold request takes about two minutes because of the request budget. The Android app waits up to 180 seconds for a reply.
- **Heat source:** Open-Meteo's forecast, not the IMD forecast the AMC uses. The forecast covers the whole day, including late at night.
- **Official comparison:** results have not yet been compared with official CPCB or SAFAR readings for the same station and day. Treat them as indicative.
- **Cache:** in memory, reset on restart, and not shared across workers.
- **Android:** tested on an emulator only.

## Scaling
Cities are added in `config/cities.yaml`, and heat plans in `config/thresholds.yaml`. CPCB breakpoints are national. Other countries would need their own AQI scale.

## Verification
Breakpoints for all eight pollutants were checked against Table 3.11 of the CPCB National AQI report (2014), with PM2.5 and PM10 also checked against Tables 3.5 and 3.6. Where the CPCB About sheet differs, the report is used. The About sheet gives Pb Satisfactory as 0.5 to 1.0, while the report gives 0.6 to 1.0.


## Setup

### Backend
```bash
cd epihealth-prototype
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
$env:OPENAQ_API_KEY="your_key"
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Check: http://127.0.0.1:8000/zone-status?lat=23.0225&lon=72.5714

### Tests
```bash
python -m pytest -q
```

### Android
1. Open the `android` folder in Android Studio.
2. Start the backend, then the emulator.
3. Run `adb reverse tcp:8000 tcp:8000` in PowerShell. Repeat after each emulator restart.
4. Set the emulator location to `23.0225, 72.5714` under **Extended controls → Location**.
5. Run the app and tap **Check my zone**. A cold check takes about two minutes.

## App demo
![EpiHealth Android app demo](docs/screenshots/android_emulator.png)

## Sample response (Ahmedabad)
Captured from `GET /zone-status?lat=23.0225&lon=72.5714` on `2026-12-22T06:41:24.833808+00:00`:

```json
{
  "city": "ahmedabad",
  "lat": 23.0225,
  "lon": 72.5714,
  "aqi_scale": "cpcb",
  "aqi_label": "cpcb_method",
  "pollutants_used": ["co", "no2", "o3", "pm10", "pm25", "so2"],
  "dominant_pollutant": "pm10",
  "exceeds_scale": false,
  "air": {
    "sub_indices": {
      "co": 40,
      "no2": 59,
      "o3": 12,
      "pm10": 121,
      "pm25": 98,
      "so2": 41
    },
    "pollutants_used": ["co", "no2", "o3", "pm10", "pm25", "so2"],
    "exceeds_scale": false,
    "stations_used": 10,
    "stations_total": 10,
    "station_aqi_range": null,
    "data_timestamp": "2026-12-22T05:30:00+00:00",
    "newest_valid_reading_utc": "2026-12-22T05:30:00+00:00",
    "oldest_valid_reading_utc": "2026-12-22T04:30:00+00:00",
    "low_confidence": false,
    "stations": [
      {
        "station_id": 5057509,
        "station_name": "IIMA Ventures",
        "aqi": null,
        "aqi_label": "sub_indices_only",
        "sub_indices": { "pm25": 103 },
        "pollutants_used": ["pm25"],
        "dominant": "pm25",
        "exceeds_scale": false,
        "timestamp": "2026-12-22T05:30:00+00:00"
      },
      {
        "station_id": 5631,
        "station_name": "Maninagar, Ahmedabad - GPCB",
        "aqi": null,
        "aqi_label": "sub_indices_only",
        "sub_indices": { "co": 40, "o3": 18, "pm10": 116, "pm25": 114, "so2": 41 },
        "pollutants_used": ["co", "o3", "pm10", "pm25", "so2"],
        "dominant": "pm10",
        "exceeds_scale": false,
        "timestamp": "2026-12-22T04:30:00+00:00"
      },
      {
        "station_id": 6942,
        "station_name": "Phase-4 GIDC, Vatva - GPCB",
        "aqi": null,
        "aqi_label": "sub_indices_only",
        "sub_indices": { "co": 30, "no2": 26, "o3": 13, "pm10": 120, "pm25": 107, "so2": 56 },
        "pollutants_used": ["co", "no2", "o3", "pm10", "pm25", "so2"],
        "dominant": "pm10",
        "exceeds_scale": false,
        "timestamp": "2026-12-22T04:30:00+00:00"
      },
      {
        "station_id": 227533,
        "station_name": "Rakhial, Ahmedabad - IITM",
        "aqi": null,
        "aqi_label": "sub_indices_only",
        "sub_indices": { "co": 30, "no2": 109, "o3": 12, "pm10": 154, "pm25": 98, "so2": 50 },
        "pollutants_used": ["co", "no2", "o3", "pm10", "pm25", "so2"],
        "dominant": "pm10",
        "exceeds_scale": false,
        "timestamp": "2026-12-22T04:30:00+00:00"
      },
      {
        "station_id": 227534,
        "station_name": "Gyaspur, Ahmedabad - IITM",
        "aqi": null,
        "aqi_label": "sub_indices_only",
        "sub_indices": { "co": 94, "no2": 76, "o3": 8, "pm10": 141, "pm25": 88, "so2": 101 },
        "pollutants_used": ["co", "no2", "o3", "pm10", "pm25", "so2"],
        "dominant": "pm10",
        "exceeds_scale": false,
        "timestamp": "2026-12-22T04:30:00+00:00"
      },
      {
        "station_id": 228300,
        "station_name": "SAC ISRO Satellite, Ahmedabad - IITM",
        "aqi": null,
        "aqi_label": "sub_indices_only",
        "sub_indices": { "co": 20, "o3": 15, "pm10": 131, "pm25": 93, "so2": 11 },
        "pollutants_used": ["co", "o3", "pm10", "pm25", "so2"],
        "dominant": "pm10",
        "exceeds_scale": false,
        "timestamp": "2026-12-22T04:30:00+00:00"
      },
      {
        "station_id": 228303,
        "station_name": "SAC ISRO Bopal, Ahmedabad - IITM",
        "aqi": null,
        "aqi_label": "sub_indices_only",
        "sub_indices": { "co": 45, "no2": 26, "o3": 8, "pm10": 114, "pm25": 93, "so2": 24 },
        "pollutants_used": ["co", "no2", "o3", "pm10", "pm25", "so2"],
        "dominant": "pm10",
        "exceeds_scale": false,
        "timestamp": "2026-12-22T04:30:00+00:00"
      },
      {
        "station_id": 301387,
        "station_name": "Raikhad, Ahmedabad - IITM",
        "aqi": null,
        "aqi_label": "sub_indices_only",
        "sub_indices": { "co": 72, "no2": 85, "o3": 8, "pm10": 121, "pm25": 97, "so2": 22 },
        "pollutants_used": ["co", "no2", "o3", "pm10", "pm25", "so2"],
        "dominant": "pm10",
        "exceeds_scale": false,
        "timestamp": "2026-12-22T04:30:00+00:00"
      },
      {
        "station_id": 3409336,
        "station_name": "GIFT City, Gandhinagar - IITM",
        "aqi": null,
        "aqi_label": "sub_indices_only",
        "sub_indices": { "co": 40, "no2": 50, "o3": 8, "pm10": 140, "pm25": 107, "so2": 8 },
        "pollutants_used": ["co", "no2", "o3", "pm10", "pm25", "so2"],
        "dominant": "pm10",
        "exceeds_scale": false,
        "timestamp": "2026-12-22T04:30:00+00:00"
      },
      {
        "station_id": 227536,
        "station_name": "Chandkheda, Ahmedabad - IITM",
        "aqi": null,
        "aqi_label": "sub_indices_only",
        "sub_indices": { "co": 50, "no2": 59, "o3": 13, "pm10": 121, "pm25": 91, "so2": 46 },
        "pollutants_used": ["co", "no2", "o3", "pm10", "pm25", "so2"],
        "dominant": "pm10",
        "exceeds_scale": false,
        "timestamp": "2026-12-22T04:30:00+00:00"
      }
    ],
    "aqi": 121,
    "category": "Moderate",
    "dominant_pollutant": "pm10",
    "aqi_label": "cpcb_method",
    "stations_found": 14,
    "stations_failed": 0,
    "sensors_queried": 79,
    "sensors_failed": 0,
    "sensors_cached": 42,
    "http_calls": 46,
    "rate_limited_429": 8,
    "budget_per_minute": 40,
    "skipped_units": [],
    "radius_m": 25000,
    "total_locations_checked": 14,
    "pm_stations_available": 14
  },
  "weather": {
    "time": "2026-12-22T12:00",
    "temp_c": 24.6,
    "apparent_temp_c": 24.5,
    "humidity_pct": 43,
    "uv_index": 3.9,
    "today_max_c": 27.5,
    "today_uv_max": 3.9,
    "timezone": "Asia/Kolkata"
  },
  "status": {
    "level": 1,
    "label": "Caution",
    "heat_alert": false,
    "heat_alert_level": "white",
    "heat_alert_source": "Ahmedabad Heat Action Plan 2018, AMC, section IV.A, printed p.2",
    "recommendations": [
      "Sensitive groups (children, older adults, asthma) should limit prolonged outdoor exertion.",
      "Stay well hydrated and include vitamin C-rich fruits (amla, orange, guava) if sensitive to smog."
    ],
    "notes": []
  },
  "cache": { "air": false, "weather": false },
  "errors": [],
  "generated_at": "2026-12-22T06:41:24.833808+00:00",
  "data_sources": ["OpenAQ v3", "Open-Meteo"]
}
```

## Sources
- CPCB National AQI report (2014): Tables 3.1, 3.2, 3.5, 3.6, 3.10, 3.11; Section 3.5; PDF p.46
- CPCB "About National AQI" sheet
- AMC Air Information & Response Plan (May 2017)
- AMC Heat Action Plan 2018 (Easy Read version)
- NCDC Epi-Dis-PHERE, Vol. 01 Issue 02 (Aug 2026), p.130, context only

## Data sources
- OpenAQ v3: PM2.5, PM10, NO₂, SO₂, O₃ and CO station readings
- Open-Meteo: temperature, humidity, UV, forecast daily maximum

## Advice
Recommendations are fixed rules based on the live air category and heat level. They do not use individual factors such as age or health conditions.

## Alerts
No live AMC or IMD alert feed is integrated. The AMC AIR Plan (2017) issues alerts from forecast AQI. This prototype uses current AQI and issues no alerts.

## Licence and use
This is a proof of concept, not medical advice and not an official alert. Do not use it to make health decisions.