#!/usr/bin/env python3
"""
Seed the MDMS device registry (who-bought-what-phone) for the WiFi device-tracking demo.

Talks to the RUNNING server over its HTTP API (so it never fights the server for the
DuckDB file lock). It pulls real citizens from the registry and assigns each a phone
+ MAC, so /api/device/locate ties a sniffed MAC back to an actual citizen profile.

Usage:
    python3 seed_device_tracking.py                       # https://localhost:8000
    python3 seed_device_tracking.py --server https://1.2.3.4:8000 --count 8
"""
import argparse
import random
import sys

try:
    import requests
    import urllib3
    urllib3.disable_warnings()
except ImportError:
    sys.exit("pip install requests")

PHONES = [
    ("Samsung", "Galaxy A54"), ("Samsung", "Galaxy S23"), ("Apple", "iPhone 13"),
    ("Apple", "iPhone 15"), ("Xiaomi", "Redmi Note 12"), ("Xiaomi", "Redmi 13C"),
    ("Oppo", "Reno 8"), ("Vivo", "Y36"), ("Realme", "C55"), ("OnePlus", "Nord CE 3"),
    ("Tecno", "Spark 10"), ("Nokia", "G42"),
]
SELLERS = ["Bhatbhateni Mobile", "Oliz Store", "Hukut", "Daraz NP", "ICT Mart", "Evo Store"]


def rand_mac():
    # locally-administered, unicast (2nd hex of first octet in {2,6,a,e})
    first = random.choice([0x02, 0x06, 0x0a, 0x0e, 0x12, 0x1a])
    octs = [first] + [random.randint(0, 255) for _ in range(5)]
    return ":".join(f"{o:02x}" for o in octs)


def rand_imei():
    return "".join(str(random.randint(0, 9)) for _ in range(15))


def fetch_citizens(server, count):
    """Pull a few real citizens to act as device owners."""
    for path in (f"/api/people/filter?limit={count}", f"/api/admin/recent?limit={count}"):
        try:
            r = requests.get(server + path, verify=False, timeout=15)
            d = r.json()
            rows = d.get("results") or d.get("people") or []
            people = []
            for c in rows:
                cid = c.get("id")
                name = c.get("name") or " ".join(filter(None, [c.get("first_name"), c.get("middle_name"), c.get("last_name")])).strip()
                if cid:
                    people.append({"id": str(cid), "name": name or "Unknown", "phone": c.get("phone")})
            if people:
                return people
        except Exception:
            continue
    return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", default="https://localhost:8000")
    ap.add_argument("--count", type=int, default=8)
    args = ap.parse_args()
    server = args.server.rstrip("/")

    people = fetch_citizens(server, args.count)
    if not people:
        print("⚠️  No citizens returned from the registry — seeding synthetic owners instead.")
        people = [{"id": f"DEMO{1000+i}", "name": n, "phone": f"98{random.randint(10000000,99999999)}"}
                  for i, n in enumerate(["Ramesh Karki", "Sita Sharma", "Bikash Thapa", "Anita Gurung",
                                          "Hari Bahadur", "Gita Rai", "Suresh Magar", "Puja Shrestha"])][:args.count]

    seeded = []
    for p in people:
        brand, model = random.choice(PHONES)
        body = {
            "mac": rand_mac(), "imei": rand_imei(), "brand": brand, "model": model,
            "owner_id": p["id"], "owner_name": p["name"], "phone": p.get("phone"),
            "purchase_date": f"20{random.randint(22,25)}-{random.randint(1,12):02d}-{random.randint(1,28):02d}",
            "seller": random.choice(SELLERS),
        }
        try:
            r = requests.post(server + "/api/device/register", json=body, verify=False, timeout=15)
            if r.json().get("success"):
                seeded.append((body["mac"], p["name"], p["id"], f"{brand} {model}"))
        except Exception as e:
            print("  register failed:", e)

    print(f"\n✅ Seeded {len(seeded)} MDMS devices:\n")
    for mac, name, cid, phone in seeded:
        print(f"   {mac}  {phone:<22}  →  {name} (ID {cid})")
    if seeded:
        print(f"\n▶ Now run the simulator to make one move:\n"
              f"   python3 simulate_wifi_sensors.py --server {server} --suspect {seeded[0][0]}\n"
              f"   then open /api/device/locate?q={seeded[0][2]}")


if __name__ == "__main__":
    main()
