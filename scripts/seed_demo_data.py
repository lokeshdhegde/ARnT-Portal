"""
Academic Records and Transcript Portal (ARTPortal)
Demo data: seeds the records a demo deployment already holds before the demo starts (apps/api/demo_data.py).

Usage (with the API's Python environment):
  python scripts/seed_demo_data.py

Run it before the API starts: the API holds the blockchain while it runs, and its Reset button seeds the same data.
"""

import sys
from pathlib import Path

from pymongo import MongoClient
from pymongo.errors import PyMongoError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))
from demo_data import seed_database
from settings import settings


def get_mongo_db():
    client = MongoClient(settings.mongo_uri, serverSelectionTimeoutMS=2000)
    try:
        client.server_info()
    except PyMongoError as e:
        print(f"[!] MongoDB not reachable at {settings.mongo_uri} ({e}).")
        return None
    return client.get_default_database()


if __name__ == "__main__":
    if not settings.demo_data_enabled:
        print("Demo seeding is disabled. Existing credential records are preserved.")
        sys.exit(0)
    print("=" * 60)
    print(" ARTPortal Demo Data")
    print("=" * 60)
    db = get_mongo_db()
    if db is None:
        sys.exit(1)
    seed_database(db)
    print("\n[OK] Demo seed data ready!")
