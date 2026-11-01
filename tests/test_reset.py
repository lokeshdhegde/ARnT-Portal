"""
The Reset button (POST /api/system/reset): everything created since setup goes, the seeded data stays, on the
database and on the blockchain.

Needs MongoDB at MONGO_URI. Like test_user_scenarios, it uses a throwaway database on that server, dropped at the
end, and a temporary chain directory, so the application's own data and chain are never touched.
"""
import os
import hashlib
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

import blockchain
import demo_data
import deps
from main import app
from settings import settings

TEST_DB = f"artportal_test_{secrets.token_hex(3)}"

CERTIFICATE = {
    "student_name": "Asha Rao",
    "student_id": "T-100",
    "course_name": "Master of Science in Data Science",
    "grade": "First Class (CGPA 8.71)",
    "issue_date": "2026-01-15",
}
VISITOR = {"name": "Demo Visitor", "email": "visitor@example.com", "password": "Visitor@123", "role": "verifier"}


class TestReset(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        demo_patch = mock.patch.object(settings, "demo_data_enabled", True)
        demo_patch.start()
        cls.addClassCleanup(demo_patch.stop)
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
        cls.client = TestClient(app, client=("127.0.0.1", 50000))  # this machine, where the Reset button works
        cls.client.__enter__()  # runs the startup, which creates the demo profiles
        cls.addClassCleanup(cls.client.__exit__, None, None, None)
        # Reset behavior needs deterministic file hashes, not personal sample certificates.
        fixture_hashes = mock.patch("demo_data.file_hash", side_effect=lambda path:
            "0x" + hashlib.sha256(("reset-test-fixture:" + path.name).encode()).hexdigest())
        fixture_hashes.start()
        cls.addClassCleanup(fixture_hashes.stop)
        demo_data.seed_database(cls.db)

    def sign_in(self, email, password):
        return self.client.post("/api/auth/login", json={"email": email, "password": password})

    def test_reset_keeps_only_the_seeded_data(self):
        institution = next(a for a in self.client.get("/api/auth/demo-accounts").json()["accounts"] if a["role"] == "institution")
        session = {"Authorization": f"Bearer {self.sign_in(institution['email'], institution['password']).json()['token']}"}
        issued = self.client.post("/api/certificate/issue", json=CERTIFICATE, headers=session).json()
        self.assertTrue(blockchain.verify_cert(issued["cert_hash"])[0])
        self.assertEqual(self.client.get(f"/api/verify/id/{issued['cert_id']}").json()["verdict"], "VERIFIED")
        self.assertEqual(self.client.post("/api/auth/register", json=VISITOR).status_code, 201)
        # a second record under a seeded certificate's ID (as earlier versions stored each verified file)
        self.db.certificates.insert_one({"cert_id": "ARTP-DEG-2024-CS001", "cert_hash": "0x" + "ab" * 32, "status": "VERIFIED"})

        res = self.client.post("/api/system/reset")
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual((res.json()["removed"]["certificates"], res.json()["removed"]["users"]), (2, 1))
        self.assertEqual(self.db.verification_logs.count_documents({"seeded": {"$ne": True}}), 0)

        seeded = demo_data.certificates()
        self.assertEqual(sorted(self.db.certificates.distinct("cert_id")), sorted(c["cert_id"] for c in seeded))
        self.assertEqual(self.db.certificates.count_documents({}), len(seeded))
        self.assertEqual([tuple(blockchain.verify_cert(c["cert_hash"])[:2]) for c in seeded],
                         [(True, c["is_revoked"]) for c in seeded])
        self.assertFalse(blockchain.verify_cert(issued["cert_hash"])[0])
        self.assertEqual(self.client.get(f"/api/verify/id/{issued['cert_id']}").status_code, 404)
        self.assertEqual(self.client.get("/api/verify/id/ARTP-DEG-2024-CS001").json()["verdict"], "VERIFIED")

        self.assertEqual(self.sign_in(VISITOR["email"], VISITOR["password"]).status_code, 401)
        self.assertEqual(self.client.get("/api/auth/me", headers=session).status_code, 200)  # the demo profile stays signed in

    def test_reset_disabled_preserves_records(self):
        before = list(self.db.certificates.find())
        with mock.patch.object(settings, "demo_data_enabled", False):
            response = self.client.post("/api/system/reset")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(list(self.db.certificates.find()), before)

    def test_reset_only_from_this_machine(self):
        res = TestClient(app).post("/api/system/reset")  # TestClient's own address is not this machine's
        self.assertEqual(res.status_code, 403)


if __name__ == "__main__":
    unittest.main()
