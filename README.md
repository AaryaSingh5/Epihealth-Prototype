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
- **Station value:** per-pollutant sub-indices for each valid pollutant at that station (`aqi` is `null` per station, `aqi_label: "sub_indices_only"`).
- **City value:** per-pollutant median of station sub-indices across reporting stations; overall AQI is the maximum city sub-index when the city-level gate passes.
- **Dominant pollutant:** at each station, the pollutant with the highest sub-index; at the city level, the pollutant with the highest city sub-index.
- **Label:** `cpcb_method` when at least three pollutants are valid across the city, at least one is PM2.5 or PM10, and each meets its validity rule. Otherwise `overall_not_calculable` (`aqi` is `null`, and `sub_indices` lists only the present valid pollutants).
- **Pb:** CPCB treats it as manual-only, so it is not used in real-time results. No Pb stations were reported for Ahmedabad.
- **CO units:** CO reported in µg/m³ is converted to mg/m³ by dividing by 1000. Sensors reporting ppb or ppm are skipped and logged, because the reference condition for that conversion is not confirmed.

## Stations
All PM stations in range (within 25 km, up to `DEFAULT_HOURLY_MAX_STATIONS = 14`) are used, subject to the valid-hour rules. Nearby stations such as Sector-10, Gandhinagar, can contribute.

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
- Labels. Results show `cpcb_method` only when at least three pollutants are valid and one is PM2.5 or PM10. Otherwise, with fewer than three, the app shows `overall_not_calculable` with the individual sub-indices, without an overall AQI number.
- Per-station detail. Each station's name, per-pollutant sub-indices, dominant pollutant, and time of its newest valid reading, with the newest and oldest times for the whole city.
- Controlled data fetching. Hourly data is fetched for up to 14 PM stations in batches of 6 (`1.0 s` pause) under a `40 req/min` request budget, with 15-minute per-sensor caching. The live check in `docs/verification/rate_check.md` made 80 OpenAQ calls and 0 rate-limited `429` responses.
- AMC heat colours. White, yellow, orange and red from the Ahmedabad Heat Action Plan 2018, applied to the forecast daily maximum.
- Configuration for each city. Stations, coordinates and heat plans sit in config/.
- Android screen with a one-time GPS fix. Shows the zone status, a plain-language meaning, the air and heat details, and advice.

## Known Limitations
- **Weighting:** all stations count equally, including non-regulatory sensors. IIMA Ventures, for example, reports PM2.5 only.
- **Cold-start latency:** pacing up to 14 stations (`79` sensors) at `40 req/min` took `122.055 s` on a cold request (`0.006 s` warm from cache).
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
- **Freshness.** A station's pollutant is used only if it has enough valid hours in the window: 16 of the last 24 hours for the 24-hour pollutants, and 6 of the last 8 hours for O₃ and CO. There is no separate time cutoff, so a station that has stopped reporting drops out once its valid hours run out. The response shows the newest and oldest valid reading times for transparency.
- **14 PM stations in range (`total_locations_checked` / `pm_stations_available`).** OpenAQ returned 14 locations with PM data within 25 km of the requested point.
- **14 stations fetched (`stations_found`).** All 14 PM stations in range were queried (`DEFAULT_HOURLY_MAX_STATIONS = 14`), making 80 OpenAQ calls (`0` `429`s) under the `40 req/min` request budget.
- **10 stations used (`stations_used`).** Stations that contributed at least one pollutant meeting its valid-hour rule (including single-pollutant stations like IIMA Ventures).

## Sample live check (`docs/verification/rate_check.md`)
Verified against `GET /zone-status?lat=23.0225&lon=72.5714` at `2026-12-22T06:13:33.067527+00:00` (cold) and `2026-12-22T06:15:35.099637+00:00` (warm):

```json
{
  "cold": {
    "status_code": 200,
    "wall_clock_s": 122.055,
    "cache": { "air": false, "weather": false },
    "aqi": 121,
    "aqi_label": "cpcb_method",
    "stations_found": 14,
    "stations_used": 10,
    "sensors_queried": 79,
    "sensors_cached": 0,
    "sensors_failed": 0,
    "http_calls": 80,
    "rate_limited_429": 0,
    "budget_per_minute": 40,
    "errors": [],
    "generated_at": "2026-12-22T06:13:33.067527+00:00"
  },
  "warm": {
    "status_code": 200,
    "wall_clock_s": 0.006,
    "cache": { "air": true, "weather": true },
    "aqi": 121,
    "aqi_label": "cpcb_method",
    "http_calls": 80,
    "rate_limited_429": 0,
    "errors": [],
    "generated_at": "2026-12-22T06:15:35.099637+00:00"
  }
}
```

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
