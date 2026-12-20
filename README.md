# EpiHealth Prototype(Ahmedabad)

A FastAPI backend and a Kotlin Android screen. The app gets the phone's GPS location, sends it to the backend, and shows a zone safety status with advice.

## What it does
- Takes a latitude and longitude, defaulting to Ahmedabad.
- Pulls PM2.5 and PM10 readings from up to 10 OpenAQ stations within 25 km.
- Gets temperature, humidity, UV and the forecast daily maximum from Open-Meteo.
- Returns an AQI, a heat colour, a zone status (`Safe`, `Caution`, or `Avoid outdoor exposure`) and advice.

## AQI method
The AQI is a PM-based index. It applies the CPCB PM2.5 and PM10 breakpoints to the latest hourly OpenAQ readings from up to 10 stations within 25 km. CPCB defines these breakpoints for 24-hour averages (report Table 3.1), so the prototype's values are indicative, not official 24-hour AQI. The city value is the median of up to 10 PM2.5/PM10 stations within 25 km of the requested point, chosen by most recent update. Readings older than 2 hours are dropped. The full CPCB National AQI also needs at least three pollutants, one of them PM2.5 or PM10, and at least 16 hours of data per sub-index. This prototype uses two pollutants and one hour.

## Heat thresholds
Heat colours follow the Ahmedabad Heat Action Plan 2018 (AMC), section IV.A, "Color Signals for Heat Alert" (printed p.2):

| Colour | Temperature (°C) | Meaning |
| --- | --- | --- |
| White | ≤41.0 | No alert |
| Yellow | 41.1–43.0 | Hot day advisory |
| Orange | 43.1–44.9 | Heat alert day |
| Red | ≥45.0 | Extreme heat alert day |

The prototype applies these to the Open-Meteo forecast daily maximum. The AMC uses the IMD forecast, which this prototype does not access. Values between printed ranges go to the higher colour. The IMD heat wave declaration is not implemented.

## Advice
Recommendations are fixed rules based on the live AQI category and heat level. They do not use individual factors such as age or health conditions.

## Alerts
No live AMC or IMD alert feed is integrated. The AMC AIR Plan (2017) issues alerts from forecast AQI. This prototype uses current AQI and issues no alerts.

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

## Sample response (Ahmedabad)
Values captured from live OpenAQ v3 and Open-Meteo responses on `2026-12-19` (`GET /zone-status?lat=23.0225&lon=72.5714`), with `status.heat_alert_level` and `status.heat_alert_source` updated for the AMC HAP 2018 config:

```json
{
  "city": "custom",
  "lat": 23.0225,
  "lon": 72.5714,
  "aqi_scale": "cpcb",
  "air": {
    "aqi": 156,
    "category": "Moderate",
    "dominant_pollutant": "pm10",
    "stations_used": 10,
    "station_aqi_range": [70, 213],
    "data_timestamp": "2026-12-19T17:00:00+00:00",
    "low_confidence": false
  },
  "weather": {
    "temp_c": 21.8,
    "today_max_c": 28.9,
    "humidity_pct": 34,
    "uv_index": 0.0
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
  }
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

## Licence and use
This is a proof of concept, not medical advice and not an official alert. Do not use it to make health decisions.
