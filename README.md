# EpiHealth Prototype (Ahmedabad)

A FastAPI backend and a Kotlin Android screen. The app takes a one-time GPS fix on request, sends it to the backend, and shows a zone status with advice.

## What it does
- Takes a latitude and longitude, defaulting to Ahmedabad.
- Pulls PM2.5, PM10, NO₂, SO₂, O₃ and CO readings from OpenAQ stations within 25 km.
- Gets temperature, humidity, UV and today's forecast maximum from Open-Meteo.
- Returns an AQI, a heat colour, a zone status (`Safe`, `Caution`, `Avoid outdoor exposure`) and advice.

## AQI method
- **Data:** hourly values from OpenAQ v3 (`/v3/sensors/{id}/hours`), cached per sensor for 15 minutes.
- **Averaging:** 24-hour mean for PM2.5, PM10, NO₂, SO₂, NH₃ and Pb. 8-hour mean for O₃ and CO.
- **Validity:** 16 valid hours in 24 for the 24-hour pollutants (CPCB report, PDF p.46). For O₃ and CO, 6 valid hours in 8 is our assumption, since the report gives no minimum for 8-hour means.
- **O₃ above 208 µg/m³:** if the 8-hour mean is above 208, the latest 1-hour value is used (Table 3.11 footnote).
- **Sub-index:** CPCB linear formula (report Section 3.5). The lower bound is reduced by 1 when it is above 50. The CPCB About sheet example omits this step and differs by one point: PM2.5 at 31, 45 and 60 gives 50, 74 and 100 here, against 51, 75 and 100 on the sheet.
- **Rounding:** concentrations are rounded to table precision before lookup (whole numbers, or one decimal for CO and Pb). This is our assumption.
- **Station value:** the highest sub-index among the pollutants available at that station.
- **City value:** the median of the station values.
- **Dominant pollutant:** at each station, the pollutant with the highest sub-index; at the city level, the most frequent dominant pollutant across stations.
- **Label:** `cpcb_method` when at least three pollutants are valid, at least one is PM2.5 or PM10, and each meets its validity rule. Otherwise `indicative`.
- **Pb:** CPCB treats it as manual-only, so it is not used in real-time results. No Pb stations were reported for Ahmedabad.
- **CO units:** CO reported in µg/m³ is converted to mg/m³ by dividing by 1000. Sensors reporting ppb or ppm are skipped and logged, because the reference condition for that conversion is not confirmed.

## Stations
Stations are selected within 25 km of the requested point. The sample run found 14 PM stations and fetched hourly data for 8 of them. The cap of 8 is a call-budget choice to limit OpenAQ requests, not a CPCB requirement. Nearby stations such as Sector-10, Gandhinagar, can contribute.

## Heat thresholds
Heat colours follow the Ahmedabad Heat Action Plan 2018 (AMC), section IV.A, "Color Signals for Heat Alert" (printed p.2):

| Colour | Temperature (°C) | Meaning |
| --- | --- | --- |
| White | ≤41.0 | No alert |
| Yellow | 41.1–43.0 | Hot day advisory |
| Orange | 43.1–44.9 | Heat alert day |
| Red | ≥45.0 | Extreme heat alert day |

The prototype applies these to the Open-Meteo forecast daily maximum. Values between printed ranges go to the higher colour.

## Implementation

- CPCB method across eight pollutants. Sub-indices for PM2.5, PM10, NO₂, SO₂, O₃, CO, NH₃ and Pb, using CPCB breakpoints from Table 3.11 and the Section 3.5 formula, with the −1 adjustment.
- Validity rules from the CPCB report. 16 valid hours in 24 for the 24-hour pollutants (PDF p.46). For O₃ and CO, 6 valid hours in 8 is our assumption, labelled as such. O₃ switches to its 1-hour value above 208 µg/m³.
- Honest labels. Results show cpcb_method only when at least three pollutants are valid and one is PM2.5 or PM10. Otherwise they show indicative.
- Per-station detail. Each station's name, AQI, dominant pollutant and time of its newest valid reading, with the newest and oldest times for the whole city.
- Controlled data fetching. Hourly data is fetched for up to 8 stations, with 15-minute per-sensor caching. - The live run made 44 OpenAQ calls and no rate-limited responses.
- AMC heat colours. White, yellow, orange and red from the Ahmedabad Heat Action Plan 2018, applied to the forecast daily maximum.
- Configuration for each city. Stations, coordinates and heat plans sit in config/.
- Android screen with a one-time GPS fix. Shows the zone status, a plain-language meaning, the air and heat details, and advice.

