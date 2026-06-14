# WiFi Device-Tracking — API contract & demo runbook

ESP32 (or simulator) sniffs nearby device **MAC + RSSI** → backend correlates against
the **MDMS registry** (who-bought-what-phone) → pinpoints a suspect on a map.

Backend: `device_tracking.py` + endpoints in `main.py`. Storage: DuckDB (`data/osint.duckdb`),
tables `wifi_sensors`, `mdms_devices`, `wifi_sightings`. **Backend = Claude. UI = Gemini.**

---

## Suggested screen — `/track` (for Gemini to build)

A Leaflet map (reuse the `/units` page pattern) with:
- **Sensor pins** from `GET /api/sensors` (green if `online`).
- A **search box** → `GET /api/device/locate?q=...` → drop a **suspect marker** at
  `estimate.lat/lng`, draw an **accuracy circle** of `estimate.accuracy_m`, and a
  **polyline** through `track[]` (the device hopping between sensors).
- A **side panel** with the resolved `subject` (name, ID, status badge, photo via
  `subject.image_url`), the `devices[]` (brand/model/MAC/IMEI), and `per_sensor[]`
  signal bars.
- Optional **live MDMS registry** table from `GET /api/device/registry`.
- Design tokens: navy `#0a2a5e` / red `#c8102e` — same as the rest of the app.

---

## Endpoints

### `GET /api/sensors`
```json
{ "sensors": [ { "sensor_id":"sensor-ratnapark","label":"Ratna Park Node",
  "location":"Ratna Park, Kathmandu","lat":27.7044,"lng":85.3140,
  "sightings":1240,"last_seen":"2026-06-13T05:10:00","online":true } ],
  "stats": { "sensors":5,"devices":8,"sightings":1240 } }
```

### `POST /api/sensors`  (register/move a node)
Body: `{ "sensor_id","label?","location?","lat?","lng?" }` → `{success, sensor_id}`

### `DELETE /api/sensors/{sensor_id}` → `{success}`

### `POST /api/sensor/ingest`  (ESP32 / simulator → sightings)
Body:
```json
{ "sensor_id":"sensor-esp32-01","lat":27.70,"lng":85.31,
  "detections":[ {"mac":"0a:1b:2c:3d:4e:5f","rssi":-52,"channel":6,"ssid":"probe"} ] }
```
Returns `{ success, stored, sensor_id, alerts:[...] }` where **alerts** = sniffed MACs
whose registered owner is `wanted`/`missing` (push these to the dashboard bell).
If `OSINT_SENSOR_KEY` env is set, sensors must send header `X-Sensor-Key`.

### `GET /api/device/registry?q=&limit=`  → MDMS lookup
```json
{ "devices":[ {"mac","imei","brand","model","owner_id","owner_name","phone",
               "purchase_date","seller"} ] }
```

### `POST /api/device/register`
Body: `{ "mac","imei?","brand?","model?","owner_id?","owner_name?","phone?","purchase_date?","seller?" }`
`owner_id` links to a citizen (`records.id`). → `{success, mac}`

### `GET /api/device/locate?q=&minutes=`  ⭐ the main one
`q` = citizen id / name / phone / MAC / IMEI. `minutes` = lookback window (default 1440).
```json
{ "success": true, "query": "...",
  "subject": { "owner_id","name","phone","district","status","in_registry",
               "has_photo","image_url" },
  "devices": [ { "mac","brand","model","imei",... } ],
  "estimate": { "available":true,"lat":27.7043,"lng":85.3138,"accuracy_m":12.4,
                "confidence":0.82,"best_sensor":"sensor-ratnapark",
                "best_sensor_label":"...","best_location":"...","sensors_used":2,
                "last_seen":"..." },
  "per_sensor": [ {"sensor_id","label","location","lat","lng","rssi","distance_m","count","last_ts"} ],
  "track":      [ {"ts","sensor_id","label","lat","lng","rssi"} ],
  "sightings":  [ {"mac","sensor_id","rssi","ts","lat","lng","distance_m"} ],
  "window_minutes": 1440 }
```
`success:false` with `error` when no registered device matches.

### `GET /api/device/sightings/{mac}?minutes=` → raw recent sightings for one MAC.

---

## Run the demo (no hardware needed)

```bash
# 1. start the server (seeds 5 Kathmandu sensors automatically)
./venv/bin/python main.py

# 2. seed the MDMS registry from real citizens (new terminal)
./venv/bin/python seed_device_tracking.py
#    -> prints a suspect MAC + citizen ID

# 3. make a suspect move; sensors report sightings live
./venv/bin/python simulate_wifi_sensors.py --suspect <MAC or citizen id>

# 4. watch the location update
curl -k "https://localhost:8000/api/device/locate?q=<citizen id>"
```

To demo the **wanted hot-alert**, mark the suspect *Wanted* on the Admin page first —
then `ingest` returns them in `alerts[]`.

## Real ESP32

Flash `esp32_wifi_sniffer/esp32_wifi_sniffer.ino` (Arduino IDE, esp32 core). Edit
`WIFI_SSID/PASS`, `SERVER_HOST`, `SENSOR_ID`, and the node's `SENSOR_LAT/LNG`. It
channel-hops, sniffs probe-request MACs, and POSTs to `/api/sensor/ingest`.

> Note: modern phones randomise their probe-request MAC, so real identification relies
> on the operator/MDMS-registered (associated) MAC. The seed + simulator emit the
> registered MAC so the end-to-end correlation is demonstrable.
