"""
User scenarios through the API (FastAPI TestClient): an institution issues, revokes and edits certificates;
anyone verifies them by ID, hash, uploaded document or QR code; a student sees their vault.

Needs MongoDB at MONGO_URI. The tests use a throwaway database on that server, dropped at the end, so the
application's own data is never touched; the app's startup creates the demo profiles they sign in with.
test_scan_qr_platform_link also reaches credly.com.
"""
import io
import os
import secrets
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import urlsplit, urlunsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))
os.environ.setdefault("CHAIN_DIR", tempfile.mkdtemp(prefix="artportal-test-chain-"))  # tests never touch the app's own chain

from fastapi.testclient import TestClient
from PIL import Image
from pymongo import MongoClient
from pymongo.errors import PyMongoError

import deps
import official_records
from certificate_renderer import render_certificate_png
from main import app
from settings import settings

TEST_DB = f"artportal_test_{secrets.token_hex(3)}"

CREDLY_BADGE = "https://www.credly.com/badges/53b0a73d-8634-4573-8bed-fbea484e9c87"  # a public Linux Foundation badge
CERTIFICATE = {
    "student_name": "Asha Rao",
    "student_id": "T-100",
    "course_name": "Master of Science in Data Science",
    "grade": "First Class (CGPA 8.71)",
    "issue_date": "2026-01-15",
}


def encode(image: Image.Image, fmt="PNG", **options) -> bytes:
    buf = io.BytesIO()
    image.save(buf, fmt, **options)
    return buf.getvalue()


