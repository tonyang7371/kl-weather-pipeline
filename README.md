# Malaysia weather: KL, Selangor, Johor, Melaka & Penang

Live dashboard: https://kl-weather-dashboard.vercel.app

A small standalone project, modelled on the Singapore NEA weather pipeline, that shows the MET Malaysia forecast for **Kuala Lumpur, Selangor, Putrajaya, Johor, Melaka and Penang**. It uses only the Python standard library.

## Run it

```bash
python kl_weather_pipeline.py
```

This fetches the forecast and warnings, saves a timestamped snapshot to `data/kl_weather.sqlite`, and writes `dashboard.html` (a single self-contained static file; open it in a browser). Options: `--db`, `--dashboard`, `--template` (default `dashboard_template.html`, the page source the pipeline fills with data), and `--offline` (rebuild the dashboard from the newest saved snapshot without calling the API).

## Pipeline steps

1. **Extract:** one request to `GET https://api.data.gov.my/weather/forecast/?limit=5000` (the 7-day forecast for ~440 locations nationwide) and one request to `GET https://api.data.gov.my/weather/warning/`. The dashboard's live refresh uses the same two URLs, so it stays within the public rate limit instead of calling once per state.
2. **Transform:** keep a curated list of 127 location IDs (6 state outlooks, 29 districts, 91 towns, 1 attraction) and attach coordinates, state and an English translation of the forecast.
3. **Load:** one row per location, forecast date and fetch time in SQLite (`locations`, `forecasts`, `warnings`, `runs`). Re-running is safe and keeps history.
4. **Present:** `dashboard.html` embeds the newest snapshot as JSON and renders it in the browser.

## The dashboard

- **Cards / Map** toggle (Leaflet + OpenStreetMap). The choice is remembered in `localStorage`.
- **State chips:** All, KL, Selangor, Putrajaya, Johor, Melaka, Penang. The selection is remembered, works in both Cards and Map views, and the map fits to the selected state (or to peninsular Malaysia when All is selected).
- Search, type filter (towns, districts, attractions) and a "Rain only" filter.
- **Live refresh:** on load the page calls the API from the browser (the same two requests as the pipeline), then again every 30 minutes, and there is a **Refresh now** button. The header shows `Updated HH:MM (MYT)`. If the fetch fails (offline, rate limit, API error) it keeps showing the embedded snapshot and says so.
- **Warnings banner:** MET Malaysia warnings whose English text mentions the covered states, and that are still valid, appear as an amber banner with the full text. Otherwise a green "no active warnings" line is shown.
- Each card shows today's summary, min–max °C, morning/afternoon/night icons and a 7-day outlook. Six state outlook strips sit above the cards.

## Data notes and caveats

- **Browser access (CORS):** the API sends `access-control-allow-origin: *` (also on the `OPTIONS` preflight), so the in-browser refresh works from any origin, including a `file://` page. Without an API token the data.gov.my rate limit is low (a few requests per minute per IP), so rapid manual refreshes can be rejected; the page then keeps the previous data.
- **No coordinates or state field:** the forecast API returns only `location_id`, `location_name`, the date, morning/afternoon/night/summary forecasts, `summary_when` and min/max temperature. Coordinates and the state for each location are embedded in `kl_weather_pipeline.py` (`LOCATIONS`), taken from OpenStreetMap's Nominatim geocoder (© OpenStreetMap contributors, ODbL) and, for Telok Panglima Garang, Wikipedia. They are approximate town or district centres, so a pin may sit a little off the exact centre. Pins that coincide are spread out slightly on the map.
- **Ambiguous names left out:** Meru (Tn147), Serdang (Tn164) and Bandar Utama (Tn174) are in the API but the same names exist in more than one state, so they are not shown. Sungai Udang (Tn163) is included as Melaka: it is a well-known town in Melaka Tengah, it sits next to Batu Berendam in the API id list, and Nominatim returns a Melaka match.
- **Combined place names:** `Sungai Dua - Sungai Nibong` is two neighbouring areas on Penang Island (the same naming style as `Tanah Rata - Brinchang`). The pin is at Sungai Dua; Sungai Nibong is about 1.5 km south.
- **Malay to English:** the API only returns Malay forecast text. The page translates it with the official phrase list from the [API docs](https://developer.data.gov.my/realtime-api/weather) (for example *Ribut petir di beberapa tempat* → "Scattered thunderstorms"). Anything not recognised is shown unchanged. The original Malay is kept in SQLite and in the card tooltip.
- **Warnings** are matched by keyword on the English text. Marine-only warnings that don't name one of the covered states are not shown.
- Forecasts describe expected conditions and are not sensor readings.

Source: [MET Malaysia via Malaysia's Open API (data.gov.my)](https://developer.data.gov.my/realtime-api/weather), licensed CC BY 4.0. Map data © OpenStreetMap contributors.
