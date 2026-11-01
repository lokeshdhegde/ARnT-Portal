"""
Demo data: the records a demo deployment already holds before the demo starts. scripts/seed_demo_data.py seeds
them before the API starts; the Reset button (POST /api/system/reset) seeds them again.

The institutions, first-party degrees (valid and revoked, among them the certificate printed on
samples/first-party/degree-valid.png), each under the hash of its issued fields as if it had been issued here, and
one real certificate per platform that was verified against the platform's official record. It never writes into samples/: those files
are inputs for testing by hand. The API creates the demo login accounts. The seeded certificates are anchored on
the blockchain once; the chain keeps them from run to run, so later runs find them there.
"""
import hashlib
from datetime import datetime, timedelta, timezone

from blockchain import issue_first_party, log_third_party, record_hash, revoke_certificate, verify_cert
from official_records import public_page
from settings import ROOT, settings

SAMPLES = ROOT / "samples"
# Fake Coursera and NPTEL records earlier versions seeded for made-up sample certificates
RETIRED_DEMO_IDS = ["COURSERA-DEMO-001", "NPTEL24CS06-DEMO"]


def file_hash(path):
    return "0x" + hashlib.sha256(path.read_bytes()).hexdigest()


def first_party(cert_id, institution_id, institution_name, student_name, student_id, course_name, grade, issue_date, **state):
    record = {
        "cert_id": cert_id,
        "university_id": institution_id,
        "institution_name": institution_name,
        "student_name": student_name,
        "student_id": student_id,
        "course_name": course_name,
        "grade": grade,
        "issue_date": issue_date,
        "certificate_type": "FirstParty",
        "status": "ISSUED",
        "is_revoked": False,
        "created_at": datetime.now(timezone.utc),
        **state,
    }
    return {**record, "cert_hash": record_hash(record)}


def platform_record(sample, platform, cert_id, student_name, course_name, issue_date=None, score=None):
    """A real certificate in samples/ that was verified against the platform's official record, stored the way
    the API stores a confirmed document (decision_engine.cache_third_party), so the same file is recognised."""
    now = datetime.now(timezone.utc)
    return {
        "cert_id": cert_id,
        "cert_hash": file_hash(SAMPLES / sample),
        "student_name": student_name,
        "course_name": course_name,
        "institution_name": f"{platform} Platform",
        "platform": platform,
        "certificate_type": "ThirdParty",
        "issue_date": issue_date,
        "score": score,
        "status": "VERIFIED",
        "verdict": "VERIFIED",
        "verdict_code": 1,
        "rule": "platform.match",
        "source": f"{platform} Platform (Third-Party)",
        "details": f"Name and course match {platform}'s official record",
        "verification_link_opened": public_page(platform, cert_id),
        "is_revoked": False,
        "verified_at": now,
        "created_at": now,
    }


def institutions():
    return [
        {
            "_id": "NIT-001",
            "name": "National Institute of Technology",
            "code": "NIT",
            "status": "approved",
            "admin_email": "registrar@nit.edu",
            "created_at": datetime.now(timezone.utc)
        },
        {
            "_id": "STU-001",
            "name": "State Technical University",
            "code": "STU",
            "status": "approved",
            "admin_email": "admin@stu.edu",
            "created_at": datetime.now(timezone.utc)
        }
    ]


