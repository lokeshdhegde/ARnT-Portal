import io
import os
import sys
import tempfile
import unittest
import fitz
import qrcode

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "apps", "api")))
os.environ.setdefault("CHAIN_DIR", tempfile.mkdtemp(prefix="artportal-test-chain-"))  # tests never touch the app's own chain

from ocr_engine import OCRExtractionEngine
from decision_engine import VerificationDecisionEngine
from settings import settings


class AdvancedVerificationTests(unittest.TestCase):
    """
    Tests for:
    1. Candidate name and degree extraction (Cisco NetAcad, AWS, Udemy) without N/A.
    2. Small QR code detection in PDF documents.
    3. Strict cross-verification against live platform links.
    4. Tamper / Forgery detection when certificate name is altered.
    """

    def test_cisco_netacad_extraction(self):
        cisco_sample = """
        Cisco Networking Academy
        Certificate of Completion
        Presented to:
        Student Name
        for successfully completing the Cisco Networking Academy Introduction to Cybersecurity course
        Laura Quintana
        Vice President & General Manager, Cisco Networking Academy
        Certificate Verification URL: https://www.credly.com/badges/53b0a73d-8634-4573-8bed-fbea484e9c87
        """
        fields = OCRExtractionEngine.parse_certificate_fields(cisco_sample, "Credly")
        self.assertEqual(fields["name"], "Student Name")
        self.assertEqual(fields["course"], "Introduction to Cybersecurity")
        self.assertNotIn("Laura Quintana", str(fields["course"]))
        self.assertNotIn("Vice President", str(fields["course"]))

    def test_aws_certificate_extraction(self):
        aws_sample = """
        Amazon Web Services Training and Certification
        This is to certify that
        Alex Johnson
        has successfully completed the requirements to be recognized as an
        AWS Certified Solutions Architect - Associate
        Issue Date: 2024-05-12
        Validation Number: 53b0a73d863445738bedfbea484e9c87
        """
        fields = OCRExtractionEngine.parse_certificate_fields(aws_sample, "Credly")
        self.assertEqual(fields["name"], "Alex Johnson")
        self.assertEqual(fields["course"], "AWS Certified Solutions Architect - Associate")

    def test_small_qr_code_in_pdf(self):
        qr = qrcode.QRCode(box_size=2, border=1)
        qr.add_data("https://www.credly.com/badges/53b0a73d-8634-4573-8bed-fbea484e9c87")
        qr.make(fit=True)
        qimg = qr.make_image(fill_color="black", back_color="white")
        qbuf = io.BytesIO()
        qimg.save(qbuf, format="PNG")
        qr_png = qbuf.getvalue()

        doc = fitz.open()
        page = doc.new_page(width=595, height=842)
        page.insert_text((50, 100), "Cisco Networking Academy\nPresented to:\nStudent Name\nfor completing Introduction to Cybersecurity")
        page.insert_image(fitz.Rect(450, 700, 500, 750), stream=qr_png)
        pdf_bytes = doc.tobytes()
        doc.close()

        proc_res = OCRExtractionEngine.process_certificate(pdf_bytes, filename="cisco_netacad.pdf")
        self.assertEqual(
            proc_res["extracted_fields"]["verification_url"],
            "https://www.credly.com/badges/53b0a73d-8634-4573-8bed-fbea484e9c87"
        )
        self.assertEqual(proc_res["extracted_fields"]["name"], "Student Name")

    def test_forged_tampered_certificate_name_mismatch(self):
        qr = qrcode.QRCode(box_size=2, border=1)
        qr.add_data("https://www.credly.com/badges/53b0a73d-8634-4573-8bed-fbea484e9c87")
        qr.make(fit=True)
        qimg = qr.make_image(fill_color="black", back_color="white")
        qbuf = io.BytesIO()
        qimg.save(qbuf, format="PNG")
        qr_png = qbuf.getvalue()

        # Attacker modified the name on genuine credential to 'David Fraud'
        doc_fake = fitz.open()
        page_fake = doc_fake.new_page(width=595, height=842)
        page_fake.insert_text((50, 100), "The Linux Foundation\nPresented to:\nDavid Fraud\nfor completing LFC102: Inclusive Open Source Community Orientation")
        page_fake.insert_image(fitz.Rect(450, 700, 500, 750), stream=qr_png)
        pdf_fake_bytes = doc_fake.tobytes()
        doc_fake.close()

        res = VerificationDecisionEngine.evaluate_document(pdf_fake_bytes, filename="fake_cert.pdf")
        self.assertEqual(res["verdict"], "FORGED")
        self.assertEqual(res["rule"], "platform.owner_mismatch")
        self.assertEqual(res["verdict_code"], 3)
        self.assertEqual(res["verdict_color"], "red")
        self.assertLessEqual(res["confidence_score"], 0.25)
        self.assertFalse(res["comparison"]["candidate_name"]["match"])
        self.assertEqual(res["comparison"]["candidate_name"]["document_value"], "David Fraud")
        self.assertEqual(res["comparison"]["candidate_name"]["official_registry"], "Fahad Khalid")
        self.assertIn("CRITICAL FORGERY DETECTED", res["details"])

    def test_authentic_certificate_verified(self):
        qr = qrcode.QRCode(box_size=2, border=1)
        qr.add_data("https://www.credly.com/badges/53b0a73d-8634-4573-8bed-fbea484e9c87")
        qr.make(fit=True)
        qimg = qr.make_image(fill_color="black", back_color="white")
        qbuf = io.BytesIO()
        qimg.save(qbuf, format="PNG")
        qr_png = qbuf.getvalue()

        # Authentic certificate matching Credly earner 'Fahad Khalid'
        doc_real = fitz.open()
        page_real = doc_real.new_page(width=595, height=842)
        page_real.insert_text((50, 100), "The Linux Foundation\nPresented to:\nFahad Khalid\nfor completing LFC102: Inclusive Open Source Community Orientation")
        page_real.insert_image(fitz.Rect(450, 700, 500, 750), stream=qr_png)
        pdf_real_bytes = doc_real.tobytes()
        doc_real.close()

        res = VerificationDecisionEngine.evaluate_document(pdf_real_bytes, filename="real_cert.pdf")
        self.assertEqual(res["verdict"], "VERIFIED")
        self.assertEqual(res["rule"], "platform.match")
        self.assertEqual(res["verdict_code"], 1)
        self.assertEqual(res["verdict_color"], "green")
        self.assertGreaterEqual(res["confidence_score"], 0.95)
        self.assertTrue(res["comparison"]["candidate_name"]["match"])
        self.assertEqual(res["comparison"]["candidate_name"]["document_value"], "Fahad Khalid")
        self.assertEqual(res["comparison"]["candidate_name"]["official_registry"], "Fahad Khalid")

if __name__ == "__main__":
    unittest.main()
