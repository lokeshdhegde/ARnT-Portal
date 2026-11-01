"""
Unit tests of the backend modules: passwords and tokens, name similarity, OCR field parsing, the platform
record comparison and the decision engine. No database; platform sites are replaced by a stub.
"""
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import cv2
import jwt
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))
os.environ.setdefault("CHAIN_DIR", tempfile.mkdtemp(prefix="artportal-test-chain-"))  # tests never touch the app's own chain

from auth import decode_token, generate_token, hash_password, verify_password
from cross_verifier import PlatformCrossVerifier, calculate_similarity
from decision_engine import VerificationDecisionEngine
from ocr_engine import OCRExtractionEngine
from official_records import record as official_record
from settings import settings



def no_such_certificate(platform, cert_id, engine=None):
    """Stands in for the platform sites: every ID is unknown."""
    return {
        "status": "NOT_FOUND", "url": f"https://www.coursera.org/verify/{cert_id}", "source": "Coursera",
        "student_name": None, "course_name": None, "issue_date": None,
        "detail": "Coursera has no certificate with this ID",
    }


class TestAuthHelpers(unittest.TestCase):
    def test_password_hashing(self):
        stored = hash_password("Admin@123")
        self.assertNotIn("Admin@123", stored)
        self.assertTrue(verify_password(stored, "Admin@123"))
        self.assertFalse(verify_password(stored, "admin@123"))

    def test_token_round_trip(self):
        claims = {"user_id": "65f0c0ffee", "role": "student", "email": "student@institution.edu", "name": "Student User",
                  "institution_name": "National Institute of Technology", "student_id": "ARTP21CS042"}
        decoded = decode_token(generate_token(claims))
        self.assertEqual({k: decoded[k] for k in claims}, claims)
        self.assertIn("exp", decoded)

    def test_rejected_tokens(self):
        claims = {"user_id": "65f0c0ffee", "role": "admin"}
        forged = jwt.encode(claims, "some-other-secret-that-is-long-enough", algorithm="HS256")
        expired = jwt.encode({**claims, "exp": datetime.now(timezone.utc) - timedelta(minutes=1)}, settings.jwt_secret, algorithm="HS256")
        for token in (forged, expired, "not-a-token"):
            self.assertIsNone(decode_token(token))


class TestVerificationModules(unittest.TestCase):
    def test_similarity_calculation(self):
        self.assertEqual(calculate_similarity("Asha Rao", "Asha Rao"), 1.0)
        self.assertGreater(calculate_similarity("Asha Rao", "asha-rao"), 0.90)
        self.assertLess(calculate_similarity("Machine Learning", "Medieval History"), 0.50)

    def test_ocr_field_parsing(self):
        sample_coursera_text = (
            "Coursera\n"
            "This is to certify that\n"
            "Student Name\n"
            "has successfully completed\n"
            "Deep Learning with PyTorch\n"
            "an online course authorized by DeepLearning.AI\n"
            "Verify at coursera.org/verify/COURSERA-AI-2024\n"
            "Issued June 20, 2024"
        )
        platform = OCRExtractionEngine.detect_platform(sample_coursera_text)
        self.assertEqual(platform, "Coursera")

        fields = OCRExtractionEngine.parse_certificate_fields(sample_coursera_text, platform)
        self.assertEqual(fields["cert_id"], "COURSERA-AI-2024")
        self.assertEqual(fields["name"], "Student Name")
        self.assertIn("Deep Learning", fields["course"])
        self.assertGreaterEqual(fields["confidence_score"], 0.8)

    @mock.patch("cross_verifier.fetch_official_record", lambda platform, cert_id, engine: official_record(
        "FOUND", f"https://www.coursera.org/verify/{cert_id}", "Coursera", "Student", "Machine Learning Specialization"))
    def test_platform_record_matches(self):
        res = PlatformCrossVerifier.verify("Coursera", "K7SZ7W5LAAE9", {"name": "Student", "course": "Machine Learning Specialization"})
        self.assertEqual((res["verdict"], res["verdict_code"]), ("VERIFIED", 1))
        self.assertGreaterEqual(res["match_score"], 0.90)
        self.assertIn("rule", res)

    @mock.patch("cross_verifier.fetch_official_record", no_such_certificate)
    def test_unknown_certificate_id(self):
        # An ID read exactly (PDF text, QR code, typed in) that the platform does not know is a fake...
        exact = {"name": "Fake Imposter", "course": "Hacking NASA", "exact_text": "Verify at coursera.org/verify/NONEXISTENT123"}
        res = PlatformCrossVerifier.verify("Coursera", "NONEXISTENT123", exact)
        self.assertEqual((res["verdict"], res["verdict_code"]), ("FAKE", 3))
        # ...but one read by OCR from an image may just be misread
        res = PlatformCrossVerifier.verify("Coursera", "NONEXISTENT123", {**exact, "exact_text": ""})
        self.assertEqual(res["verdict"], "UNVERIFIED")

    @mock.patch("cross_verifier.fetch_official_record", no_such_certificate)
    def test_decision_engine_pipeline(self):
        sample_img = np.ones((300, 400, 3), dtype=np.uint8) * 255
        cv2.putText(sample_img, "Coursera", (50, 50), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 0), 2)
        cv2.putText(sample_img, "Student Name", (50, 100), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 2)
        cv2.putText(sample_img, "COURSERA-AI-2024", (50, 150), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 1)
        file_bytes = cv2.imencode(".png", sample_img)[1].tobytes()

        res = VerificationDecisionEngine.evaluate_document(file_bytes=file_bytes, filename="cert.png")
        for key in ("verdict", "rule", "doc_hash", "audit_trail"):
            self.assertIn(key, res)


if __name__ == "__main__":
    unittest.main()