class TestUserScenarios(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        test_uri = urlunsplit(urlsplit(settings.mongo_uri)._replace(path=f"/{TEST_DB}"))
        try:
            with MongoClient(test_uri, serverSelectionTimeoutMS=2000) as probe:
                probe.admin.command("ping")
        except PyMongoError:
            raise unittest.SkipTest("needs MongoDB (MONGO_URI)")

        uri_patch = mock.patch.object(settings, "mongo_uri", test_uri)
        uri_patch.start()
        cls.addClassCleanup(uri_patch.stop)
        deps.mongo_client.cache_clear()
        cls.addClassCleanup(deps.mongo_client.cache_clear)
        mongo = deps.get_db().client
        cls.addClassCleanup(mongo.close)
        cls.addClassCleanup(mongo.drop_database, TEST_DB)
        cls.client = TestClient(app)
        cls.client.__enter__()  # runs the startup, which creates the demo profiles
        cls.addClassCleanup(cls.client.__exit__, None, None, None)
        cls.accounts = {a["role"]: a for a in cls.client.get("/api/auth/demo-accounts").json()["accounts"]}
        cls.institution, cls.institution_profile = cls.sign_in("institution")
        cls.student, cls.student_profile = cls.sign_in("student")

    @classmethod
    def sign_in(cls, role):
        account = cls.accounts[role]
        res = cls.client.post("/api/auth/login", json={"email": account["email"], "password": account["password"]})
        assert res.status_code == 200, res.text
        return {"Authorization": f"Bearer {res.json()['token']}"}, res.json()["user"]

    def issue(self, **fields) -> dict:
        res = self.client.post("/api/certificate/issue", json={**CERTIFICATE, **fields}, headers=self.institution)
        self.assertEqual(res.status_code, 201, res.text)
        return res.json()

    def certificate_image(self, cert_id) -> bytes:
        res = self.client.get(f"/api/certificate/{cert_id}/image")
        self.assertEqual((res.status_code, res.headers["content-type"]), (200, "image/png"))
        return res.content

    def evaluate(self, file_bytes, filename):
        res = self.client.post("/api/verify/evaluate", files={"file": (filename, file_bytes)}, data={"engine": "rapidocr"})
        self.assertEqual(res.status_code, 200, res.text)
        return res.json()

    def scan(self, **request):
        return self.client.post("/api/verify/scan-qr", **request)

    def test_issuing_needs_an_institution_profile(self):
        self.assertEqual(self.client.post("/api/certificate/issue", json=CERTIFICATE).status_code, 401)
        self.assertEqual(self.client.post("/api/certificate/issue", json=CERTIFICATE, headers=self.student).status_code, 403)

    def test_issue_and_verify_by_id(self):
        issued = self.issue()
        cert_id = issued["cert_id"]
        # The certificate carries the signed-in institution, not a fixed one
        self.assertEqual(issued["certificate"]["university_id"], self.institution_profile["id"])
        self.assertEqual(issued["certificate"]["institution_name"], self.institution_profile["institution_name"])
        self.assertEqual(issued["verification_url"], f"{settings.verify_base_url}/verify/{cert_id}")

        res = self.client.get(f"/api/verify/id/{cert_id}")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["verdict"], "VERIFIED")
        self.assertTrue(res.json()["rule"].startswith("record."))
        self.assertEqual(res.json()["certificate"]["student_name"], "Asha Rao")

    def test_verify_unknown_id(self):
        res = self.client.get("/api/verify/id/ARTP-DEG-2026-NOSUCH")
        self.assertEqual(res.status_code, 404)
        self.assertEqual((res.json()["verdict"], res.json()["rule"]), ("NOT_FOUND", "lookup.id_not_found"))

    def test_verify_by_hash(self):
        issued = self.issue()
        res = self.client.post("/api/verify/hash", json={"hash": issued["cert_hash"]})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["verdict"], "VERIFIED")
        self.assertEqual(res.json()["certificate"]["cert_id"], issued["cert_id"])

        res = self.client.post("/api/verify/hash", json={"hash": "0x" + "0" * 64})
        self.assertEqual((res.json()["verdict"], res.json()["rule"]), ("NOT_FOUND", "lookup.hash_not_found"))

    def test_revoke(self):
        cert_id = self.issue()["cert_id"]
        res = self.client.post("/api/certificate/revoke", json={"cert_id": cert_id, "reason": "Academic disciplinary action"}, headers=self.institution)
        self.assertEqual(res.status_code, 200, res.text)
        self.assertTrue(res.json()["success"])

        res = self.client.get(f"/api/verify/id/{cert_id}")
        self.assertEqual((res.json()["verdict"], res.json()["rule"]), ("REVOKED", "record.revoked"))
        self.assertIn("Academic disciplinary action", res.json()["message"])

    def test_upload_issued_certificate(self):
        issued = self.issue()
        result = self.evaluate(self.certificate_image(issued["cert_id"]), f"{issued['cert_id']}.png")
        self.assertEqual(result["verdict"], "VERIFIED", result.get("details"))
        self.assertTrue(result["comparison"]["candidate_name"]["match"])

    def test_upload_certificate_with_edited_grade(self):
        issued = self.issue()
        cert_id = issued["cert_id"]
        forged = render_certificate_png(
            self.institution_profile["institution_name"].upper(), CERTIFICATE["student_name"], CERTIFICATE["course_name"],
            "First Class with Distinction (CGPA 9.99)", CERTIFICATE["issue_date"], cert_id, verify_url=issued["verification_url"],
        )
        result = self.evaluate(forged, "mine.png")
        self.assertEqual((result["verdict"], result["rule"]), ("SUSPICIOUS", "registry.field_mismatch"))
        self.assertTrue(any(a.startswith("Grade") for a in result["anomalies"]))

    def test_student_vault(self):
        mine = self.issue(student_id=self.student_profile["student_id"])["cert_id"]
        by_email = self.issue(student_id="OTHER-ID", student_email=self.student_profile["email"].upper())["cert_id"]
        not_mine = self.issue(student_id="SOMEONE-ELSE")["cert_id"]

        res = self.client.get("/api/certificate/vault", headers=self.student)
        self.assertEqual(res.status_code, 200)
        ids = {c["id"] for c in res.json()["credentials"]}
        self.assertTrue({mine, by_email} <= ids)
        self.assertNotIn(not_mine, ids)
        self.assertEqual(self.client.get("/api/certificate/vault").status_code, 401)
        self.assertEqual(self.client.get("/api/certificate/vault", headers=self.institution).status_code, 403)

    def test_editing_records_needs_an_institution_profile(self):
        cert_id = self.issue()["cert_id"]
        self.assertEqual(self.client.patch(f"/api/certificates/{cert_id}", json={"grade": "A"}).status_code, 401)
        self.assertEqual(self.client.delete(f"/api/certificates/{cert_id}", headers=self.student).status_code, 403)
        res = self.client.patch(f"/api/certificates/{cert_id}", json={"institution_name": "NIT"}, headers=self.institution)
        self.assertEqual((res.status_code, res.json()["certificate"]["institution_name"]), (200, "NIT"))
        # the grade is part of what was anchored at issue
        self.assertEqual(self.client.patch(f"/api/certificates/{cert_id}", json={"grade": "A"}, headers=self.institution).status_code, 409)
        self.assertEqual(self.client.delete(f"/api/certificates/{cert_id}", headers=self.institution).status_code, 200)
        self.assertEqual(self.client.get(f"/api/verify/id/{cert_id}").status_code, 404)

    def test_scan_qr_of_issued_certificate(self):
        issued = self.issue()
        res = self.scan(files={"file": ("certificate.png", self.certificate_image(issued["cert_id"]))})
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["verdict"], "VERIFIED")
        self.assertEqual(res.json()["certificate"]["cert_id"], issued["cert_id"])
        self.assertEqual(res.json()["qr_payload"], issued["verification_url"])

    def test_scan_qr_phone_photo(self):
        issued = self.issue()
        certificate = Image.open(io.BytesIO(self.certificate_image(issued["cert_id"]))).convert("RGB")
        # A hand-held phone shot: slightly rotated, smaller, JPEG-compressed
        photo = certificate.rotate(7, expand=True, fillcolor=(90, 90, 90)).resize((780, 560))
        res = self.scan(files={"file": ("photo.jpg", encode(photo, "JPEG", quality=70))})
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["certificate"]["cert_id"], issued["cert_id"])

    def test_scan_qr_payloads(self):
        cert_id = self.issue()["cert_id"]
        res = self.scan(json={"payload": cert_id})
        self.assertEqual((res.status_code, res.json()["verdict"], res.json()["qr_payload"]), (200, "VERIFIED", cert_id))

        res = self.scan(json={"payload": f"{settings.verify_base_url}/verify/ARTP-DEG-2026-NOSUCH"})
        self.assertEqual((res.status_code, res.json()["verdict"]), (404, "NOT_FOUND"))

        res = self.scan(json={"payload": "WIFI:S:cafe;T:WPA;P:secret;;"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual((res.json()["verdict"], res.json()["rule"], res.json()["qr_payload"]), ("UNVERIFIED", "qr.unrecognized", "WIFI:S:cafe;T:WPA;P:secret;;"))

    def test_scan_without_qr_code(self):
        blank = encode(Image.new("RGB", (640, 480), "white"))
        res = self.scan(files={"file": ("blank.png", blank)})
        self.assertEqual(res.status_code, 422)
        self.assertIn("No QR code", res.json()["error"])

        res = self.scan(files={"file": ("notes.txt", b"not an image")})
        self.assertEqual((res.status_code, res.json()["error"]), (422, "Could not read this file as an image or PDF."))

    def test_scan_qr_platform_link(self):
        res = self.scan(json={"payload": CREDLY_BADGE})
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual((res.json()["verdict"], res.json()["rule"]), ("VERIFIED", "platform.link_only"))
        owner = res.json()["scraped_data"]["student_name"]
        self.assertTrue(owner)
        self.assertIn(owner, res.json()["reason"])  # the badge holder's name, to compare with the candidate's

    @mock.patch("cross_verifier.fetch_official_record", lambda platform, cert_id, engine: official_records.record(
        "FOUND", f"https://ude.my/{cert_id}", "Udemy", "Student", "Ethereum and Solidity: The Complete Developer's Guide"))
    def test_platform_record_match(self):
        res = self.client.post("/api/cross-verify/verify", json={
            "platform": "Udemy",
            "cert_id": "UC-7f312d02-957e-4359-ad6b-c7b75724d1ea",
            "student_name": "Student",
            "course_name": "Ethereum and Solidity: The Complete Developer's Guide",
        })
        self.assertEqual(res.status_code, 200, res.text)
        verification = res.json()["verification"]
        self.assertEqual((verification["verdict"], verification["verdict_code"]), ("VERIFIED", 1))
        self.assertGreaterEqual(verification["match_score"], 0.90)

    @mock.patch("cross_verifier.fetch_official_record", lambda platform, cert_id, engine: official_records.record(
        "FOUND", f"https://ude.my/{cert_id}", "Udemy", "Student", "Ethereum and Solidity: The Complete Developer's Guide"))
    def test_only_a_stored_record_can_be_opened(self):
        """Every upload is stored; unconfirmed claims have their own ID and cannot overwrite an issuer record."""
        cert_id = "UC-7f312d02-957e-4359-ad6b-c7b75724d1ea"
        for name, verdict in (("Rohan Iyer", "FORGED"), ("Student", "VERIFIED")):
            reading = {"engine": "rapidocr", "fallbacks": [], "platform": "Udemy", "extracted_fields": {
                "name": name, "course": "Ethereum and Solidity: The Complete Developer's Guide", "cert_id": cert_id}}
            with mock.patch("decision_engine.extract_document", lambda engine, file_bytes, filename: reading):
                result = self.evaluate(secrets.token_bytes(64), "udemy.jpg")
            self.assertEqual((result["verdict"], result["saved_to_db"]), (verdict, True))
            self.assertEqual(self.client.get(f"/api/verify/id/{result['record_id']}").status_code, 200)
            if verdict == "VERIFIED":
                self.assertEqual(result["record_id"], cert_id)
            else:
                self.assertTrue(result["record_id"].startswith("UPLOAD-"))
                self.assertEqual(self.client.get(f"/api/verify/id/{cert_id}").status_code, 404)

    @mock.patch("cross_verifier.fetch_official_record", lambda platform, cert_id, engine: official_records.record(
        "FOUND", official_records.public_page(platform, cert_id), "Udemy", "Student", "Ethereum and Solidity: The Complete Developer's Guide"))
    def test_every_confirmed_file_of_a_certificate_is_one_record(self):
        cert_id = "UC-ad94982d-38a5-40b0-9056-74645ccdf276"
        reading = {"engine": "rapidocr", "fallbacks": [], "platform": "Udemy", "extracted_fields": {
            "name": "Student", "course": "Ethereum and Solidity: The Complete Developer's Guide", "cert_id": cert_id}}
        files = [secrets.token_bytes(64), secrets.token_bytes(64)]  # e.g. the certificate's PDF and a phone photo of it
        with mock.patch("decision_engine.extract_document", lambda engine, file_bytes, filename: reading):
            for data in files:
                self.assertEqual(self.evaluate(data, "udemy.jpg")["rule"], "platform.match")
        self.assertEqual(len(self.client.get("/api/certificate/records", params={"q": cert_id}).json()["records"]), 1)
        again = self.evaluate(files[1], "photo.jpg")  # known by its hash: no reading, no request to the platform
        self.assertEqual((again["verdict"], again["rule"]), ("VERIFIED", "record.anchored"))
        lookup = self.client.get(f"/api/verify/id/{cert_id}").json()
        self.assertEqual((lookup["certificate"]["platform"], lookup["verification_link_opened"]),
                         ("Udemy", f"https://www.udemy.com/certificate/{cert_id}/"))


if __name__ == "__main__":
    unittest.main()
