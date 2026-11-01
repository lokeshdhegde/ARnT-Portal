"""
API tests through FastAPI's TestClient: profiles and sign-in, institutions, the DigiLocker sandbox, OCR,
the Stop button, the error shape, and the verification endpoints the web app calls.

Needs MongoDB at MONGO_URI. The tests use a throwaway database on that server, dropped at the end, so the
application's own data is never touched.
"""
import hashlib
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
from pymongo import MongoClient
from pymongo.errors import PyMongoError

import deps
import routes_system
from auth import decode_token, hash_password
from blockchain import record_hash
from demo_data import anchor_on_chain
from certificate_renderer import render_certificate_png
from main import app
from settings import settings

TEST_DB = f"artportal_test_{secrets.token_hex(3)}"
DEMO_EMAILS = {"admin@artportal.network", "registrar@nit.edu", "student@institution.edu", "verifier@artportal.demo"}

CERTIFICATES = [{**c, "cert_hash": record_hash(c)} for c in [  # as issued: under the hash of their issued fields
    {
        "cert_id": "ARTP-DEG-2024-CS001", "university_id": "NIT-001", "institution_name": "National Institute of Technology",
        "student_name": "Student", "student_id": "ARTP21CS042",
        "course_name": "Bachelor of Technology in Computer Science & Engineering", "grade": "First Class with Distinction",
        "issue_date": "2024-07-20", "certificate_type": "FirstParty",
        "status": "ISSUED", "is_revoked": False,
    },
    {
        "cert_id": "ARTP-REVOKED-TEST", "university_id": "NIT-001", "institution_name": "National Institute of Technology",
        "student_name": "Malicious Submitter", "student_id": "FAKE2024X", "course_name": "Fabricated Engineering Degree",
        "grade": "Revoked", "issue_date": "2023-01-10", "certificate_type": "FirstParty",
        "status": "REVOKED", "is_revoked": True, "revocation_reason": "Academic Integrity Violation / Forged Entry",
    },
]]
# Accounts as the Flask version stored them; the startup converts them
FLASK_USERS = [
    {
        "name": "Legacy Registrar", "email": "registrar@legacy.edu", "passwordHash": hash_password("Legacy@123"),
        "role": "university", "institution": {"name": "Legacy College", "address": "Campus Drive"},
    },
    {
        "name": "Student User", "email": "student@institution.edu", "passwordHash": hash_password("Student@123"),
        "role": "student", "institution": {"name": "National Institute of Technology", "address": "Campus Drive"},
    },
]


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def certificate_png(cert_id):
    return render_certificate_png(
        "NATIONAL INSTITUTE OF TECHNOLOGY", "Asha Rao", "Master of Science in Data Science",
        "First Class (CGPA 8.71)", "2026-01-15", cert_id,
    )


