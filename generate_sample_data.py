#!/usr/bin/env python3
"""
Demo data generator for the Nepal Police OSINT Platform.

The real citizen registry (doit_complete.jsonl, ~6.4M rows) is not present on
this machine. This script synthesizes a realistic-looking registry so every
module (Search, Face, Reports, Graph, Agent) has data to show, WITHOUT inventing
any real person's details.

It keys records to:
  - real applicant photo IDs found in applicant_fail/  -> photos display in the UI
  - the IDs already present in face_encodings.pkl       -> face search returns a hit

Replace doit_complete.jsonl with the genuine file when available; nothing else
needs to change.
"""
import json
import os
import pickle
import random
from pathlib import Path

random.seed(20800607)  # reproducible demo data

OUT_FILE = "doit_complete.jsonl"
IMAGE_FOLDER = Path("applicant_fail")
ENCODINGS_FILE = "face_encodings.pkl"
MAX_PHOTO_RECORDS = 4000  # how many real-photo IDs to include

FIRST_NAMES = [
    "Aarav", "Bishal", "Suman", "Niraj", "Pradeep", "Sandeep", "Rajan", "Krishna",
    "Hari", "Gopal", "Manoj", "Dipak", "Anil", "Sunil", "Ramesh", "Bibek",
    "Sita", "Gita", "Sarita", "Anjali", "Pooja", "Sunita", "Bhawana", "Kabita",
    "Laxmi", "Radha", "Sabina", "Manisha", "Nisha", "Puja", "Sangita", "Rita",
]
MIDDLE_NAMES = ["", "", "", "Kumar", "Prasad", "Bahadur", "Raj", "Devi", "Kumari", "Maya"]
LAST_NAMES = [
    "Shrestha", "Thapa", "Gurung", "Tamang", "Magar", "Rai", "Limbu", "Karki",
    "Adhikari", "Bhattarai", "Poudel", "Acharya", "Koirala", "Dahal", "Sharma",
    "Khadka", "Basnet", "Lama", "Maharjan", "Pradhan", "Yadav", "Chaudhary",
]
DISTRICTS = {
    "Kathmandu": "27", "Lalitpur": "26", "Bhaktapur": "25", "Kaski": "40",
    "Chitwan": "35", "Morang": "07", "Sunsari": "10", "Rupandehi": "51",
    "Jhapa": "04", "Makwanpur": "34", "Dhanusha": "20", "Kavre": "24",
}


def make_phone():
    return "98" + "".join(random.choice("0123456789") for _ in range(8))


def make_dob_bs():
    return f"20{random.randint(30, 62):02d}-{random.randint(1, 12):02d}-{random.randint(1, 30):02d}"


def make_dob_ad():
    return f"{random.randint(1973, 2005)}-{random.randint(1, 12):02d}-{random.randint(1, 28):02d}"


def make_record(applicant_id: str) -> dict:
    fn = random.choice(FIRST_NAMES)
    mn = random.choice(MIDDLE_NAMES)
    ln = random.choice(LAST_NAMES)
    f_fn = random.choice(FIRST_NAMES)
    f_ln = ln  # share surname with father
    district, dcode = random.choice(list(DISTRICTS.items()))
    return {
        "id": str(applicant_id),
        "first_name": fn,
        "middle_name": mn,
        "last_name": ln,
        "father_first_name": f_fn,
        "father_middle_name": random.choice(MIDDLE_NAMES),
        "father_last_name": f_ln,
        "dob_np": make_dob_bs(),
        "dob_ad": make_dob_ad(),
        "phone": make_phone(),
        "citizenship_no": f"{dcode}-{random.randint(1, 2)}-{random.randint(1, 99):02d}-{random.randint(1, 99999):05d}",
        "district": district,
        "district_code": dcode,
        "gender": random.choice(["Male", "Female"]),
    }


def collect_ids():
    ids = set()

    # IDs that have face encodings (so Face Search returns a named subject)
    if os.path.exists(ENCODINGS_FILE):
        try:
            with open(ENCODINGS_FILE, "rb") as f:
                enc = pickle.load(f)
            ids.update(str(k) for k in enc.keys())
            print(f"  + {len(enc)} IDs from face encodings")
        except Exception as e:
            print(f"  ! could not read encodings: {e}")

    # Real photo IDs (so the UI shows real faces)
    if IMAGE_FOLDER.exists():
        photo_ids = [p.stem for p in IMAGE_FOLDER.iterdir()
                     if p.suffix.lower() in (".jpg", ".jpeg", ".png")]
        random.shuffle(photo_ids)
        chosen = photo_ids[:MAX_PHOTO_RECORDS]
        ids.update(chosen)
        print(f"  + {len(chosen)} IDs from real photos (of {len(photo_ids)} available)")

    return sorted(ids, key=lambda x: (len(x), x))


def main():
    print("Generating synthetic citizen registry...")
    ids = collect_ids()
    if not ids:
        print("No source IDs found; generating 2000 purely synthetic records.")
        ids = [str(1000000 + i) for i in range(2000)]
    with open(OUT_FILE, "w", encoding="utf-8") as f:
        for i in ids:
            f.write(json.dumps(make_record(i), ensure_ascii=False) + "\n")
    print(f"Wrote {len(ids):,} records to {OUT_FILE}")
    print("Note: synthetic demo data. Replace with the real registry file when available.")


if __name__ == "__main__":
    main()
