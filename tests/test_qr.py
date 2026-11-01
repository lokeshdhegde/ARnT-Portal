"""QR codes: reading them from images and PDFs, and the verification QR printed on issued certificates."""
import io
import os
import sys
import tempfile
import unittest

import numpy as np
import pymupdf
import qrcode
from PIL import Image, ImageFilter, PngImagePlugin

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "apps", "api")))
os.environ.setdefault("CHAIN_DIR", tempfile.mkdtemp(prefix="artportal-test-chain-"))  # tests never touch the app's own chain

from certificate_renderer import render_certificate_png
from ocr_engine import OCRExtractionEngine, qr_payloads

CERT_ID = "ARTP-DEG-2026-ABC123"
VERIFY_URL = f"http://192.168.1.20:3000/verify/{CERT_ID}"
NPTEL_URL = "https://nptel.ac.in/noc/E_Certificate/NPTEL22CS47S3319509602299999"


def qr_image(payload, module=6):
    """Black-on-white QR code (with its quiet zone) whose modules are `module` pixels wide."""
    qr = qrcode.QRCode(box_size=10, border=4)
    qr.add_data(payload)
    img = qr.make_image().get_image().convert("L")
    side = round(img.width / 10 * module)
    return img.resize((side, side), Image.LANCZOS)


def on_page(*codes, size=(800, 600)):
    """The codes side by side on a light gray page."""
    page = Image.new("L", size, 240)
    x = 40
    for code in codes:
        page.paste(code, (x, 40))
        x += code.width + 40
    return page


def encoded(img, fmt="PNG", **params):
    buf = io.BytesIO()
    img.save(buf, fmt, **params)
    return buf.getvalue()


def draw_vector_qr(page, payload, left, top, module):
    """A QR code drawn as filled rectangles: there is no image in the PDF to extract, only the rendered page shows it."""
    qr = qrcode.QRCode(border=0)
    qr.add_data(payload)
    shape = page.new_shape()
    for y, row in enumerate(qr.get_matrix()):
        for x, dark in enumerate(row):
            if dark:
                shape.draw_rect(pymupdf.Rect(left + x * module, top + y * module, left + (x + 1) * module, top + (y + 1) * module))
    shape.finish(fill=(0, 0, 0), color=None)
    shape.commit()


def render(**kwargs):
    return render_certificate_png("NATIONAL INSTITUTE OF TECHNOLOGY", "Asha Rao", "Bachelor of Technology",
                                  "First Class", "2026-05-01", CERT_ID, **kwargs)


class TestQRDecoding(unittest.TestCase):

    def test_reads_the_qr_code_in_an_image(self):
        self.assertEqual(qr_payloads(encoded(on_page(qr_image(VERIFY_URL)))), [VERIFY_URL])

    def test_reads_every_qr_code_in_an_image(self):
        png = encoded(on_page(qr_image(VERIFY_URL), qr_image(NPTEL_URL)))
        self.assertCountEqual(qr_payloads(png), [VERIFY_URL, NPTEL_URL])

    def test_image_without_qr_code(self):
        self.assertEqual(qr_payloads(encoded(Image.new("L", (400, 300), 255))), [])

    def test_reads_a_qr_code_on_a_transparent_background(self):
        qr = qrcode.QRCode(box_size=6)
        qr.add_data(VERIFY_URL)
        self.assertEqual(qr_payloads(encoded(qr.make_image(back_color="transparent").get_image())), [VERIFY_URL])

    def test_reads_degraded_photos_of_qr_codes(self):
        cases = {
            "rotated 20 degrees, JPEG quality 30": encoded(
                on_page(qr_image(VERIFY_URL, 3)).rotate(20, Image.BICUBIC, expand=True, fillcolor=240), "JPEG", quality=30),
            "out of focus (blur of half a module)": encoded(on_page(qr_image(VERIFY_URL, 4)).filter(ImageFilter.GaussianBlur(2))),
            "small (1.5 px modules) in a large image": encoded(on_page(qr_image(VERIFY_URL, 1.5), size=(1600, 1200))),
        }
        for label, data in cases.items():
            with self.subTest(label):
                self.assertEqual(qr_payloads(data, "photo.jpg"), [VERIFY_URL])

    def test_reads_pdf_images_and_vector_drawn_codes_once_each(self):
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_image(pymupdf.Rect(50, 50, 200, 200), stream=encoded(qr_image(VERIFY_URL)))
        draw_vector_qr(page, NPTEL_URL, left=300, top=50, module=4)
        doc.new_page().insert_image(pymupdf.Rect(50, 50, 200, 200), stream=encoded(qr_image(VERIFY_URL)))
        self.assertEqual(qr_payloads(doc.tobytes(), "certificate.pdf"), [VERIFY_URL, NPTEL_URL])

    def test_pdf_text_carries_the_qr_payload_as_an_exact_link(self):
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((50, 300), "Certificate of Completion")
        page.insert_image(pymupdf.Rect(50, 50, 200, 200), stream=encoded(qr_image(VERIFY_URL)))
        text = OCRExtractionEngine.extract_text_from_file(doc.tobytes(), "certificate.pdf")
        self.assertIn("Certificate of Completion", text)
        self.assertIn(f"Certificate Verification URL: {VERIFY_URL}", text)

    def test_scan_qr_code_accepts_bytes_pil_and_opencv_images(self):
        page = on_page(qr_image(VERIFY_URL))
        bgr = np.stack([np.asarray(page)] * 3, axis=-1)
        for label, img in {"bytes": encoded(page), "PIL image": page, "BGR array": bgr}.items():
            with self.subTest(label):
                self.assertEqual(OCRExtractionEngine.scan_qr_code(img), VERIFY_URL)
        self.assertIsNone(OCRExtractionEngine.scan_qr_code(encoded(Image.new("L", (300, 300), 255))))


class TestCertificateQR(unittest.TestCase):

    def test_verify_url_is_printed_as_a_qr_code(self):
        self.assertEqual(qr_payloads(render(verify_url=VERIFY_URL)), [VERIFY_URL])

    def test_no_qr_code_without_verify_url(self):
        self.assertEqual(qr_payloads(render()), [])

    def test_qr_code_survives_a_downscaled_screenshot(self):
        img = Image.open(io.BytesIO(render(verify_url=VERIFY_URL))).convert("RGB").resize((900, 600), Image.LANCZOS)
        self.assertEqual(qr_payloads(encoded(img, "JPEG", quality=75)), [VERIFY_URL])

    def test_no_text_metadata_in_the_png(self):
        self.assertEqual(Image.open(io.BytesIO(render(verify_url=VERIFY_URL))).text, {})

    def test_round_trip_through_ocr(self):
        fields = OCRExtractionEngine.process_certificate(render(verify_url=VERIFY_URL), "certificate.png")["extracted_fields"]
        self.assertEqual(fields["cert_id"], CERT_ID)
        self.assertEqual(fields["verification_url"], VERIFY_URL)
        self.assertIn(CERT_ID, fields["exact_text"])

    def test_png_metadata_is_not_read_as_certificate_text(self):
        meta = PngImagePlugin.PngInfo()
        meta.add_text("cert_id", "ARTP-META-0001")
        meta.add_text("student_name", "Metadata Only")
        png = encoded(Image.new("RGB", (600, 400), "white"), pnginfo=meta)
        for reader in ("rapidocr", "tesseract"):
            with self.subTest(reader):
                text = OCRExtractionEngine.extract_text_from_file(png, "certificate.png", reader)
                self.assertNotIn("ARTP-META-0001", text)
                self.assertNotIn("Metadata Only", text)


if __name__ == "__main__":
    unittest.main()