def certificates():
    return [
        first_party("ARTP-DEG-2024-CS001", "NIT-001", "National Institute of Technology",
                    "Prajwal Pawar",  # as printed on samples/first-party/degree-valid.png
                    "ARTP21CS042", "Bachelor of Technology in Computer Science & Engineering", "First Class with Distinction", "2024-07-20"),
        first_party("ARTP-DEG-2024-EC014", "NIT-001", "National Institute of Technology", "Aarav Sharma", "ARTP21EC014",
                    "Bachelor of Technology in Electronics & Communication", "First Class", "2024-07-20"),
        first_party("ARTP-REVOKED-TEST", "NIT-001", "National Institute of Technology", "Malicious Submitter", "FAKE2024X",
                    "Fabricated Engineering Degree", "Revoked", "2023-01-10",
                    status="REVOKED", is_revoked=True, revocation_reason="Academic Integrity Violation / Forged Entry"),
        first_party("ARTP-DEG-2023-ME021", "STU-001", "State Technical University", "Priya Nair", "STU19ME021",
                    "Bachelor of Engineering in Mechanical Engineering", "First Class", "2023-06-30"),
        first_party("ARTP-DEG-2025-CS118", "NIT-001", "National Institute of Technology", "Prajwal Pawar", "ARTP21CS042",
                    "Master of Technology in Data Science", "Distinction", "2025-07-18"),
        platform_record("coursera/genuine-JJ6KNU4CKGFZ.pdf", "Coursera", "JJ6KNU4CKGFZ", "Zahra Masoumi",
                        "Introduction to Front-End Development", "Feb 14, 2023"),
        platform_record("udemy/genuine-UC-10b21f28-b3f4-47ed-b524-14ec859806da.jpg", "Udemy",
                        "UC-10b21f28-b3f4-47ed-b524-14ec859806da", "Juan Mastrángelo",
                        "Angular Deep Dive Beginner to Advanced (Angular 19)"),
        platform_record("nptel/genuine-NPTEL22CS47S3319509602226232.jpg", "NPTEL", "NPTEL22CS47S3319509602226232",
                        "V DEEPASHREE", "Programming In Java", score="70%"),
        platform_record("credly/genuine-53b0a73d.pdf", "Credly", "53b0a73d-8634-4573-8bed-fbea484e9c87", "Fahad Khalid",
                        "LFC102: Inclusive Open Source Community Orientation"),
    ]


def seed_database(db):
    print("[+] Seeding MongoDB collections with verified hashes...")

    seeded_institutions = institutions()
    for inst in seeded_institutions:
        db.institutions.replace_one({"_id": inst["_id"]}, inst, upsert=True)
    print(f"    - Seeded {len(seeded_institutions)} institutions.")

    certs = certificates()
    for c in certs:
        stored = db.certificates.find_one({"cert_id": c["cert_id"]}, {"cert_hash": 1, "tx_hash": 1}) or {}
        if stored.get("cert_hash") == c["cert_hash"] and stored.get("tx_hash"):
            c["tx_hash"] = stored["tx_hash"]  # on the chain already: keep the transaction that anchored it
        db.certificates.replace_one({"cert_id": c["cert_id"]}, c, upsert=True)
    db.certificates.delete_many({"cert_id": {"$in": RETIRED_DEMO_IDS}})
    print(f"    - Seeded {len(certs)} credentials into MongoDB.")
    anchor_on_chain(db, certs)

    # Earlier lookups of the seeded records, with the verdicts the rules give them, so Analytics has history
    now = datetime.now(timezone.utc)
    cs001 = next(c for c in certs if c["cert_id"] == "ARTP-DEG-2024-CS001")
    lookups = [("id", "ARTP-DEG-2024-CS001", "VERIFIED", 52), ("id", "ARTP-REVOKED-TEST", "REVOKED", 47),
               ("qr", f"{settings.verify_base_url}/verify/ARTP-DEG-2024-EC014", "VERIFIED", 30), ("id", "ARTP-DEG-2024-XX999", "NOT_FOUND", 26),
               ("hash", cs001["cert_hash"], "VERIFIED", 9)]
    db.verification_logs.delete_many({"seeded": True})
    db.verification_logs.insert_many([
        {"query_type": kind, "query_value": value, "verdict": verdict, "source_ip": "127.0.0.1",
         "timestamp": now - timedelta(hours=hours), "seeded": True}
        for kind, value, verdict, hours in lookups
    ])
    print(f"    - Seeded {len(lookups)} earlier verification lookups.")


def anchor_on_chain(db, certs):
    """Anchors the seeded certificates that the chain does not hold yet; revoked ones are revoked on-chain too."""
    anchored = 0
    for c in certs:
        exists, is_revoked = verify_cert(c["cert_hash"])[:2]
        if not exists:
            uri = f"ipfs://artportal/{c['cert_id']}"
            tx_hash = (issue_first_party(c["cert_hash"], None, uri) if c["certificate_type"] == "FirstParty"
                       else log_third_party(c["cert_hash"], None, c["platform"].lower(), uri, c["verdict_code"]))
            db.certificates.update_one({"cert_id": c["cert_id"]}, {"$set": {"tx_hash": tx_hash}})
            anchored += 1
        if c["is_revoked"] and not is_revoked:
            revoke_certificate(c["cert_hash"])
    print(f"    - Anchored {anchored} on the blockchain ({len(certs) - anchored} were already there).")