class TestAPIEndpoints(unittest.TestCase):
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
        cls.db = deps.get_db()
        cls.addClassCleanup(cls.db.client.close)
        cls.addClassCleanup(cls.db.client.drop_database, TEST_DB)

        cls.db.certificates.insert_many([dict(c) for c in CERTIFICATES])
        anchor_on_chain(cls.db, CERTIFICATES)
        cls.db.users.insert_many([dict(u) for u in FLASK_USERS])
        cls.client = TestClient(app)
        cls.client.__enter__()  # runs the startup: Flask-era profiles converted, demo profiles created
        cls.addClassCleanup(cls.client.__exit__, None, None, None)

    def sign_in(self, email, password):
        res = self.client.post("/api/auth/login", json={"email": email, "password": password})
        self.assertEqual(res.status_code, 200, res.text)
        return res.json()

    def test_health(self):
        for path in ("/health", "/api/health"):
            res = self.client.get(path)
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.json()["status"], "ok")

    def test_docs_list_every_router_with_request_models(self):
        self.assertEqual(self.client.get("/docs").status_code, 200)
        paths = self.client.get("/openapi.json").json()["paths"]
        for path in (
            "/health", "/api/auth/register", "/api/auth/login", "/api/auth/me", "/api/auth/users",
            "/api/auth/demo-accounts", "/api/institution/list", "/api/certificate/issue", "/api/verify/evaluate",
            "/api/ocr/analyze", "/api/cross-verify/url", "/api/apisetu/fetch-and-verify", "/api/system/shutdown", "/api/system/reset",
        ):
            self.assertIn(path, paths)
        login = paths["/api/auth/login"]["post"]["requestBody"]["content"]["application/json"]["schema"]
        self.assertEqual(login["$ref"], "#/components/schemas/LoginRequest")
        self.assertFalse([p for p in paths if p.startswith("/api/template")])

    def test_demo_accounts_sign_in_with_their_profile(self):
        accounts = self.client.get("/api/auth/demo-accounts").json()["accounts"]
        self.assertEqual({a["email"] for a in accounts}, DEMO_EMAILS)
        self.assertEqual({a["role"] for a in accounts}, {"admin", "institution", "student", "verifier"})
        for account in accounts:
            signed_in = self.sign_in(account["email"], account["password"])
            self.assertEqual(signed_in["user"]["role"], account["role"])
            me = self.client.get("/api/auth/me", headers=bearer(signed_in["token"]))
            self.assertEqual(me.status_code, 200)
            self.assertEqual(me.json()["email"], account["email"])
            self.assertNotIn("passwordHash", me.json())

    def test_token_carries_the_profile(self):
        signed_in = self.sign_in("student@institution.edu", "Student@123")
        claims = decode_token(signed_in["token"])
        self.assertEqual(claims["user_id"], signed_in["user"]["id"])
        self.assertEqual(claims["role"], "student")
        self.assertEqual(claims["email"], "student@institution.edu")
        self.assertEqual(claims["name"], "Student User")
        self.assertEqual(claims["institution_name"], "National Institute of Technology")
        # The demo student (here an account the Flask version created without one) owns a seeded certificate
        self.assertEqual(claims["student_id"], "ARTP21CS042")
        self.assertIsNotNone(self.db.certificates.find_one({"student_id": claims["student_id"]}))

    def test_flask_profiles_are_converted(self):
        user = self.sign_in("registrar@legacy.edu", "Legacy@123")["user"]
        self.assertEqual(user["role"], "institution")
        self.assertEqual(user["institution_name"], "Legacy College")
        self.assertEqual(user["institution"], "Legacy College")
        stored = self.db.users.find_one({"email": "registrar@legacy.edu"})
        self.assertEqual(stored["role"], "institution")
        self.assertNotIn("institution", stored)

    def test_wrong_password_and_missing_token(self):
        res = self.client.post("/api/auth/login", json={"email": "admin@artportal.network", "password": "wrong"})
        self.assertEqual(res.status_code, 401)
        self.assertEqual(res.json(), {"error": "Invalid credentials"})
        res = self.client.post("/api/auth/login", json={"email": "nobody@example.org", "password": "Admin@123"})
        self.assertEqual(res.status_code, 401)
        res = self.client.get("/api/auth/me")
        self.assertEqual(res.status_code, 401)
        self.assertIn("error", res.json())
        self.assertEqual(self.client.get("/api/auth/me", headers=bearer("not-a-token")).status_code, 401)

    def test_register_sign_in_and_edit_profile(self):
        account = {"name": "Asha Rao", "email": " Asha.Rao@Example.org ", "password": "Secret@123", "role": "verifier"}
        res = self.client.post("/api/auth/register", json=account)
        self.assertEqual(res.status_code, 201, res.text)
        self.assertEqual(res.json()["user"]["email"], "asha.rao@example.org")
        res = self.client.post("/api/auth/register", json={**account, "email": "asha.rao@example.org"})
        self.assertEqual(res.status_code, 409)
        self.assertEqual(res.json(), {"error": "Email already registered"})

        token = self.sign_in("ASHA.RAO@example.org", "Secret@123")["token"]
        wallet = "0x" + "ab" * 20
        res = self.client.patch("/api/auth/me", headers=bearer(token), json={"name": "Asha R.", "institution_name": "Acme Hiring", "wallet": wallet})
        self.assertEqual(res.status_code, 200, res.text)
        user = res.json()["user"]
        self.assertEqual((user["name"], user["institution_name"], user["wallet"]), ("Asha R.", "Acme Hiring", wallet))
        self.assertEqual(decode_token(res.json()["token"])["institution_name"], "Acme Hiring")

        # An empty value clears an optional field; a field left out or null stays as it is
        res = self.client.patch("/api/auth/me", headers=bearer(token), json={"wallet": "", "name": None})
        self.assertEqual(res.status_code, 200, res.text)
        self.assertIsNone(res.json()["user"]["wallet"])
        self.assertEqual(res.json()["user"]["name"], "Asha R.")
        self.assertEqual(res.json()["user"]["institution_name"], "Acme Hiring")

        res = self.client.patch("/api/auth/me", headers=bearer(token), json={"wallet": "not-a-wallet"})
        self.assertEqual(res.status_code, 422)
        self.assertIn("wallet", res.json()["error"])
        self.assertEqual(self.client.patch("/api/auth/me", json={"name": "Nobody"}).status_code, 401)

    def test_register_rules(self):
        account = {"name": "Someone", "email": "someone@example.org", "password": "Secret@123"}
        self.assertEqual(self.client.post("/api/auth/register", json={**account, "role": "admin"}).status_code, 422)
        res = self.client.post("/api/auth/register", json={**account, "role": "institution"})
        self.assertEqual(res.status_code, 422)
        self.assertIn("institution_name", res.json()["error"])
        self.assertEqual(self.client.post("/api/auth/register", json={**account, "password": "short"}).status_code, 422)
        self.assertEqual(self.client.post("/api/auth/register", json={**account, "email": "no-at-sign"}).status_code, 422)
        # The Flask-era name for an institution is still accepted
        res = self.client.post("/api/auth/register", json={**account, "role": "university", "institution_name": "Someone College"})
        self.assertEqual(res.status_code, 201, res.text)
        self.assertEqual(res.json()["user"]["role"], "institution")

    def test_user_list_is_admin_only(self):
        self.assertEqual(self.client.get("/api/auth/users").status_code, 401)
        student = self.sign_in("student@institution.edu", "Student@123")["token"]
        res = self.client.get("/api/auth/users", headers=bearer(student))
        self.assertEqual(res.status_code, 403)
        self.assertIn("error", res.json())
        admin = self.sign_in("admin@artportal.network", "Admin@123")["token"]
        res = self.client.get("/api/auth/users", headers=bearer(admin))
        self.assertEqual(res.status_code, 200)
        users = res.json()["users"]
        self.assertTrue(DEMO_EMAILS <= {u["email"] for u in users})
        self.assertFalse([u for u in users if "passwordHash" in u])

    def test_institutions(self):
        for path in ("/api/institution/list", "/api/institutions/list", "/api/institution/"):
            res = self.client.get(path)
            self.assertEqual(res.status_code, 200, path)
        institutions = {i["name"]: i for i in res.json()["institutions"]}
        nit = institutions["National Institute of Technology"]
        self.assertEqual((nit["credentials_count"], nit["students_count"]), (2, 2))
        self.assertEqual(nit["official_email"], "registrar@nit.edu")
        self.assertEqual(institutions["Legacy College"]["credentials_count"], 0)

    def test_digilocker_sandbox_flow(self):
        authorization = self.client.get("/api/apisetu/authorize").json()
        self.assertIn(f"state={authorization['state']}", authorization["authorization_url"])
        exchange = {"code": authorization["simulation"]["demo_auth_code"], "state": authorization["state"]}
        res = self.client.post("/api/apisetu/token", json=exchange)
        self.assertEqual(res.status_code, 200)
        sandbox = bearer(res.json()["access_token"])
        self.assertEqual(self.client.post("/api/apisetu/token", json=exchange).status_code, 400)  # a code is used once
        forged = {"code": "SANDBOX_CODE_FORGED", "state": self.client.get("/api/apisetu/authorize").json()["state"]}
        self.assertEqual(self.client.post("/api/apisetu/token", json=forged).status_code, 400)

        self.assertEqual(self.client.get("/api/apisetu/documents").status_code, 401)
        documents = self.client.get("/api/apisetu/documents", headers=sandbox).json()["documents"]
        self.assertIn("ARTP-DEG-2024-CS042", {d["doc_id"] for d in documents})
        for _ in range(2):  # a document fetched again is not logged on the chain twice
            res = self.client.post("/api/apisetu/fetch-and-verify", headers=sandbox, json={"doc_id": "ARTP-DEG-2024-CS042"})
            self.assertEqual(res.status_code, 200, res.text)
            self.assertEqual(res.json()["verdict"], "VERIFIED")
            self.assertEqual(res.json()["document"]["student_name"], "Student")
        res = self.client.post("/api/apisetu/fetch-and-verify", headers=sandbox, json={"doc_id": "NO-SUCH-DOC"})
        self.assertEqual(res.status_code, 404)

    def test_ocr_analyze(self):
        png = certificate_png("ARTP-DEG-2026-OCR001")
        res = self.client.post("/api/ocr/analyze", files={"file": ("certificate.png", png, "image/png")})
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["doc_hash"], "0x" + hashlib.sha256(png).hexdigest())
        self.assertEqual(res.json()["extracted_fields"]["cert_id"], "ARTP-DEG-2026-OCR001")
        res = self.client.post("/api/ocr/analyze", files={"file": ("empty.png", b"", "image/png")})
        self.assertEqual(res.status_code, 400)
        res = self.client.post("/api/ocr/analyze")
        self.assertEqual(res.status_code, 422)
        self.assertIn("file", res.json()["error"])

    def test_shutdown_only_from_this_machine(self):
        with mock.patch.object(routes_system, "listening_processes", return_value=[]) as find_services, \
                mock.patch.object(routes_system.threading, "Timer") as exit_timer:
            res = self.client.post("/api/system/shutdown")  # TestClient's address is not this machine's
            self.assertEqual(res.status_code, 403)
            self.assertIn("error", res.json())
            find_services.assert_not_called()

            res = TestClient(app, client=("127.0.0.1", 50000)).post("/api/system/shutdown")
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.json()["api"], "stopping")
            exit_timer.assert_called_once()

    def test_issuing_needs_an_institution_profile(self):
        certificate = {"student_name": "Asha Rao", "student_id": "T-100", "course_name": "MSc Data Science",
                       "grade": "A", "issue_date": "2026-01-15"}
        res = self.client.post("/api/certificate/issue", json=certificate)
        self.assertEqual(res.status_code, 401)
        self.assertIn("error", res.json())
        student = self.sign_in("student@institution.edu", "Student@123")["token"]
        self.assertEqual(self.client.post("/api/certificate/issue", json=certificate, headers=bearer(student)).status_code, 403)

    def test_issued_certificate_cannot_change_unnoticed(self):
        registrar = bearer(self.sign_in("registrar@nit.edu", "Registrar@123")["token"])
        certificate = {"student_name": "Asha Rao", "student_id": "T-101", "course_name": "MSc Data Science", "grade": "A",
                       "issue_date": "2026-01-15"}
        cert_id = self.client.post("/api/certificate/issue", json=certificate, headers=registrar).json()["cert_id"]
        self.assertEqual(self.client.get(f"/api/verify/id/{cert_id}").json()["rule"], "record.anchored")

        # what the certificate says is anchored on the chain: the API refuses to change it, other metadata may change
        res = self.client.patch(f"/api/certificates/{cert_id}", json={"student_name": "Rohan Rao"}, headers=registrar)
        self.assertEqual(res.status_code, 409)
        res = self.client.patch(f"/api/certificates/{cert_id}", json={**certificate, "institution_name": "NIT"}, headers=registrar)
        self.assertEqual(res.status_code, 200, res.text)

        # a change made in the database itself no longer matches the chain
        self.db.certificates.update_one({"cert_id": cert_id}, {"$set": {"student_name": "Rohan Rao"}})
        result = self.client.get(f"/api/verify/id/{cert_id}").json()
        self.assertEqual((result["verdict"], result["rule"]), ("SUSPICIOUS", "record.altered"))
        # and a record put straight into the database, never issued, is not on the chain
        planted = {**CERTIFICATES[0], "cert_id": "ARTP-DEG-2026-PLANTD"}
        self.db.certificates.insert_one({**planted, "cert_hash": record_hash(planted)})
        self.assertEqual(self.client.get("/api/verify/id/ARTP-DEG-2026-PLANTD").json()["rule"], "record.unanchored")

    def test_public_stats(self):
        res = self.client.get("/api/verify/stats")
        self.assertEqual(res.status_code, 200)
        for key in ("total_issued_certificates", "successful_verifications", "registered_institutions"):
            self.assertIn(key, res.json())

    def test_verify_by_id(self):
        res = self.client.get("/api/verify/id/ARTP-DEG-2024-CS001")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["verdict"], "VERIFIED")
        self.assertEqual(res.json()["certificate"]["student_name"], "Student")
        res = self.client.get("/api/verify/id/NON-EXISTENT-ID-999")
        self.assertEqual(res.status_code, 404)
        self.assertEqual(res.json()["verdict"], "NOT_FOUND")
        self.assertEqual(self.client.get("/api/verify/id/ARTP-REVOKED-TEST").json()["verdict"], "REVOKED")

    def test_qr_code_image(self):
        res = self.client.get("/api/verify/qr/ARTP-DEG-2024-CS001")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers["content-type"], "image/png")
        self.assertGreater(len(res.content), 100)

    def test_evaluate_upload(self):
        png = certificate_png("ARTP-DEG-2024-CS001")
        res = self.client.post("/api/verify/evaluate", files={"file": ("degree.png", png, "image/png")})
        self.assertEqual(res.status_code, 200, res.text)
        for key in ("verdict", "rule", "doc_hash", "confidence_score"):
            self.assertIn(key, res.json())


if __name__ == "__main__":
    unittest.main()
