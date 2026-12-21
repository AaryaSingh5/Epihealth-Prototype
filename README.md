# EpiHealth Prototype(Ahmedabad)

A FastAPI backend and a Kotlin Android screen. The app gets the phone's GPS location, sends it to the backend, and shows a zone safety status with advice.

## What it does
- Takes a latitude and longitude, defaulting to Ahmedabad.
- Pulls PM2.5 and PM10 readings from up to 10 OpenAQ stations within 25 km.
- Gets temperature, humidity, UV and the forecast daily maximum from Open-Meteo.
- Returns an AQI, a heat colour, a zone status (`Safe`, `Caution`, or `Avoid outdoor exposure`) and advice.

## AQI method
The backend on branch `all-pollutants` computes CPCB sub-indices across up to all eight pollutants (`pm10`, `pm25`, `no2`, `o3`, `co`, `so2`, `nh3`, `pb`) using hourly data from OpenAQ v3 (`/v3/sensors/{id}/hours`, cached per sensor for 15 minutes):
- **Freshness & averaging periods:** Freshness is defined solely by the CPCB valid-hour rules (no separate 2-hour cutoff): `24h` mean for `pm25`, `pm10`, `no2`, `so2`, `nh3`, and `pb` requiring ≥16 valid hours over a 24-hour window (CPCB report Section 3.7); `8h` mean for `o3` and `co` requiring ≥6 valid hours over an 8-hour window (**prototype assumption**, not in the 2014 CPCB PDF). For `o3`, if the 8h mean exceeds `208 µg/m³`, the latest 1h value is used (Table 3.11 footnote).
- **Sub-index formula:** Uses CPCB report Section 3.5 (`I_LO' = I_LO - 1` when `I_LO > 50`, integer `B_LO`). Note: the CPCB *About National AQI* sheet example omits the `-1` adjustment, differing by 1 point (PM2.5 at 31/45/60 gives `50`/`74`/`100` under the report rule vs. `51`/`75`/`100` on the About sheet).
- **Rounding assumption:** Concentrations are rounded half-up to table precision (`0` decimals for PM10, PM2.5, NO2, SO2, O3, NH3; `1` decimal for CO and Pb) before band lookup (**prototype assumption**).
- **`cpcb_method` vs. `indicative`:** Labelled `"cpcb_method"` only when ≥3 valid pollutants are present, ≥1 is PM2.5 or PM10, and each meets its valid-hour rule; otherwise `"indicative"`.
- **Aggregation method:** **Per-station AQI first, then median across stations** (NOT per-pollutant median across stations). Each station's AQI is the max sub-index across its valid pollutants, and the zone AQI is the median of those station AQIs. Non-realtime pollutants (`pb`, where `realtime_available: false`) are skipped in real-time aggregation.
- **OpenAQ rate-limit cap:** Hourly fetching caps at `8` stations (`DEFAULT_HOURLY_MAX_STATIONS = 8`, concurrency `6`) so a cold run makes at most `49` HTTP calls (`1 /locations` + up to `48 /sensors/{id}/hours`), staying under OpenAQ v3's 60 req/min limit observed during live testing. Empty `200` sensor responses are also cached for 15 minutes to avoid retry bursts.
- **Units:** `co` in OpenAQ `µg/m³` is scaled by `÷ 1000` to `mg/m³`. Sensors reporting `ppb` or `ppm` are skipped and logged because the CPCB reference temperature/pressure is not confirmed in the 2014 report.

## Heat thresholds
Heat colours follow the Ahmedabad Heat Action Plan 2018 (AMC), section IV.A, "Color Signals for Heat Alert" (printed p.2):

| Colour | Temperature (°C) | Meaning |
| --- | --- | --- |
| White | ≤41.0 | No alert |
| Yellow | 41.1–43.0 | Hot day advisory |
| Orange | 43.1–44.9 | Heat alert day |
| Red | ≥45.0 | Extreme heat alert day |

The prototype applies these to the Open-Meteo forecast daily maximum. The AMC uses the IMD forecast, which this prototype does not access. Values between printed ranges go to the higher colour. The IMD heat wave declaration is not implemented.


## Limitations

### AQI
- The AQI is PM-based. It uses CPCB PM2.5 and PM10 breakpoints, not the full CPCB National AQI, which needs at least three pollutants and at least 16 hours of data per sub-index.
- The latest hourly reading is used, not 24-hour averages, so values are indicative.
- Stations are selected within a 25 km radius of the requested point, not within city limits. Nearby stations such as Gandhinagar can contribute.
- All stations are weighted equally, including regulatory and non-regulatory sensors.

### Heat
- Heat colour uses Open-Meteo's forecast daily maximum, not the IMD forecast the AMC uses. It covers the whole day, even late at night.

### Backend
- The cache is in memory, resets on restart, and is not shared across workers.

## Scaling
Air quality and weather come from global APIs, and cities are added in `config/cities.yaml`. Heat thresholds are configured per city in `config/thresholds.yaml`; in this prototype, custom coordinates fall back to the default city's heat profile (a 50 km distance check is not yet implemented). AQI uses CPCB breakpoints only; other countries would need their own scale.

