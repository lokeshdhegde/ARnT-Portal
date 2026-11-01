"""Institution ownership, student directories and original-file anchors in a throwaway database."""
import hashlib
import io
import os
import secrets
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock
from urllib.parse import urlsplit, urlunsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps/api"))
os.environ.setdefault("CHAIN_DIR", tempfile.mkdtemp(prefix="artportal-institution-chain-"))

import pymupdf
from fastapi.testclient import TestClient
from gridfs import GridFS
from pymongo import MongoClient
from pymongo.errors import PyMongoError

import deps
from auth import generate_token
from blockchain import record_hash
from issued_documents import MAX_DOCUMENT_BYTES
from main import app
from settings import settings


def headers(user_id="college-a", role="institution", **extra):
    return {"Authorization": "Bearer " + generate_token({
        "user_id": user_id, "role": role, "email": user_id + "@example.edu",
        "institution_name": "Example College", "name": "Registrar", **extra,
    })}


def pdf_bytes(text="Certificate for Asha Rao — Data Science"):
    with pymupdf.open() as document:
        document.new_page().insert_text((60, 80), text)
        return document.tobytes()


def docx_bytes():
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as document:
        document.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        document.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Asha Rao — Data Science</w:t></w:r></w:p></w:body></w:document>')
    return output.getvalue()


class InstitutionPortalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        name = "artportal_institution_test_" + secrets.token_hex(6)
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
        cls.db.certificates.create_index("issued_document_hash", unique=True,
            partialFilterExpression={"issued_document_hash": {"$type": "string"}})

    def setUp(self):
        for collection in self.db.list_collection_names():
            self.db[collection].delete_many({})

    def issue(self, name="Asha Rao", student_id="ST-001", course="Data Science", owner="college-a", file=None, filename="original.pdf", **extra):
        fields = {"student_name": name, "student_id": student_id, "course_name": course,
                  "issue_date": "2026-10-31", "student_email": "asha@example.edu", **extra}
        if file is None:
            response = self.client.post("/api/certificate/issue", json=fields, headers=headers(owner))
        else:
            response = self.client.post("/api/certificate/issue-document", data=fields,
                files={"file": (filename, file)}, headers=headers(owner))
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def test_student_grouping_search_and_institution_isolation(self):
        one = self.issue()
        two = self.issue(course="Networking Basics")
        self.issue(student_id="ST-002")  # same name, different student
        other = self.issue(owner="college-b")  # same institution display name, different account
        self.client.post("/api/certificate/revoke", json={"cert_id": two["cert_id"], "reason": "Withdrawn"}, headers=headers())
        response = self.client.get("/api/institution/students?q=asha", headers=headers()).json()
        self.assertEqual((response["total"], response["total_students"], response["total_certificates"], response["revoked_count"]), (2, 2, 3, 1))
        selected = next(student for student in response["students"] if student["student_id"] == "ST-001")
        self.assertEqual((selected["credentials_count"], selected["active_count"], selected["revoked_count"]), (2, 1, 1))
        detail = self.client.get("/api/institution/students/" + selected["key"], headers=headers()).json()["student"]
        self.assertEqual({record["cert_id"] for record in detail["certificates"]}, {one["cert_id"], two["cert_id"]})
        self.assertEqual(self.client.get("/api/institution/students/" + selected["key"], headers=headers("college-b")).status_code, 404)
        for query in ("ST-001", "ASHA@EXAMPLE.EDU"):
            self.assertGreater(self.client.get("/api/institutions/students", params={"q": query}, headers=headers()).json()["total"], 0)
        self.assertEqual(self.client.get("/api/institution/students", headers=headers("admin", "admin")).json()["total_students"], 3)
        records = self.client.get("/api/institution/records?q=Networking", headers=headers()).json()
        self.assertEqual((records["total"], records["records"][0]["cert_id"]), (1, two["cert_id"]))
        self.assertNotIn(other["cert_id"], {record["cert_id"] for record in detail["certificates"]})

    def test_private_directory_and_write_ownership(self):
        certificate = self.issue()["cert_id"]
        for path in ("/api/institution/students", "/api/institution/records"):
            self.assertEqual(self.client.get(path).status_code, 401)
            self.assertEqual(self.client.get(path, headers=headers("student", "student")).status_code, 403)
        for method, path, body in (
            ("post", "/api/certificate/revoke", {"cert_id": certificate}),
            ("patch", f"/api/certificates/{certificate}", {"details": "change"}),
            ("delete", f"/api/certificates/{certificate}", None),
        ):
            response = getattr(self.client, method)(path, headers=headers("college-b"), **({"json": body} if body else {}))
            self.assertEqual(response.status_code, 403, response.text)
        self.assertFalse(self.db.certificates.find_one({"cert_id": certificate})["is_revoked"])

    def test_legacy_issuer_link_uses_registered_owner_not_display_name(self):
        issued = self.issue()
        self.db.institutions.insert_one({"_id": "LEGACY-COLLEGE", "name": "Example College", "admin_email": "college-a@example.edu"})
        self.db.certificates.update_one({"cert_id": issued["cert_id"]}, {"$set": {"university_id": "LEGACY-COLLEGE"}})
        self.assertEqual(self.client.get("/api/institution/students", headers=headers()).json()["total_students"], 1)
        self.assertEqual(self.client.get("/api/institution/students", headers=headers("college-b")).json()["total_students"], 0)

    def test_directory_is_complete_and_paginated(self):
        self.db.certificates.insert_many([{
            "cert_id": f"LIST-{index}", "university_id": "college-a", "certificate_type": "FirstParty",
            "student_name": f"Student {index:03}", "student_id": f"ST-{index:03}", "status": "ISSUED",
        } for index in range(65)])
        response = self.client.get("/api/institution/students?offset=60&limit=12", headers=headers()).json()
        self.assertEqual((response["total_students"], response["total"], len(response["students"])), (65, 65, 5))

    def test_custom_pdf_and_word_originals_are_anchored_and_downloadable(self):
        for filename, content, mime in (("college.pdf", pdf_bytes(), "application/pdf"), ("college.docx", docx_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")):
            with self.subTest(filename=filename):
                issued = self.issue(file=content, filename=filename)
                digest = "0x" + hashlib.sha256(content).hexdigest()
                self.assertEqual(issued["document_hash"], digest)
                self.assertTrue(issued["tx_hash"])
                self.assertTrue(issued["has_issued_document"])
                saved = self.db.certificates.find_one({"cert_id": issued["cert_id"]})
                self.assertEqual(record_hash(saved), saved["cert_hash"])
                self.assertNotEqual(record_hash({**saved, "issued_document_hash": "0x" + "a" * 64}), saved["cert_hash"])
                response = self.client.get(f"/api/certificates/{issued['cert_id']}/document")
                self.assertEqual((response.content, response.headers["content-type"]), (content, mime))
                self.assertEqual(self.client.get(f"/api/verify/id/{issued['cert_id']}").json()["verdict"], "VERIFIED")
                self.assertEqual(self.client.post("/api/verify/hash", json={"hash": digest}).json()["verdict"], "VERIFIED")
                with mock.patch("decision_engine.extract_document", side_effect=AssertionError("An original needs no OCR")):
                    checked = self.client.post("/api/verify/evaluate", files={"file": (filename, content)})
                    retried = self.client.post(f"/api/certificates/{issued['cert_id']}/reverify")
                self.assertEqual((checked.json()["verdict"], retried.json()["verdict"]), ("VERIFIED", "VERIFIED"))
                self.assertEqual(checked.json()["extracted_fields"]["name"], "Asha Rao")
                self.assertEqual(checked.json()["persisted_record"]["cert_id"], issued["cert_id"])
                self.assertEqual(self.db.certificates.count_documents({"cert_id": issued["cert_id"]}), 1)
                original = self.client.get(f"/api/certificates/{issued['cert_id']}/document")
                self.assertEqual(original.content, content)

    def test_changed_document_is_not_verified_even_if_text_matches(self):
        original = pdf_bytes()
        issued = self.issue(file=original)
        reading = {"engine": "rapidocr", "fallbacks": [], "platform": "University", "extracted_fields": {
            "name": "Asha Rao", "course": "Data Science", "cert_id": issued["cert_id"], "raw_text": ""}}
        with mock.patch("decision_engine.extract_document", return_value=reading):
            response = self.client.post("/api/verify/evaluate", files={"file": ("modified.pdf", pdf_bytes("Changed certificate"))})
        self.assertEqual((response.json()["verdict"], response.json()["rule"]), ("SUSPICIOUS", "registry.document_mismatch"))
        self.assertNotEqual(response.json()["persisted_record"]["cert_id"], issued["cert_id"])
        self.assertEqual(self.client.get(f"/api/verify/id/{issued['cert_id']}").json()["verdict"], "VERIFIED")

    def test_revocation_applies_to_original_hash_document_and_reverify(self):
        content = pdf_bytes()
        issued = self.issue(file=content)
        self.assertEqual(self.client.post("/api/certificate/revoke", json={"cert_id": issued["cert_id"], "reason": "Issued in error"}, headers=headers()).status_code, 200)
        for response in (
            self.client.get(f"/api/verify/id/{issued['cert_id']}"),
            self.client.post("/api/verify/hash", json={"hash": issued["document_hash"]}),
            self.client.post("/api/verify/evaluate", files={"file": ("original.pdf", content)}),
            self.client.post(f"/api/certificates/{issued['cert_id']}/reverify"),
        ):
            self.assertEqual(response.json()["verdict"], "REVOKED", response.text)

    def test_validation_rejects_empty_spoofed_duplicate_and_large_files(self):
        content = pdf_bytes()
        self.issue(file=content)
        fields = {"student_name": "Asha Rao", "student_id": "ST-001", "course_name": "Data Science"}
        for filename, data, status in (
            ("original.pdf", content, 409), ("empty.pdf", b"", 422), ("fake.pdf", b"not a PDF", 422),
            ("fake.docx", b"not a Word document", 422), ("fake.doc", b"not a Word document", 422),
            ("image.png", content, 422), ("large.pdf", b"%PDF" + b"x" * MAX_DOCUMENT_BYTES, 413),
        ):
            response = self.client.post("/api/certificate/issue-document", data=fields, files={"file": (filename, data)}, headers=headers())
            self.assertEqual(response.status_code, status, response.text)
        self.assertEqual(self.db.certificates.count_documents({}), 1)
        self.assertEqual(self.db.uploaded_files.files.count_documents({}), 1)

    def test_previously_unconfirmed_upload_does_not_shadow_the_issued_original(self):
        content = pdf_bytes()
        digest = "0x" + hashlib.sha256(content).hexdigest()
        self.db.certificates.insert_one({"cert_id": "UPLOAD-" + digest[2:], "cert_hash": digest,
            "certificate_type": "UploadedDocument", "record_origin": "upload", "status": "UNVERIFIED"})
        issued = self.issue(file=content)
        for response in (
            self.client.post("/api/verify/hash", json={"hash": digest}),
            self.client.get("/api/verify/id/" + digest),
            self.client.post("/api/verify/evaluate", files={"file": ("renamed.pdf", content)}),
        ):
            self.assertEqual(response.json()["verdict"], "VERIFIED", response.text)
            self.assertEqual(response.json()["persisted_record"]["cert_id"], issued["cert_id"])

    def test_qr_photo_does_not_replace_custom_original_filename(self):
        content = pdf_bytes()
        issued = self.issue(file=content, filename="college-original.pdf")
        from routes_verify import lookup_by_id
        from upload_store import persist_upload_result
        result = lookup_by_id(self.db, issued["cert_id"])[1]
        persist_upload_result(self.db, b"qr-photo", "phone-camera.png", result, scope="qr")
        certificate = self.db.certificates.find_one({"cert_id": issued["cert_id"]})
        self.assertEqual(certificate["filename"], "college-original.pdf")
        response = self.client.get(f"/api/certificates/{issued['cert_id']}/document")
        self.assertEqual(response.content, content)
        self.assertIn("college-original.pdf", response.headers["content-disposition"])

    def test_corrupted_stored_original_is_detected(self):
        issued = self.issue(file=pdf_bytes())
        file_id = "issued:" + issued["cert_id"]
        files = GridFS(self.db, collection="uploaded_files")
        files.delete(file_id)
        files.put(pdf_bytes("Changed original"), _id=file_id)
        response = self.client.get(f"/api/certificates/{issued['cert_id']}/document")
        self.assertEqual(response.status_code, 409)

    def test_anchor_failure_does_not_leave_document_or_issued_record(self):
        fields = {"student_name": "Asha Rao", "student_id": "ST-001", "course_name": "Data Science"}
        with mock.patch("routes_certificate.issue_first_party", side_effect=RuntimeError("chain unavailable")):
            with self.assertRaises(RuntimeError):
                self.client.post("/api/certificate/issue-document", data=fields, files={"file": ("original.pdf", pdf_bytes())}, headers=headers())
        self.assertEqual(self.db.certificates.count_documents({}), 0)
        self.assertEqual(self.db.uploaded_files.files.count_documents({}), 0)


if __name__ == "__main__":
    unittest.main()