## Known Limitations
- **Weighting:** all stations count equally, including non-regulatory sensors. IIMA Ventures, for example, reports PM2.5 only.
- **Station cap:** 8 stations are used for hourly data. This limits OpenAQ calls and has not been tested against using all 14.
- **Heat source:** Open-Meteo's forecast, not the IMD forecast the AMC uses. The forecast covers the whole day, including late at night.
- **City selection:** only Ahmedabad is configured. The heat plan is selected by a default city setting, not by distance.
- **Cache:** in memory, reset on restart.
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
5. Run the app and tap **Check my zone**.

## App demo
![EpiHealth Android app demo](docs/screenshots/android_emulator.png)

## Stations
The response reports three station counts. They are different steps in the same process:
- Freshness. A station is used only if it has enough valid hours in the window: 16 of the last 24 hours for the 24-hour pollutants, and 6 of the last 8 hours for O₃ and CO. There is no separate time cutoff, so a station that has stopped reporting drops out once its valid hours run out. The response shows the newest and oldest valid reading times for transparency.
- 14 locations checked (total_locations_checked). OpenAQ returned 14 locations with PM data within 25 km of the requested point.
- 8 stations fetched (stations_found). The backend requested hourly data for up to 8 of those 14 locations. The cap limits the number of OpenAQ calls (44 in the sample run) and is a design choice, not a CPCB requirement.
- (In Demo) 7 stations used (stations_used in the air block). Of the 8, one station (IIMA Ventures) reports PM2.5 only. It fails the CPCB gate on its own, so it is listed with its sub-index but excluded from the city value. The other 7 pass the gate and form the median.

So the city AQI is the median of 7 station values, and the Android screen shows that number.

## Sample response (air block, one run)
Captured from `GET /zone-status?lat=23.0225&lon=72.5714` on 20 December 2026. Abbreviated to the air block.