## Verification
PM breakpoints and AQI bands were checked against the CPCB National AQI report (2014) on 20 December 2026. 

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
5. Run the app and tap **Check my zone**.

The Android app is tested on an emulator only.

![EpiHealth Android app on emulator](docs/screenshots/android_emulator.png)

## Sample response (Ahmedabad)
Captured from `GET /zone-status?lat=23.0225&lon=72.5714` on `2026-12-20`:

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
    "aqi": 102,
    "category": "Moderate",
    "dominant_pollutant": "pm10",
    "aqi_label": "cpcb_method",
    "pollutants_used": ["co", "no2", "o3", "pm10", "pm25", "so2"],
    "exceeds_scale": false,
    "stations_used": 6,
    "station_aqi_range": [69, 158],
    "data_timestamp": "2026-12-20T09:30:00+00:00",
    "newest_valid_reading_utc": "2026-12-20T09:30:00+00:00",
    "oldest_valid_reading_utc": "2026-12-20T08:30:00+00:00",
    "low_confidence": false,
    "stations": [
      {
        "station_id": 5057509,
        "station_name": "IIMA Ventures",
        "aqi": 69,
        "dominant": "pm25",
        "aqi_label": "indicative",
        "pollutants_used": ["pm25"],
        "exceeds_scale": false,
        "timestamp": "2026-12-20T09:30:00+00:00"
      },
      {
        "station_id": 5631,
        "station_name": "Maninagar, Ahmedabad - GPCB",
        "aqi": 99,
        "dominant": "pm10",
        "aqi_label": "cpcb_method",
        "pollutants_used": ["co", "o3", "pm10", "pm25", "so2"],
        "exceeds_scale": false,
        "timestamp": "2026-12-20T08:30:00+00:00"
      },
      {
        "station_id": 6942,
        "station_name": "Phase-4 GIDC, Vatva - GPCB",
        "aqi": 100,
        "dominant": "pm10",
        "aqi_label": "cpcb_method",
        "pollutants_used": ["co", "no2", "o3", "pm10", "pm25", "so2"],
        "exceeds_scale": false,
        "timestamp": "2026-12-20T08:30:00+00:00"
      },
      {
        "station_id": 6937,
        "station_name": "Sector-10, Gandhinagar - GPCB",
        "aqi": 103,
        "dominant": "pm10",
        "aqi_label": "cpcb_method",
        "pollutants_used": ["co", "no2", "o3", "pm10", "pm25", "so2"],
        "exceeds_scale": false,
        "timestamp": "2026-12-20T08:30:00+00:00"
      },
      {
        "station_id": 301387,
        "station_name": "Raikhad, Ahmedabad - IITM",
        "aqi": 105,
        "dominant": "pm10",
        "aqi_label": "cpcb_method",
        "pollutants_used": ["co", "no2", "o3", "pm10", "pm25", "so2"],
        "exceeds_scale": false,
        "timestamp": "2026-12-20T08:30:00+00:00"
      },
      {
        "station_id": 227534,
        "station_name": "Gyaspur, Ahmedabad - IITM",
        "aqi": 158,
        "dominant": "pm10",
        "aqi_label": "cpcb_method",
        "pollutants_used": ["co", "no2", "o3", "pm10", "pm25", "so2"],
        "exceeds_scale": false,
        "timestamp": "2026-12-20T08:30:00+00:00"
      }
    ],
    "stations_found": 8,
    "stations_failed": 0,
    "sensors_queried": 43,
    "sensors_failed": 0,
    "sensors_cached": 0,
    "http_calls": 44,
    "rate_limited_429": 0,
    "skipped_units": [],
    "radius_m": 25000,
    "total_locations_checked": 14,
    "pm_stations_available": 14
  },
  "weather": {
    "time": "2026-12-20T15:45",
    "temp_c": 29.3,
    "apparent_temp_c": 27.9,
    "humidity_pct": 23,
    "uv_index": 1.85,
    "today_max_c": 29.3,
    "today_uv_max": 4.75,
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
  "cache": { "air": true, "weather": true },
  "errors": [],
  "generated_at": "2026-12-20T10:15:33.468279+00:00",
  "data_sources": ["OpenAQ v3", "Open-Meteo"]
}
```

## Data sources
- OpenAQ v3: PM2.5 and PM10 station readings
- Open-Meteo: temperature, humidity, UV, forecast daily maximum

## Sources
- CPCB National AQI report (2014), Tables 3.1, 3.2, 3.5, 3.6
- CPCB "About National AQI" sheet
- AMC Air Information & Response Plan (May 2017)
- AMC Heat Action Plan 2018 (Easy Read version)
- NCDC Epi-Dis-PHERE, Vol. 01 Issue 02 (Aug 2026), p.130, context only

## Advice
Recommendations are fixed rules based on the live AQI category and heat level. They do not use individual factors such as age or health conditions.

## Alerts
No live AMC or IMD alert feed is integrated. The AMC AIR Plan (2017) issues alerts from forecast AQI. This prototype uses current AQI and issues no alerts.

## Licence and use
This is a proof of concept, not medical advice and not an official alert. Do not use it to make health decisions.
