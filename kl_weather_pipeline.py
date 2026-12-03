#!/usr/bin/env python3
"""Fetch MET Malaysia forecasts for KL, Selangor, Putrajaya, Johor, Melaka and Penang, store them in SQLite, build a dashboard.

Data: Malaysia's open data API (api.data.gov.my), MET Malaysia 7-day general forecast and
weather warnings. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

FORECAST_URL = "https://api.data.gov.my/weather/forecast/"
WARNING_URL = "https://api.data.gov.my/weather/warning/"
MYT = timezone(timedelta(hours=8), "MYT")
LEAFLET_CSS = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
LEAFLET_JS = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"
LEAFLET_CSS_SRI = "sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY="
LEAFLET_JS_SRI = "sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo="

# The API has NO coordinates and NO state field, so the locations shown are a curated list of
# location_ids (prefix Ds = district, Tn = town, Rc = recreation centre, St = state outlook),
# each with a hand-checked lat/long taken from OpenStreetMap (Nominatim geocoder, ODbL) or, for
# Telok Panglima Garang, Wikipedia. Coordinates are approximate town/district centres.
# (location_id, API name, type, state, lat, lng)
LOCATIONS: list[tuple[str, str, str, str, float | None, float | None]] = [
    # State-level outlooks (no map pin)
    ("St008", "Selangor", "State", "Selangor", None, None),
    ("St009", "WP Kuala Lumpur", "State", "Kuala Lumpur", None, None),
    ("St010", "WP Putrajaya", "State", "Putrajaya", None, None),
    # Districts
    ("Ds058", "Kuala Lumpur", "District", "Kuala Lumpur", 3.1517, 101.6942),
    ("Ds062", "Putrajaya", "District", "Putrajaya", 2.9384, 101.6922),
    ("Ds043", "Sabak Bernam", "District", "Selangor", 3.6871, 101.0581),
    ("Ds049", "Kuala Selangor", "District", "Selangor", 3.3621, 101.3456),
    ("Ds051", "Hulu Selangor", "District", "Selangor", 3.5367, 101.5949),
    ("Ds054", "Klang", "District", "Selangor", 3.0833, 101.4167),
    ("Ds055", "Gombak", "District", "Selangor", 3.3000, 101.7000),
    ("Ds057", "Petaling", "District", "Selangor", 3.0833, 101.5833),
    ("Ds060", "Kuala Langat", "District", "Selangor", 2.8366, 101.4962),
    ("Ds063", "Hulu Langat", "District", "Selangor", 3.0833, 101.8333),
    ("Ds064", "Sepang", "District", "Selangor", 2.8009, 101.7094),
    # Towns, Kuala Lumpur
    ("Tn079", "Kuala Lumpur", "Town", "Kuala Lumpur", 3.1517, 101.6942),
    ("Tn067", "Kepong", "Town", "Kuala Lumpur", 3.2140, 101.6348),
    ("Tn071", "Sentul", "Town", "Kuala Lumpur", 3.1823, 101.6888),
    ("Tn073", "Jalan Duta", "Town", "Kuala Lumpur", 3.1723, 101.6744),
    ("Tn075", "Setapak", "Town", "Kuala Lumpur", 3.1976, 101.7140),
    ("Tn078", "Bangsar", "Town", "Kuala Lumpur", 3.1308, 101.6694),
    ("Tn080", "Bukit Bintang", "Town", "Kuala Lumpur", 3.1471, 101.7086),
    ("Tn083", "Sungai Besi", "Town", "Kuala Lumpur", 3.0652, 101.7109),
    ("Tn086", "Cheras", "Town", "Kuala Lumpur", 3.0992, 101.7374),
    # Towns, Putrajaya
    ("Tn088", "Putrajaya", "Town", "Putrajaya", 2.9180, 101.6841),
    # Towns, Selangor
    ("Tn054", "Sabak Bernam", "Town", "Selangor", 3.7633, 100.9845),
    ("Tn178", "Sungai Besar", "Town", "Selangor", 3.6777, 100.9880),
    ("Tn154", "Tanjong Karang", "Town", "Selangor", 3.4249, 101.1765),
    ("Tn061", "Kuala Selangor", "Town", "Selangor", 3.3315, 101.2513),
    ("Tn063", "Kuala Kubu Bharu", "Town", "Selangor", 3.5633, 101.6607),
    ("Tn162", "Serendah", "Town", "Selangor", 3.3651, 101.6033),
    ("Tn064", "Rawang", "Town", "Selangor", 3.3198, 101.5773),
    ("Tn065", "Selayang", "Town", "Selangor", 3.2537, 101.6539),
    ("Tn069", "Batu Caves", "Town", "Selangor", 3.2369, 101.6833),
    ("Tn158", "Sri Gombak", "Town", "Selangor", 3.2377, 101.6981),
    ("Tn155", "Gombak (Taman Perwira )", "Town", "Selangor", 3.2217, 101.7082),
    ("Tn180", "Ulu Kelang", "Town", "Selangor", 3.2099, 101.7609),
    ("Tn081", "Ampang", "Town", "Selangor", 3.1505, 101.7601),
    ("Tn074", "Damansara", "Town", "Selangor", 3.1537, 101.5935),
    ("Tn148", "Kelana Jaya", "Town", "Selangor", 3.1039, 101.5967),
    ("Tn076", "Petaling Jaya", "Town", "Selangor", 3.0989, 101.6454),
    ("Tn070", "Shah Alam", "Town", "Selangor", 3.0739, 101.5185),
    ("Tn077", "Subang Jaya", "Town", "Selangor", 3.0515, 101.5823),
    ("Tn171", "Puchong", "Town", "Selangor", 3.0342, 101.6170),
    ("Tn085", "Seri Kembangan", "Town", "Selangor", 3.0341, 101.7056),
    ("Tn181", "Klang", "Town", "Selangor", 3.0448, 101.4447),
    ("Tn066", "Pelabuhan Klang", "Town", "Selangor", 3.0028, 101.3967),
    ("Tn090", "Kajang", "Town", "Selangor", 2.9948, 101.7897),
    ("Tn092", "Bangi", "Town", "Selangor", 2.9040, 101.7863),
    ("Tn093", "Semenyih", "Town", "Selangor", 2.9474, 101.8460),
    ("Tn087", "Cyberjaya", "Town", "Selangor", 2.9339, 101.6456),
    ("Tn166", "Telok Panglima Garang", "Town", "Selangor", 2.9121, 101.4637),
    ("Tn084", "Banting", "Town", "Selangor", 2.8028, 101.4957),
    ("Tn149", "Bandar Baru Salak Tinggi", "Town", "Selangor", 2.8123, 101.7373),
    ("Tn097", "Sepang", "Town", "Selangor", 2.6919, 101.7519),
    # Recreation centre
    ("Rc021", "Paya Indah Wetlands", "Attraction", "Selangor", 2.8598, 101.6319),
    # State-level outlooks, Penang / Melaka / Johor (no map pin)
    ("St003", "Pulau Pinang", "State", "Penang", None, None),
    ("St012", "Melaka", "State", "Melaka", None, None),
    ("St013", "Johor", "State", "Johor", None, None),
    # Districts, Penang
    ("Ds011", "Barat Daya", "District", "Penang", 5.3357, 100.2389),
    ("Ds012", "Timur Laut", "District", "Penang", 5.4103, 100.2870),
    ("Ds013", "Seberang Perai Utara", "District", "Penang", 5.4993, 100.4468),
    ("Ds014", "Seberang Perai Tengah", "District", "Penang", 5.3611, 100.4574),
    ("Ds017", "Seberang Perai Selatan", "District", "Penang", 5.2170, 100.4805),
    # Towns, Penang
    ("Tn009", "Balik Pulau", "Town", "Penang", 5.3507, 100.2349),
    ("Tn010", "Ayer Itam", "Town", "Penang", 5.4019, 100.2778),
    ("Tn012", "Kepala Batas", "Town", "Penang", 5.5168, 100.4255),
    ("Tn013", "Georgetown", "Town", "Penang", 5.4142, 100.3287),
    ("Tn014", "Butterworth", "Town", "Penang", 5.4082, 100.3697),
    ("Tn015", "Bayan Lepas", "Town", "Penang", 5.2948, 100.2596),
    ("Tn016", "Perai", "Town", "Penang", 5.3871, 100.3822),
    ("Tn017", "Bukit Tengah", "Town", "Penang", 5.3660, 100.4210),
    ("Tn018", "Bukit Mertajam", "Town", "Penang", 5.3643, 100.4610),
    ("Tn019", "Batu Kawan", "Town", "Penang", 5.2626, 100.4305),
    ("Tn022", "Nibong Tebal", "Town", "Penang", 5.1701, 100.4785),
    ("Tn160", "Bayan Baru", "Town", "Penang", 5.3249, 100.2852),
    ("Tn167", "Sungai Dua - Sungai Nibong", "Town", "Penang", 5.3523, 100.2994),
    ("Tn170", "Gelugor", "Town", "Penang", 5.3684, 100.3100),
    ("Tn172", "Tanjung Bungah", "Town", "Penang", 5.4648, 100.2845),
    ("Tn173", "Tanjung Tokong", "Town", "Penang", 5.4510, 100.3056),
    ("Tn175", "Sungai Ara", "Town", "Penang", 5.3207, 100.2682),
    ("Tn176", "Juru", "Town", "Penang", 5.3470, 100.4355),
    ("Tn177", "Jawi", "Town", "Penang", 5.1988, 100.4919),
    # Districts, Melaka
    ("Ds075", "Alor Gajah", "District", "Melaka", 2.3835, 102.2108),
    ("Ds078", "Melaka Tengah", "District", "Melaka", 2.2301, 102.2453),
    ("Ds079", "Jasin", "District", "Melaka", 2.3058, 102.4223),
    # Towns, Melaka
    ("Tn111", "Masjid Tanah", "Town", "Melaka", 2.3522, 102.1090),
    ("Tn112", "Alor Gajah", "Town", "Melaka", 2.3861, 102.2150),
    ("Tn113", "Tangga Batu", "Town", "Melaka", 2.2495, 102.1555),
    ("Tn115", "Durian Tunggal", "Town", "Melaka", 2.3118, 102.2821),
    ("Tn118", "Ayer Keroh", "Town", "Melaka", 2.2560, 102.2915),
    ("Tn119", "Bandaraya Melaka", "Town", "Melaka", 2.1943, 102.2487),
    ("Tn120", "Jasin", "Town", "Melaka", 2.3082, 102.4303),
    ("Tn122", "Merlimau", "Town", "Melaka", 2.1464, 102.4258),
    ("Tn163", "Sungai Udang", "Town", "Melaka", 2.2841, 102.1339),
    ("Tn165", "Batu Berendam", "Town", "Melaka", 2.2507, 102.2542),
    # Districts, Johor
    ("Ds081", "Tangkak", "District", "Johor", 2.2500, 102.5833),
    ("Ds082", "Segamat", "District", "Johor", 2.4922, 102.8449),
    ("Ds083", "Muar", "District", "Johor", 2.0500, 102.5667),
    ("Ds084", "Batu Pahat", "District", "Johor", 1.9333, 103.0000),
    ("Ds085", "Kluang", "District", "Johor", 2.0323, 103.3191),
    ("Ds086", "Mersing", "District", "Johor", 2.3167, 103.7167),
    ("Ds087", "Pontian", "District", "Johor", 1.5000, 103.5000),
    ("Ds088", "Kulai", "District", "Johor", 1.6667, 103.6000),
    ("Ds089", "Kota Tinggi", "District", "Johor", 1.8167, 103.9667),
    ("Ds090", "Johor Bahru", "District", "Johor", 1.5367, 103.7206),
    # Towns, Johor
    ("Tn121", "Tangkak", "Town", "Johor", 2.2670, 102.5400),
    ("Tn123", "Segamat", "Town", "Johor", 2.5124, 102.8137),
    ("Tn124", "Muar", "Town", "Johor", 2.0448, 102.5640),
    ("Tn125", "Pagoh", "Town", "Johor", 2.1495, 102.7715),
    ("Tn126", "Labis", "Town", "Johor", 2.3869, 103.0200),
    ("Tn128", "Yong Peng", "Town", "Johor", 2.0132, 103.0571),
    ("Tn129", "Batu Pahat", "Town", "Johor", 1.8473, 102.9347),
    ("Tn130", "Ayer Hitam", "Town", "Johor", 1.9182, 103.1795),
    ("Tn131", "Kluang", "Town", "Johor", 2.0322, 103.3191),
    ("Tn132", "Mersing", "Town", "Johor", 2.4299, 103.8355),
    ("Tn133", "Simpang Renggam", "Town", "Johor", 1.8267, 103.3087),
    ("Tn134", "Pontian", "Town", "Johor", 1.4867, 103.3884),
    ("Tn135", "Kulai", "Town", "Johor", 1.6569, 103.6059),
    ("Tn136", "Senai", "Town", "Johor", 1.6012, 103.6447),
    ("Tn137", "Kota Tinggi", "Town", "Johor", 1.7337, 103.9007),
    ("Tn138", "Iskandar Puteri", "Town", "Johor", 1.4523, 103.6145),
    ("Tn139", "Johor Bahru", "Town", "Johor", 1.4582, 103.7649),
    ("Tn140", "Pasir Gudang", "Town", "Johor", 1.4953, 103.9207),
    ("Tn142", "Penawar", "Town", "Johor", 1.5538, 104.2308),
    ("Tn151", "Pekan Nenas", "Town", "Johor", 1.5068, 103.5127),
    ("Tn153", "Ulu Tiram", "Town", "Johor", 1.5994, 103.8209),
    ("Tn159", "Skudai", "Town", "Johor", 1.5370, 103.6621),
]
# Still left out because the API gives only a bare name that also exists in another state
# and cannot be tied to one of the covered states from the API itself: Meru (Tn147),
# Serdang (Tn164), Bandar Utama (Tn174). Sungai Udang (Tn163) is included as Melaka,
# the well-known town next to Batu Berendam in the API id list, with a Nominatim match
# in Melaka Tengah.

# Official English meanings of the Malay forecast phrases (developer.data.gov.my/realtime-api/weather).
# Phrases are composed from these parts; anything not recognised is shown in its original Malay.
TERMS = {
    "base": {"tiada hujan": "No rain", "hujan": "Rain", "ribut petir": "Thunderstorms", "berjerebu": "Hazy"},
    "extent": {
        "menyeluruh": ("Widespread {}", None),
        "di beberapa tempat": ("Scattered {}", None),
        "di satu dua tempat": ("Isolated {}", None),
        "di kebanyakan tempat": (None, "{} in most places"),
    },
    "area": {"di kawasan pedalaman": " over inland areas", "di kawasan pantai": " over coastal areas"},
    "when": {
        "pagi": "Morning", "petang": "Afternoon", "malam": "Night", "pagi dan petang": "Morning and afternoon",
        "pagi dan malam": "Morning and night", "petang dan malam": "Afternoon and night", "sepanjang hari": "All day",
    },
}
WARNING_REGEX = r"selangor|kuala lumpur|putrajaya|klang valley|johor|melaka|malacca|pulau pinang|penang|george town"


def translate(text: str | None) -> str:
    """Malay forecast phrase -> English (original text if not understood)."""
    if not text:
        return ""
    rest = text.strip().lower()
    area = ""
    for malay, english in TERMS["area"].items():
        if rest.endswith(" " + malay):
            rest, area = rest[: -len(malay) - 1].strip(), english
            break
    template_prefix = template_suffix = None
    for malay, (prefix, suffix) in TERMS["extent"].items():
        if rest.endswith(" " + malay):
            rest = rest[: -len(malay) - 1].strip()
            template_prefix, template_suffix = prefix, suffix
            break
        if rest == malay:
            return text.strip()
    base = TERMS["base"].get(rest)
    if base is None:
        return text.strip()
    if template_prefix:
        base = template_prefix.format(base.lower())
    elif template_suffix:
        base = template_suffix.format(base)
    return base + area


def translate_when(text: str | None) -> str:
    return TERMS["when"].get((text or "").strip().lower(), (text or "").strip())


def get_json(url: str) -> list | dict:
    request = Request(url, headers={"User-Agent": "KL-weather-pipeline-example/1.0", "Accept": "application/json"})
    last_error: Exception | None = None
    for _ in range(2):
        try:
            with urlopen(request, timeout=30) as response:
                return json.load(response)
        except (URLError, TimeoutError, ValueError) as error:
            last_error = error
    raise RuntimeError(f"Request to {url} failed: {last_error}")


def fetch_forecast() -> list[dict]:
    payload = get_json(FORECAST_URL + "?limit=5000")
    if not isinstance(payload, list) or not payload:
        raise RuntimeError("Forecast API returned no rows")
    wanted = {loc[0]: loc for loc in LOCATIONS}
    rows = [row for row in payload if row.get("location", {}).get("location_id") in wanted]
    seen = {row["location"]["location_id"] for row in rows}
    missing = sorted(set(wanted) - seen)
    if missing:
        print(f"Warning: no forecast rows for {', '.join(missing)}", file=sys.stderr)
    if not rows:
        raise RuntimeError("None of the configured locations were in the API response")
    for row in rows:  # sanity check that ids still mean what we think they mean
        expected = wanted[row["location"]["location_id"]][1]
        if row["location"].get("location_name") != expected:
            print(f"Warning: {row['location']['location_id']} is now '{row['location'].get('location_name')}', expected '{expected}'", file=sys.stderr)
    return rows


def fetch_warnings() -> tuple[list[dict], int]:
    """Return (warnings relevant to the covered states/Putrajaya that are still valid, total warnings in feed)."""
    payload = get_json(WARNING_URL + "?limit=200")
    if not isinstance(payload, list):
        raise RuntimeError("Warning API returned an unexpected payload")
    now = datetime.now(MYT).strftime("%Y-%m-%dT%H:%M:%S")
    relevant = []
    for item in payload:
        title = (item.get("warning_issue") or {}).get("title_en") or ""
        text = " ".join(str(item.get(key) or "") for key in ("heading_en", "text_en"))
        if title.strip().lower() == "no advisory" or not re.search(WARNING_REGEX, text, re.I):
            continue
        valid_to = item.get("valid_to")
        if valid_to and valid_to < now:
            continue
        relevant.append({
            "issued": (item.get("warning_issue") or {}).get("issued"), "title": title,
            "valid_from": item.get("valid_from"), "valid_to": valid_to, "heading": item.get("heading_en") or title,
            "text": item.get("text_en") or "", "instruction": item.get("instruction_en") or "",
        })
    return relevant, len(payload)


def init_db(connection: sqlite3.Connection) -> None:
    connection.executescript("""
        CREATE TABLE IF NOT EXISTS locations (
            location_id TEXT PRIMARY KEY, name TEXT NOT NULL, type TEXT NOT NULL, state TEXT NOT NULL,
            latitude REAL, longitude REAL);
        CREATE TABLE IF NOT EXISTS forecasts (
            fetched_at TEXT NOT NULL, location_id TEXT NOT NULL, forecast_date TEXT NOT NULL,
            morning TEXT, afternoon TEXT, night TEXT, summary TEXT, summary_when TEXT,
            summary_en TEXT, min_temp INTEGER, max_temp INTEGER,
            PRIMARY KEY (fetched_at, location_id, forecast_date));
        CREATE INDEX IF NOT EXISTS idx_forecasts_loc_date ON forecasts(location_id, forecast_date, fetched_at);
        CREATE TABLE IF NOT EXISTS warnings (
            fetched_at TEXT NOT NULL, issued TEXT, title TEXT, valid_from TEXT, valid_to TEXT,
            heading TEXT, text TEXT, instruction TEXT, PRIMARY KEY (fetched_at, issued, title, heading));
        CREATE TABLE IF NOT EXISTS runs (
            fetched_at TEXT PRIMARY KEY, forecast_rows INTEGER, warnings_ok INTEGER,
            warnings_in_feed INTEGER, warnings_relevant INTEGER);
    """)


def save_snapshot(rows: list[dict], warnings: list[dict] | None, feed_total: int, db_path: Path) -> tuple[str, int]:
    fetched_at = datetime.now(MYT).isoformat(timespec="seconds")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as connection:
        init_db(connection)
        connection.executemany(
            "INSERT OR REPLACE INTO locations VALUES (?, ?, ?, ?, ?, ?)", LOCATIONS)
        connection.executemany("""INSERT OR IGNORE INTO forecasts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", [
            (fetched_at, r["location"]["location_id"], r["date"], r.get("morning_forecast"), r.get("afternoon_forecast"),
             r.get("night_forecast"), r.get("summary_forecast"), r.get("summary_when"), translate(r.get("summary_forecast")),
             r.get("min_temp"), r.get("max_temp")) for r in rows])
        for w in warnings or []:
            connection.execute("INSERT OR IGNORE INTO warnings VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (
                fetched_at, w["issued"], w["title"], w["valid_from"], w["valid_to"], w["heading"], w["text"], w["instruction"]))
        connection.execute("INSERT OR REPLACE INTO runs VALUES (?, ?, ?, ?, ?)", (
            fetched_at, len(rows), 0 if warnings is None else 1, feed_total, len(warnings or [])))
    return fetched_at, len(rows)