```json
{
  "city": "custom",
  "lat": 23.0225,
  "lon": 72.5714,
  "aqi_scale": "cpcb",
  "aqi_label": "cpcb_method",
  "pollutants_used": [
    "co",
    "no2",
    "o3",
    "pm10",
    "pm25",
    "so2"
  ],
  "dominant_pollutant": "pm10",
  "exceeds_scale": false,
  "air": {
    "pollutants_used": [
      "co",
      "no2",
      "o3",
      "pm10",
      "pm25",
      "so2"
    ],
    "exceeds_scale": false,
    "sub_indices": {
      "co": 38,
      "no2": 47,
      "o3": 10,
      "pm10": 128,
      "pm25": 124,
      "so2": 19
    },
    "stations_total": 8,
    "stations_gated": 7,
    "data_timestamp": "2026-12-21T06:30:00+00:00",
    "newest_valid_reading_utc": "2026-12-21T06:30:00+00:00",
    "oldest_valid_reading_utc": "2026-12-21T05:30:00+00:00",
    "stations": [
      {
        "station_id": 5057509,
        "station_name": "IIMA Ventures",
        "aqi": null,
        "dominant": "pm25",
        "aqi_label": "overall_not_calculable",
        "pollutants_used": [
          "pm25"
        ],
        "exceeds_scale": false,
        "sub_indices": {
          "pm25": 131
        },
        "timestamp": "2026-12-21T06:30:00+00:00"
      },
      {
        "station_id": 6937,
        "station_name": "Sector-10, Gandhinagar - GPCB",
        "aqi": 152,
        "dominant": "pm25",
        "aqi_label": "cpcb_method",
        "pollutants_used": [
          "no2",
          "pm10",
          "pm25",
          "so2"
        ],
        "exceeds_scale": false,
        "sub_indices": {
          "no2": 12,
          "pm10": 138,
          "pm25": 152,
          "so2": 9
        },
        "timestamp": "2026-12-21T05:30:00+00:00"
      },
      {
        "station_id": 6942,
        "station_name": "Phase-4 GIDC, Vatva - GPCB",
        "aqi": 114,
        "dominant": "pm10",
        "aqi_label": "cpcb_method",
        "pollutants_used": [
          "co",
          "no2",
          "o3",
          "pm10",
          "pm25",
          "so2"
        ],
        "exceeds_scale": false,
        "sub_indices": {
          "co": 30,
          "no2": 26,
          "o3": 14,
          "pm10": 114,
          "pm25": 93,
          "so2": 35
        },
        "timestamp": "2026-12-21T05:30:00+00:00"
      },
      {
        "station_id": 228300,
        "station_name": "SAC ISRO Satellite, Ahmedabad - IITM",
        "aqi": 123,
        "dominant": "pm10",
        "aqi_label": "cpcb_method",
        "pollutants_used": [
          "co",
          "no2",
          "o3",
          "pm10",
          "pm25",
          "so2"
        ],
        "exceeds_scale": false,
        "sub_indices": {
          "co": 40,
          "no2": 58,
          "o3": 11,
          "pm10": 123,
          "pm25": 86,
          "so2": 12
        },
        "timestamp": "2026-12-21T05:30:00+00:00"
      },
      {
        "station_id": 228303,
        "station_name": "SAC ISRO Bopal, Ahmedabad - IITM",
        "aqi": 127,
        "dominant": "pm10",
        "aqi_label": "cpcb_method",
        "pollutants_used": [
          "co",
          "no2",
          "o3",
          "pm10",
          "pm25",
          "so2"
        ],
        "exceeds_scale": false,
        "sub_indices": {
          "co": 50,
          "no2": 36,
          "o3": 7,
          "pm10": 127,
          "pm25": 117,
          "so2": 25
        },
        "timestamp": "2026-12-21T05:30:00+00:00"
      },
      {
        "station_id": 301387,
        "station_name": "Raikhad, Ahmedabad - IITM",
        "aqi": 137,
        "dominant": "pm10",
        "aqi_label": "cpcb_method",
        "pollutants_used": [
          "co",
          "no2",
          "o3",
          "pm10",
          "pm25",
          "so2"
        ],
        "exceeds_scale": false,
        "sub_indices": {
          "co": 61,
          "no2": 87,
          "o3": 4,
          "pm10": 137,
          "pm25": 134,
          "so2": 19
        },
        "timestamp": "2026-12-21T05:30:00+00:00"
      },
      {
        "station_id": 5631,
        "station_name": "Maninagar, Ahmedabad - GPCB",
        "aqi": 138,
        "dominant": "pm25",
        "aqi_label": "cpcb_method",
        "pollutants_used": [
          "co",
          "o3",
          "pm10",
          "pm25",
          "so2"
        ],
        "exceeds_scale": false,
        "sub_indices": {
          "co": 20,
          "o3": 13,
          "pm10": 128,
          "pm25": 138,
          "so2": 38
        },
        "timestamp": "2026-12-21T05:30:00+00:00"
      },
      {
        "station_id": 3409336,
        "station_name": "GIFT City, Gandhinagar - IITM",
        "aqi": 130,
        "dominant": "pm10",
        "aqi_label": "cpcb_method",
        "pollutants_used": [
          "co",
          "no2",
          "o3",
          "pm10",
          "pm25",
          "so2"
        ],
        "exceeds_scale": false,
        "sub_indices": {
          "co": 35,
          "no2": 68,
          "o3": 9,
          "pm10": 130,
          "pm25": 110,
          "so2": 14
        },
        "timestamp": "2026-12-21T05:30:00+00:00"
      }
    ],
    "aqi": 130,
    "category": "Moderate",
    "dominant_pollutant": "pm10",
    "aqi_label": "cpcb_method",
    "stations_used": 7,
    "station_aqi_range": [114, 152],
    "low_confidence": false,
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
    "time": "2026-12-21T13:00",
    "temp_c": 27.6,
    "apparent_temp_c": 27,
    "humidity_pct": 27,
    "uv_index": 5.05,
    "today_max_c": 29,
    "today_uv_max": 5,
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
  "cache": {
    "air": true,
    "weather": true
  },
  "errors": [],
  "generated_at": "2026-12-21T07:39:34.033345+00:00",
  "data_sources": [
    "OpenAQ v3",
    "Open-Meteo"
  ]
}
```

The city value is the median of the six station values, 102.

## Data sources
- OpenAQ v3: PM2.5, PM10, NO₂, SO₂, O₃ and CO station readings
- Open-Meteo: temperature, humidity, UV, forecast daily maximum

## Sources
- CPCB National AQI report (2014): Tables 3.1, 3.2, 3.5, 3.6, 3.10, 3.11; Section 3.5; PDF p.46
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
