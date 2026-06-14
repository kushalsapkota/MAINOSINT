#!/usr/bin/env python3
"""
WiFi-sensor SIMULATOR — fakes ESP32 nodes so the device-tracking demo works with no
hardware. Moves a chosen "suspect" device through the city; each sensor that's within
range reports a realistic RSSI to /api/sensor/ingest. Also emits random background MACs
so the feed looks live.

Usage:
    python3 simulate_wifi_sensors.py                                  # auto-pick a suspect
    python3 simulate_wifi_sensors.py --suspect 0a:1b:2c:3d:4e:5f      # track a specific MAC
    python3 simulate_wifi_sensors.py --suspect <citizen_id> --interval 2

Pair with: seed_device_tracking.py (to create the suspect device first).
Then watch: GET /api/device/locate?q=<suspect>
"""
import argparse
import math
import random
import sys
import time

try:
    import requests
    import urllib3
    urllib3.disable_warnings()
except ImportError:
    sys.exit("pip install requests")

RANGE_M = 800.0      # a sensor only "hears" a device within this radius
TX_POWER_1M = -45.0
PATH_LOSS_N = 2.7


def haversine_m(a, b):
    lat1, lng1 = a; lat2, lng2 = b
    R = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1); dl = math.radians(lng2 - lng1)
    x = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2 * R * math.asin(math.sqrt(x))


def dist_to_rssi(d):
    if d < 1:
        d = 1
    rssi = TX_POWER_1M - 10 * PATH_LOSS_N * math.log10(d)
    return int(max(-95, min(-38, rssi + random.uniform(-3, 3))))


def rand_mac():
    return ":".join(f"{random.randint(0,255):02x}" for _ in range(6))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", default="https://localhost:8000")
    ap.add_argument("--suspect", default=None, help="MAC, citizen id, or owner name to move")
    ap.add_argument("--interval", type=float, default=3.0)
    ap.add_argument("--ticks", type=int, default=0, help="0 = run forever")
    args = ap.parse_args()
    server = args.server.rstrip("/")

    sensors = requests.get(server + "/api/sensors", verify=False, timeout=15).json().get("sensors", [])
    sensors = [s for s in sensors if s.get("lat") is not None and s.get("lng") is not None]
    if not sensors:
        sys.exit("No sensors with coordinates. Start the server (it seeds demo sensors).")

    devices = requests.get(server + "/api/device/registry?limit=100", verify=False, timeout=15).json().get("devices", [])
    if not devices:
        sys.exit("No MDMS devices. Run: python3 seed_device_tracking.py")

    # pick the suspect device
    suspect = None
    if args.suspect:
        q = args.suspect.lower()
        suspect = next((d for d in devices if q in (d.get("mac") or "").lower()
                        or q == str(d.get("owner_id", "")).lower()
                        or q in (d.get("owner_name") or "").lower()), None)
    suspect = suspect or random.choice(devices)
    suspect_mac = suspect["mac"]
    print(f"🎯 Moving suspect: {suspect.get('owner_name')} (ID {suspect.get('owner_id')}) "
          f"— {suspect.get('brand')} {suspect.get('model')} — MAC {suspect_mac}")
    print(f"📡 {len(sensors)} sensors · range {RANGE_M:.0f}m · every {args.interval}s · Ctrl-C to stop\n")

    # a patrol path: walk between sensor locations so it visibly moves & hands off
    waypoints = [(s["lat"], s["lng"]) for s in sensors]
    pos_i, t = 0, 0.0
    tick = 0
    try:
        while True:
            # interpolate the suspect's position along the waypoint loop
            a = waypoints[pos_i]; b = waypoints[(pos_i + 1) % len(waypoints)]
            pos = (a[0] + (b[0]-a[0]) * t, a[1] + (b[1]-a[1]) * t)
            t += 0.12
            if t >= 1.0:
                t = 0.0; pos_i = (pos_i + 1) % len(waypoints)

            heard = []
            for s in sensors:
                d = haversine_m(pos, (s["lat"], s["lng"]))
                dets = [{"mac": rand_mac(), "rssi": random.randint(-92, -60)} for _ in range(random.randint(1, 3))]
                if d <= RANGE_M:
                    dets.append({"mac": suspect_mac, "rssi": dist_to_rssi(d), "ssid": "DIRECT-probe"})
                    heard.append((s["sensor_id"], round(d), dist_to_rssi(d)))
                try:
                    requests.post(server + "/api/sensor/ingest", verify=False, timeout=10,
                                  json={"sensor_id": s["sensor_id"], "lat": s["lat"], "lng": s["lng"],
                                        "detections": dets})
                except Exception as e:
                    print("  ingest error:", e)

            where = ", ".join(f"{sid}(~{m}m,{r}dBm)" for sid, m, r in heard) or "(out of range)"
            print(f"  tick {tick:>3}  pos=({pos[0]:.4f},{pos[1]:.4f})  heard by: {where}")
            tick += 1
            if args.ticks and tick >= args.ticks:
                break
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\nstopped.")


if __name__ == "__main__":
    main()
