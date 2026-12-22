# Android Verification Checklist (Manual)

- [ ] **38. Read timeout:** `HttpURLConnection.readTimeout` is set to `180000` ms (`180_000`).
- [ ] **39. Gate-passed result:** Shows `"AQI (CPCB method): <category> (<value>)"` and `"24-hour averages"`.
- [ ] **40. Gate-failed result:** Shows the headline `"Indicative PM-based assessment"`, the sub-index lines, and no overall AQI number.
- [ ] **41. `aqi_label` wording:** The air line maps `"cpcb_method"` → `"CPCB method, not an official reading"`; any other label → `"label unknown"`.