def load_latest(db_path: Path) -> dict:
    with sqlite3.connect(db_path) as connection:
        connection.row_factory = sqlite3.Row
        run = connection.execute("SELECT * FROM runs ORDER BY fetched_at DESC LIMIT 1").fetchone()
        if run is None:
            raise RuntimeError("Database has no snapshots yet; run without --offline first")
        fetched_at = run["fetched_at"]
        locations = [dict(r) for r in connection.execute("SELECT * FROM locations")]
        forecasts = connection.execute(
            "SELECT * FROM forecasts WHERE fetched_at=? ORDER BY location_id, forecast_date", (fetched_at,)).fetchall()
        warnings = [dict(r) for r in connection.execute("SELECT * FROM warnings WHERE fetched_at=?", (fetched_at,))]
    order = {loc[0]: index for index, loc in enumerate(LOCATIONS)}
    locations = sorted((loc for loc in locations if loc["location_id"] in order), key=lambda loc: order[loc["location_id"]])
    rows: dict[str, list] = {}
    for f in forecasts:
        rows.setdefault(f["location_id"], []).append(
            [f["forecast_date"], f["morning"], f["afternoon"], f["night"], f["summary"], f["summary_when"], f["min_temp"], f["max_temp"]])
    return {
        "fetchedAt": fetched_at,
        "locations": [{"id": l["location_id"], "name": l["name"], "type": l["type"], "state": l["state"],
                       "lat": l["latitude"], "lng": l["longitude"]} for l in locations],
        "rows": rows,
        "warnings": [{"issued": w["issued"], "title": w["title"], "valid_from": w["valid_from"], "valid_to": w["valid_to"],
                      "heading": w["heading"], "text": w["text"], "instruction": w["instruction"]} for w in warnings],
        "warningsOk": bool(run["warnings_ok"]),
    }


