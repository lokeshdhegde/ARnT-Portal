"""Institution portfolio links: real API behavior with disposable MongoDB data only."""
import copy
import os
import secrets
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import urlsplit, urlunsplit

API_DIR = Path(__file__).resolve().parents[1] / "apps/api"
# The temporary review tree contains changed modules; reuse installed application
# dependencies until this test is copied into the complete project.
sys.path.insert(0, str(API_DIR))
os.environ.setdefault("CHAIN_DIR", tempfile.mkdtemp(prefix="artportal-assignment-test-chain-"))

from fastapi.testclient import TestClient
from pymongo import MongoClient
from pymongo.errors import PyMongoError

import deps
from auth import generate_token
from blockchain import record_hash
from decision_engine import cache_third_party
from main import app
from settings import settings


def bearer(user_id="college-a", role="institution", **extra):
    return {"Authorization": "Bearer " + generate_token({
        "user_id": user_id, "role": role, "email": user_id + "@example.edu",
        "name": "Registrar", "institution_name": "Shared College", **extra,
    })}


class InstitutionAssignmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        name = "artportal_assignment_test_" + secrets.token_hex(6)
        uri = urlunsplit(urlsplit(settings.mongo_uri)._replace(path="/" + name))
        connection = MongoClient(uri, serverSelectionTimeoutMS=2000)
        try:
            connection.admin.command("ping")
        except PyMongoError:
            connection.close()
            raise unittest.SkipTest("MongoDB required")
        cls.db = connection.get_default_database()
        cls.addClassCleanup(connection.close)
        cls.addClassCleanup(connection.drop_database, name)
        app.dependency_overrides[deps.get_db] = lambda: cls.db
        cls.addClassCleanup(app.dependency_overrides.pop, deps.get_db)
        cls.client = TestClient(app)

    def setUp(self):
        for collection in self.db.list_collection_names():
            self.db[collection].delete_many({})
        self.db.users.insert_many([
            {"_id": "college-a", "role": "institution", "email": "college-a@example.edu", "institution_name": "Shared College"},
            {"_id": "college-b", "role": "institution", "email": "college-b@example.edu", "institution_name": "Shared College"},
            {"_id": "not-an-institution", "role": "student", "email": "student@example.edu", "institution_name": "Not an institution"},
        ])
        self.db.institutions.insert_many([
            {"_id": "LEGACY-A", "name": "Shared College", "admin_email": "college-a@example.edu"},
            {"_id": "REGISTRY-ONLY", "name": "Registered Academy", "admin_email": "registrar@registered.edu"},
        ])
        chain = mock.patch("institution_membership.blockchain_info_for", return_value={
            "exists_on_chain": True, "is_revoked": False, "on_chain_verdict": 1, "status": "CONFIRMED",
        })
        chain.start()
        self.addCleanup(chain.stop)

    def external(self, name="Asha Rao", status="VERIFIED", **changes):
        suffix = secrets.token_hex(5)
        record = {
            "cert_id": "EXTERNAL-" + suffix, "cert_hash": "0x" + secrets.token_hex(32),
            "certificate_type": "ThirdParty", "student_name": name, "course_name": "Data Science",
            "institution_name": "Original Platform", "platform": "Coursera", "status": status,
            "is_revoked": False, "verification_scope": "document", "rule": "platform.match",
            "verification_policy_version": 2, "record_origin": "upload", "issue_date": "2026-10-31",
            "tx_hash": "0x" + secrets.token_hex(32), "document_hashes": [], **changes,
        }
        self.db.certificates.insert_one(record)
        return record

    def native(self, student_id="ST-001", name="Asha Rao", owner="college-a", **changes):
        record = {
            "cert_id": "ARTP-DEG-2026-" + secrets.token_hex(3).upper(), "university_id": owner,
            "certificate_type": "FirstParty", "student_name": name, "student_id": student_id,
            "course_name": "Institution Course", "institution_name": "Shared College",
            "grade": "A", "issue_date": "2026-10-31", "status": "ISSUED", "is_revoked": False, **changes,
        }
        record["cert_hash"] = record_hash(record)
        self.db.certificates.insert_one(record)
        return record

    def assign(self, record, institution="college-a", student_id=None, headers=None, identifier=None):
        body = {"institution_id": institution}
        if student_id is not None:
            body["student_id"] = student_id
        return self.client.post("/api/certificate/" + (identifier or record["cert_id"]) + "/institution",
                                json=body, headers=headers or bearer())

    def groups(self, headers=None):
        response = self.client.get("/api/institution/students", headers=headers or bearer())
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def detail(self, group, headers=None):
        response = self.client.get("/api/institution/students/" + group["key"], headers=headers or bearer())
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["student"]

    def test_options_use_registered_ids_and_preserve_same_name_institutions(self):
        self.external()  # An issuer on a certificate is not automatically an assignable institution.
        response = self.client.get("/api/institution/assignment-options", headers=bearer("admin", "admin"))
        self.assertEqual(response.status_code, 200, response.text)
        options = response.json()["institutions"]
        self.assertEqual({option["id"] for option in options}, {"college-a", "college-b", "REGISTRY-ONLY"})
        self.assertEqual(len([option for option in options if option["name"] == "Shared College"]), 2)
        self.assertTrue(all(option["id"] and option["official_email"] for option in options))
        response = self.client.get("/api/institution/assignment-options", headers=bearer())
        self.assertEqual([option["id"] for option in response.json()["institutions"]], ["college-a"])
        response = self.client.get("/api/institution/assignment-options", headers=bearer("college-b"))
        self.assertEqual([option["id"] for option in response.json()["institutions"]], ["college-b"])

    def test_assignment_permissions_and_target_validation(self):
        certificate = self.external()
        path = "/api/certificate/" + certificate["cert_id"] + "/institution"
        self.assertEqual(self.client.post(path, json={"institution_id": "college-a"}).status_code, 401)
        self.assertEqual(self.client.get("/api/institution/assignment-options").status_code, 401)
        for role in ("student", "verifier"):
            auth = bearer(role, role)
            self.assertEqual(self.client.post(path, json={"institution_id": "college-a"}, headers=auth).status_code, 403)
            self.assertEqual(self.client.get("/api/institution/assignment-options", headers=auth).status_code, 403)
        for institution in ("college-b", "Original Platform", "not-an-institution", "does-not-exist"):
            self.assertEqual(self.assign(certificate, institution).status_code, 403)
        response = self.assign(certificate, "college-b", headers=bearer("admin", "admin"))
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.db.institution_certificate_links.count_documents({}), 1)

    def test_assignment_is_idempotent_and_never_changes_the_original_certificate(self):
        certificate = self.external()
        before = copy.deepcopy(certificate)
        for _ in range(2):
            response = self.assign(certificate)
            self.assertEqual(response.status_code, 200, response.text)
            result = response.json()
            self.assertTrue(result["success"])
            self.assertEqual(result["student_name"], "Asha Rao")
            self.assertEqual(result["institution"]["id"], "college-a")
            self.assertEqual(result["certificate"]["institution_name"], "Original Platform")
            self.assertEqual([{key: assignment[key] for key in ("institution_id", "institution_name")}
                              for assignment in result["certificate"]["institution_assignments"]], [
                {"institution_id": "college-a", "institution_name": "Shared College"},
            ])
        self.assertEqual(self.db.certificates.find_one({"_id": certificate["_id"]}), before)
        self.assertEqual(self.db.certificates.count_documents({}), 1)
        self.assertEqual(self.db.institution_certificate_links.count_documents({}), 1)
        self.assertEqual(self.groups()["total_certificates"], 1)

    def test_assignment_can_resolve_certificate_hash_and_missing_certificate_is_404(self):
        certificate = self.external()
        response = self.assign(certificate, identifier=certificate["cert_hash"])
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["certificate"]["cert_id"], certificate["cert_id"])
        self.assertEqual(self.assign(certificate, identifier="DOES-NOT-EXIST").status_code, 404)

    def test_only_currently_verified_non_revoked_documents_can_be_assigned(self):
        for status in ("UNVERIFIED", "SUSPICIOUS", "FORGED", "FAKE", "NOT_FOUND", "REVOKED"):
            with self.subTest(status=status):
                response = self.assign(self.external(status=status))
                self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(self.assign(self.external(is_revoked=True)).status_code, 409)
        certificate = self.external()
        with mock.patch("institution_membership.blockchain_info_for", return_value={"exists_on_chain": True, "is_revoked": True, "on_chain_verdict": 1}):
            self.assertEqual(self.assign(certificate).status_code, 409)
        native = self.native()
        self.db.certificates.update_one({"_id": native["_id"]}, {"$set": {"student_name": "Changed after anchoring"}})
        self.assertEqual(self.assign(native).status_code, 409)
        unanchored = self.native(student_id="ST-002")
        with mock.patch("institution_membership.blockchain_info_for", return_value={"exists_on_chain": False}):
            self.assertEqual(self.assign(unanchored).status_code, 409)
        self.assertEqual(self.db.institution_certificate_links.count_documents({}), 0)

    def test_qr_only_and_unreadable_candidate_records_are_not_assignable(self):
        for changes in ({"verification_scope": "qr"}, {"rule": "infosys.qr_verified"}):
            response = self.assign(self.external(**changes))
            self.assertEqual(response.status_code, 409, response.text)
        for name in ("", "   ", "Unknown", "Academic Candidate", "Name not extracted", "A"):
            response = self.assign(self.external(name=name))
            self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(self.db.institution_certificate_links.count_documents({}), 0)

    def test_name_only_certificates_share_a_candidate_group_within_the_selected_institution(self):
        one = self.external()
        two = self.external(name="  ASHA   RAO  ", course_name="Networking Basics")
        for certificate in (one, two):
            self.assertEqual(self.assign(certificate).status_code, 200)
        response = self.groups()
        self.assertEqual((response["total_students"], response["total_certificates"]), (1, 2))
        group = self.detail(response["students"][0])
        self.assertEqual({record["cert_id"] for record in group["certificates"]}, {one["cert_id"], two["cert_id"]})
        self.assertTrue(all(record["is_institution_assignment"] for record in group["certificates"]))
        self.assertTrue(all(not record["can_revoke"] for record in group["certificates"]))
        self.assertEqual(self.db.certificates.find_one({"_id": two["_id"]})["student_name"], "  ASHA   RAO  ")
        self.assertEqual(self.assign(self.external(name="Asha Raman")).status_code, 200)
        self.assertEqual(self.groups()["total_students"], 2)

    def test_unique_native_student_is_selected_by_name_without_changing_source_student_id(self):
        native = self.native()
        external = self.external()
        response = self.assign(external)
        self.assertEqual(response.status_code, 200, response.text)
        groups = self.groups()
        self.assertEqual((groups["total_students"], groups["total_certificates"]), (1, 2))
        group = self.detail(groups["students"][0])
        self.assertEqual(group["student_id"], "ST-001")
        self.assertEqual({record["cert_id"] for record in group["certificates"]}, {native["cert_id"], external["cert_id"]})
        self.assertNotIn("student_id", self.db.certificates.find_one({"_id": external["_id"]}))

    def test_same_name_different_student_ids_require_explicit_selection(self):
        one = self.native(student_id="ST-001")
        two = self.native(student_id="ST-002")
        certificate = self.external()
        response = self.assign(certificate)
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(self.db.institution_certificate_links.count_documents({}), 0)
        response = self.assign(certificate, student_id="ST-002")
        self.assertEqual(response.status_code, 200, response.text)
        groups = self.groups()
        self.assertEqual(groups["total_students"], 2)
        selected = next(group for group in groups["students"] if group["student_id"] == "ST-002")
        self.assertEqual({record["cert_id"] for record in self.detail(selected)["certificates"]}, {two["cert_id"], certificate["cert_id"]})
        separate = next(group for group in groups["students"] if group["student_id"] == "ST-001")
        self.assertEqual([record["cert_id"] for record in self.detail(separate)["certificates"]], [one["cert_id"]])

    def test_supplied_local_student_id_cannot_reassign_another_candidate_or_existing_link(self):
        self.native(name="Another Candidate")
        certificate = self.external()
        self.assertEqual(self.assign(certificate, student_id="ST-001").status_code, 409)
        self.assertEqual(self.assign(certificate, student_id="ST-NEW").status_code, 200)
        self.assertEqual(self.assign(certificate, student_id="ST-OTHER").status_code, 409)
        self.assertEqual(self.db.institution_certificate_links.count_documents({}), 1)

    def test_assignments_are_isolated_and_grant_no_issuer_edit_delete_or_revoke_rights(self):
        certificate = self.native(owner="college-b")
        response = self.assign(certificate)
        self.assertEqual(response.status_code, 200, response.text)
        group = self.groups()["students"][0]
        imported = self.detail(group)["certificates"][0]
        self.assertFalse(imported["can_revoke"])
        self.assertTrue(imported["is_institution_assignment"])
        for method, path, body in (
            ("post", "/api/certificate/revoke", {"cert_id": certificate["cert_id"], "reason": "Not my issuer record"}),
            ("patch", "/api/certificates/" + certificate["cert_id"], {"details": "Unauthorized edit"}),
            ("delete", "/api/certificates/" + certificate["cert_id"], None),
        ):
            response = getattr(self.client, method)(path, headers=bearer(), **({"json": body} if body else {}))
            self.assertEqual(response.status_code, 403, response.text)
        self.assertEqual(self.client.get("/api/institution/students/" + group["key"], headers=bearer("college-b")).status_code, 404)
        self.assertFalse(self.db.certificates.find_one({"_id": certificate["_id"]})["is_revoked"])

    def test_same_own_certificate_is_not_double_counted_and_registry_alias_is_owned(self):
        certificate = self.native(owner="LEGACY-A")
        self.assertEqual(self.assign(certificate).status_code, 200)
        response = self.groups()
        self.assertEqual((response["total_students"], response["total_certificates"]), (1, 1))
        record = self.detail(response["students"][0])["certificates"][0]
        self.assertTrue(record["can_revoke"])

    def test_assignments_survive_admin_metadata_edits_and_fresh_verification_cache(self):
        certificate = self.external()
        self.assertEqual(self.assign(certificate).status_code, 200)
        response = self.client.patch("/api/certificates/" + certificate["cert_id"],
            json={"details": "Refreshed metadata"}, headers=bearer("admin", "admin"))
        self.assertEqual(response.status_code, 200, response.text)
        cross = {
            "scraped_data": {"cert_id": certificate["cert_id"], "student_name": "Asha Rao", "course_name": "Data Science", "issue_date": "2026-10-31"},
            "verdict": "VERIFIED", "verdict_code": 1, "rule": "platform.match", "match_score": 1.0,
            "comparison": {}, "verification_link_opened": "https://coursera.org/verify/ABC123",
            "framework_used": "Official record", "reason": "Current issuer record matches",
        }
        cache_third_party(self.db, certificate["cert_hash"], {"cert_id": certificate["cert_id"], "course": "Data Science"}, cross, "Coursera")
        response = self.groups()
        self.assertEqual((response["total_students"], response["total_certificates"]), (1, 1))
        record = self.detail(response["students"][0])["certificates"][0]
        self.assertEqual((record["cert_id"], record["status"]), (certificate["cert_id"], "VERIFIED"))
        self.assertEqual(self.db.institution_certificate_links.count_documents({}), 1)

    def test_later_negative_and_revoked_verdicts_remain_visible_with_current_status(self):
        certificate = self.external()
        self.assertEqual(self.assign(certificate).status_code, 200)
        self.db.certificates.update_one({"_id": certificate["_id"]}, {"$set": {"status": "UNVERIFIED"}})
        response = self.groups()
        group = self.detail(response["students"][0])
        self.assertEqual((group["credentials_count"], group["active_count"], group["review_count"]), (1, 0, 1))
        self.assertEqual(group["certificates"][0]["status"], "UNVERIFIED")
        self.assertEqual(self.assign(certificate).status_code, 409)
        self.db.certificates.update_one({"_id": certificate["_id"]}, {"$set": {"status": "REVOKED", "is_revoked": True}})
        response = self.groups()
        group = self.detail(response["students"][0])
        self.assertEqual((group["credentials_count"], group["active_count"], group["revoked_count"]), (1, 0, 1))
        self.assertEqual(group["certificates"][0]["status"], "REVOKED")
        records = self.client.get("/api/institution/records", headers=bearer()).json()
        self.assertEqual((records["total"], records["records"][0]["status"]), (1, "REVOKED"))
        self.assertEqual(self.db.institution_certificate_links.count_documents({}), 1)

    def test_name_only_assignment_can_gain_a_validated_student_id_without_rebinding_an_existing_id(self):
        certificate = self.external()
        self.assertEqual(self.assign(certificate).status_code, 200)
        self.assertIsNone(self.db.institution_certificate_links.find_one()["student_id"])
        response = self.assign(certificate, student_id="ST-NEW")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.db.institution_certificate_links.find_one()["student_id"], "ST-NEW")
        self.assertEqual(self.groups()["students"][0]["student_id"], "ST-NEW")
        self.assertEqual(self.assign(certificate, student_id="ST-NEW").status_code, 200)
        self.assertEqual(self.assign(certificate, student_id="ST-OTHER").status_code, 409)
        self.assertEqual(self.db.institution_certificate_links.count_documents({}), 1)
        self.assertNotIn("student_id", self.db.certificates.find_one({"_id": certificate["_id"]}))

    def test_corrected_candidate_name_suppresses_stale_student_binding_until_acknowledged(self):
        native = self.native()
        certificate = self.external()
        self.assertEqual(self.assign(certificate).status_code, 200)
        self.assertEqual(self.db.institution_certificate_links.find_one()["student_id"], "ST-001")
        response = self.client.patch("/api/certificates/" + certificate["cert_id"],
            json={"student_name": "Rohan Rao"}, headers=bearer("admin", "admin"))
        self.assertEqual(response.status_code, 200, response.text)
        groups = self.groups()
        corrected = next(group for group in groups["students"] if group["student_name"] == "Rohan Rao")
        self.assertIsNone(corrected.get("student_id"))
        corrected_detail = self.detail(corrected)
        self.assertEqual(corrected_detail["certificates"][0]["cert_id"], certificate["cert_id"])
        self.assertTrue(corrected_detail["certificates"][0]["assignment_needs_review"])
        self.assertIsNone(corrected_detail["certificates"][0].get("portfolio_student_id"))
        original = next(group for group in groups["students"] if group["student_name"] == "Asha Rao")
        self.assertEqual([item["cert_id"] for item in self.detail(original)["certificates"]], [native["cert_id"]])
        self.assertEqual(self.assign(certificate, student_id="ST-001").status_code, 409)
        response = self.assign(certificate, student_id="")
        self.assertEqual(response.status_code, 200, response.text)
        corrected = next(group for group in self.groups()["students"] if group["student_name"] == "Rohan Rao")
        record = self.detail(corrected)["certificates"][0]
        self.assertFalse(record.get("assignment_needs_review", False))
        self.assertIsNone(corrected.get("student_id"))
        link = self.db.institution_certificate_links.find_one()
        self.assertEqual(link["candidate_name"], "Rohan Rao")
        self.assertIsNone(link["student_id"])
        self.assertEqual(self.db.institution_certificate_links.count_documents({}), 1)

    def test_corrected_candidate_binding_can_be_acknowledged_with_a_validated_new_id(self):
        certificate = self.external()
        self.assertEqual(self.assign(certificate, student_id="ST-ASHA").status_code, 200)
        self.db.certificates.update_one({"_id": certificate["_id"]}, {"$set": {"student_name": "Rohan Rao"}})
        self.native(student_id="ST-ROHAN", name="Rohan Rao")
        response = self.assign(certificate, student_id="ST-ROHAN")
        self.assertEqual(response.status_code, 200, response.text)
        group = next(group for group in self.groups()["students"] if group["student_id"] == "ST-ROHAN")
        record = next(item for item in self.detail(group)["certificates"] if item["cert_id"] == certificate["cert_id"])
        self.assertFalse(record.get("assignment_needs_review", False))
        self.assertEqual(record["portfolio_student_id"], "ST-ROHAN")
        self.assertEqual(self.db.institution_certificate_links.find_one()["candidate_name"], "Rohan Rao")
        self.assertEqual(self.db.institution_certificate_links.find_one()["student_id"], "ST-ROHAN")
        self.assertEqual(self.assign(certificate, student_id="ST-OTHER").status_code, 409)

    def _merge_verified_record(self, provisional, canonical):
        cross = {
            "scraped_data": {"cert_id": canonical["cert_id"], "student_name": "Asha Rao", "course_name": "Data Science", "issue_date": "2026-10-31"},
            "verdict": "VERIFIED", "verdict_code": 1, "rule": "platform.match", "match_score": 1.0,
            "comparison": {}, "verification_link_opened": "https://coursera.org/verify/ABC123",
            "framework_used": "Official record", "reason": "Current issuer record matches",
        }
        return cache_third_party(self.db, provisional["cert_hash"],
            {"cert_id": canonical["cert_id"], "course": "Data Science"}, cross, "Coursera")

    def test_provisional_to_canonical_merge_migrates_the_assigned_certificate_link(self):
        provisional = self.external()
        self.assertEqual(self.assign(provisional, student_id="ST-001").status_code, 200)
        canonical = self.external()
        self._merge_verified_record(provisional, canonical)
        self.assertIsNone(self.db.certificates.find_one({"_id": provisional["_id"]}))
        self.assertIsNotNone(self.db.certificates.find_one({"_id": canonical["_id"]}))
        links = list(self.db.institution_certificate_links.find())
        self.assertEqual(len(links), 1)
        self.assertEqual((links[0]["certificate_id"], links[0]["student_id"]), (canonical["_id"], "ST-001"))
        group = self.groups()["students"][0]
        self.assertEqual((group["credentials_count"], group["student_id"]), (1, "ST-001"))
        self.assertEqual(self.detail(group)["certificates"][0]["cert_id"], canonical["cert_id"])
        response = self.assign(canonical, student_id="ST-001")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.db.institution_certificate_links.count_documents({}), 1)
        self.assertEqual(len(response.json()["certificate"]["institution_assignments"]), 1)

    def test_provisional_merge_deduplicates_existing_target_links_and_preserves_other_institutions(self):
        provisional = self.external()
        canonical = self.external()
        self.assertEqual(self.assign(provisional, student_id="ST-001").status_code, 200)
        self.assertEqual(self.assign(canonical, student_id="ST-001").status_code, 200)
        self.assertEqual(self.assign(provisional, "college-b", headers=bearer("admin", "admin")).status_code, 200)
        self.assertEqual(self.db.institution_certificate_links.count_documents({}), 3)
        self._merge_verified_record(provisional, canonical)
        links = list(self.db.institution_certificate_links.find())
        self.assertEqual(len(links), 2)
        self.assertEqual({link["institution_id"] for link in links}, {"college-a", "college-b"})
        self.assertTrue(all(link["certificate_id"] == canonical["_id"] for link in links))
        for auth in (bearer(), bearer("college-b")):
            group = self.groups(auth)["students"][0]
            self.assertEqual(group["credentials_count"], 1)
            self.assertEqual(self.detail(group, auth)["certificates"][0]["cert_id"], canonical["cert_id"])

    def test_merging_conflicting_local_student_ids_requires_review_and_explicit_acknowledgement(self):
        provisional = self.external()
        canonical = self.external()
        self.assertEqual(self.assign(provisional, student_id="ST-001").status_code, 200)
        self.assertEqual(self.assign(canonical, student_id="ST-002").status_code, 200)
        self._merge_verified_record(provisional, canonical)
        links = list(self.db.institution_certificate_links.find())
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]["certificate_id"], canonical["_id"])
        self.assertTrue(links[0]["needs_review"])
        group = self.groups()["students"][0]
        detail = self.detail(group)
        self.assertIsNone(group.get("student_id"))
        self.assertEqual((detail["active_count"], detail["review_count"]), (0, 1))
        self.assertTrue(detail["certificates"][0]["assignment_needs_review"])
        self.assertIsNone(detail["certificates"][0].get("portfolio_student_id"))
        response = self.assign(canonical, student_id="ST-002")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertFalse(response.json()["certificate"]["institution_assignments"][0]["needs_review"])
        group = self.groups()["students"][0]
        self.assertEqual(group["student_id"], "ST-002")
        self.assertFalse(self.detail(group)["certificates"][0].get("assignment_needs_review", False))


if __name__ == "__main__":
    unittest.main()