def build_dashboard(db_path: Path, output_path: Path, template_path: Path) -> int:
    snapshot = load_latest(db_path)
    snapshot["terms"] = {
        "base": TERMS["base"], "area": TERMS["area"], "when": TERMS["when"],
        "extent": {k: list(v) for k, v in TERMS["extent"].items()},
    }
    snapshot["config"] = {"forecastUrl": FORECAST_URL, "warningUrl": WARNING_URL, "warningRegex": WARNING_REGEX}
    payload = json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c").replace("\u2028", "\\u2028")
    document = (template_path.read_text(encoding="utf-8")
                .replace("__LEAFLET_CSS__", LEAFLET_CSS).replace("__LEAFLET_CSS_SRI__", LEAFLET_CSS_SRI)
                .replace("__LEAFLET_JS__", LEAFLET_JS).replace("__LEAFLET_JS_SRI__", LEAFLET_JS_SRI)
                .replace("__SNAPSHOT_JSON__", payload))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(document, encoding="utf-8")
    return sum(1 for loc in snapshot["locations"] if loc["id"] in snapshot["rows"])


def main() -> int:
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("data/kl_weather.sqlite"), help="SQLite database path")
    parser.add_argument("--dashboard", type=Path, default=Path("dashboard.html"), help="HTML dashboard output path")
    parser.add_argument("--template", type=Path, default=here / "dashboard_template.html", help="HTML template")
    parser.add_argument("--offline", action="store_true", help="skip the API; rebuild the dashboard from the newest saved snapshot")
    args = parser.parse_args()
    try:
        if not args.offline:
            rows = fetch_forecast()
            try:
                warnings, feed_total = fetch_warnings()
            except RuntimeError as error:
                print(f"Warnings unavailable ({error}); continuing without them", file=sys.stderr)
                warnings, feed_total = None, 0
            fetched_at, saved = save_snapshot(rows, warnings, feed_total, args.db)
            print(f"Fetched at {fetched_at}; saved {saved} daily forecasts to {args.db}")
            print(f"Warnings: {'unavailable' if warnings is None else f'{len(warnings)} relevant to the covered states (of {feed_total} in feed)'}")
        count = build_dashboard(args.db, args.dashboard, args.template)
    except (URLError, TimeoutError, RuntimeError, KeyError, ValueError, sqlite3.Error, OSError) as error:
        print(f"Pipeline failed: {error}", file=sys.stderr)
        return 1
    print(f"Dashboard refreshed with {count} locations: {args.dashboard}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
