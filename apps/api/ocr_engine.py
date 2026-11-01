import re
import io
import shutil
from typing import Dict, Any, List, Optional

import zxingcpp

from platform_layouts import parse_layout, parse_pdf_layout
from settings import settings

try:
    import cv2
    import numpy as np
except ImportError:
    cv2 = None
    np = None

try:
    import pytesseract
    from PIL import Image
except ImportError:
    pytesseract = None
    Image = None

try:
    import pymupdf as fitz
except ImportError:
    try:
        import fitz
    except ImportError:
        fitz = None

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None

try:
    from rapidocr import RapidOCR
except ImportError:
    RapidOCR = None

# Configure tesseract cmd: the TESSERACT_CMD setting first, then default Windows install dirs.
# Candidates that don't resolve on this machine (e.g. a Windows path in a .env shared with macOS)
# are skipped, leaving pytesseract's default of "tesseract" on PATH.
if pytesseract:
    for tess_candidate in [settings.tesseract_cmd, r"C:\Program Files\Tesseract-OCR\tesseract.exe", r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"]:
        if tess_candidate and shutil.which(tess_candidate):
            pytesseract.pytesseract.tesseract_cmd = tess_candidate
            break


_rapidocr_engine = None


def rapidocr_text(image_bytes: bytes) -> str:
    """Text read by RapidOCR (PaddleOCR PP-OCR models on ONNX Runtime, CPU), one detected line per row."""
    global _rapidocr_engine
    if RapidOCR is None:
        raise RuntimeError("RapidOCR is not installed: install the API requirements (setup.sh / setup.bat)")
    if _rapidocr_engine is None:
        # Loads the bundled ONNX models once per process
        _rapidocr_engine = RapidOCR(params={"Global.log_level": "warning"})
    return "\n".join(_rapidocr_engine(image_bytes).txts or [])


def is_pdf(file_bytes: bytes, filename: str = "") -> bool:
    return filename.lower().endswith(".pdf") or file_bytes.startswith(b"%PDF")


def gray_image(image_bytes: bytes):
    """An image file (PNG, JPEG, ...) as a grayscale numpy array, with transparent areas shown on white."""
    img = Image.open(io.BytesIO(image_bytes))
    if img.has_transparency_data:
        img = Image.alpha_composite(Image.new("RGBA", img.size, "white"), img.convert("RGBA"))
    return np.asarray(img.convert("L"))


def qr_views(gray):
    """
    The image as it is, then copies for codes that cannot be read as they are: a local-threshold
    binarization (out-of-focus photos) and a sharpened copy enlarged up to 2x, at most 4000 px (small or blurred codes).
    """
    yield gray
    yield cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 11, 2)
    scale = max(1.0, min(2.0, 4000 / max(gray.shape)))
    big = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    yield cv2.addWeighted(big, 3, cv2.GaussianBlur(big, (0, 0), 2 * scale), -2, 0)


def image_qr_payloads(gray) -> List[str]:
    """Payloads of the QR codes in a grayscale image (numpy array), from the first view of it that shows any."""
    for view in qr_views(gray):
        payloads = [code.text for code in zxingcpp.read_barcodes(view, formats=zxingcpp.BarcodeFormat.QRCode) if code.text]
        if payloads:
            return list(dict.fromkeys(payloads))
    return []


def qr_payloads(file_bytes: bytes, filename: str = "") -> List[str]:
    """
    Payloads of all QR codes in an image, or in a PDF's embedded images and rendered pages,
    in the order they were found, without repeats. Bytes that are not a readable image raise
    OSError (from Pillow); a broken PDF raises pymupdf.FileDataError.
    """
    if not is_pdf(file_bytes, filename):
        return image_qr_payloads(gray_image(file_bytes))
    payloads = []
    with fitz.open(stream=file_bytes, filetype="pdf") as doc:
        for page in doc:
            for info in page.get_images():
                try:
                    gray = gray_image(doc.extract_image(info[0])["image"])
                except OSError:
                    continue  # a format Pillow cannot open (e.g. JBIG2); the rendered page below still shows it
                payloads += image_qr_payloads(gray)
            zoom = min(150 / 72, 3500 / max(page.rect.width, page.rect.height))
            pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), colorspace=fitz.csGRAY)
            payloads += image_qr_payloads(np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width))
    return list(dict.fromkeys(payloads))


def qr_text(file_bytes: bytes, filename: str = "") -> str:
    """QR payloads as the labelled lines the field parsers take as exactly read (not OCR'd) links."""
    return "".join(f"\nCertificate Verification URL: {p}\nPayload: {p}\n" for p in qr_payloads(file_bytes, filename))


class OCRExtractionEngine:
    """
    Module 1 & 2: Certificate OCR & Platform Detection Engine
    Extracts text, identifies platform markers, and parses key certificate fields
    using advanced image preprocessing and contextual structural extraction.
    """

    @classmethod
    def preprocess_image(cls, image_bytes: bytes):
        """
        Image preprocessing pipeline inspired by Certificate-OCR-System:
        - Grayscale conversion
        - Bilateral filtering (noise reduction while preserving font edges)
        - Adaptive Gaussian Thresholding and Otsu binarization
        - Deskewing scan alignment
        """
        if cv2 is None or np is None or Image is None:
            return Image.open(io.BytesIO(image_bytes)) if Image else None

        nparr = np.frombuffer(image_bytes, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if img is None:
            return None

        # Convert to grayscale
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

        # Bilateral filter removes paper background noise while preserving sharp font outlines
        filtered = cv2.bilateralFilter(gray, 9, 75, 75)

        # Adaptive thresholding for uneven lighting and gradient backgrounds
        adaptive_thresh = cv2.adaptiveThreshold(
            filtered, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY, 31, 15
        )

        return Image.fromarray(adaptive_thresh)

    @classmethod
    def scan_qr_code(cls, img_input) -> Optional[str]:
        """Payload of the first QR code in an image (bytes, PIL Image, or OpenCV BGR/grayscale ndarray), or None."""
        if img_input is None:
            return None
        if isinstance(img_input, bytes):
            gray = gray_image(img_input)
        elif isinstance(img_input, Image.Image):
            gray = np.asarray(img_input.convert("L"))
        else:
            gray = cv2.cvtColor(img_input, cv2.COLOR_BGR2GRAY) if img_input.ndim == 3 else img_input
        payloads = image_qr_payloads(gray)
        return payloads[0] if payloads else None

    @classmethod
    def extract_text_from_file(cls, file_bytes: bytes, filename: str = "", reader: str = "rapidocr") -> str:
        """
        Extracts clean text, clickable links, annotations, and embedded QR codes from PDF or image.
        Uses fast direct PyMuPDF layout extraction for native PDFs, with multi-pass OCR for scans & images.
        """
        # Images: the QR payloads (read exactly) come before the OCR'd text
        if not is_pdf(file_bytes, filename):
            return (qr_text(file_bytes, filename) + "\n" + cls.ocr_image_text(file_bytes, reader)).strip()

        text = ""
        if fitz is not None:
            try:
                doc = fitz.open(stream=file_bytes, filetype="pdf")
                native_text = ""
                for page in doc:
                    # Text in visual reading order (content-stream order breaks when a PDF was edited)
                    try:
                        p_text = page.get_text("text", sort=True)
                        if p_text and p_text.strip():
                            native_text += p_text + "\n"
                            text += p_text + "\n"
                    except Exception:
                        pass

                    # Extract clickable hyperlink annotations
                    try:
                        for link in page.get_links():
                            uri = link.get("uri")
                            if uri:
                                text += f"\nCertificate Verification URL: {uri.strip()}\n"
                    except Exception:
                        pass

                text += qr_text(file_bytes, filename)

                # OCR only scanned PDFs (no text layer; a QR payload or link does not count as text)
                if not native_text.strip():
                    for page in doc:
                        try:
                            images = page.get_images()
                            if len(images) == 1:
                                # A scanned page is one embedded image: OCR the original, not a resampled render
                                page_png = doc.extract_image(images[0][0])["image"]
                            else:
                                zoom = min(250 / 72, 3500 / max(page.rect.width, page.rect.height))
                                page_png = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom)).tobytes("png")
                            page_ocr_txt = cls.ocr_image_text(page_png, reader)
                            if page_ocr_txt.strip():
                                text += "\n" + page_ocr_txt
                        except Exception:
                            pass
                doc.close()
            except Exception:
                pass

        # Fallback to pypdf if text is still empty
        if (not text.strip()) and PdfReader:
            try:
                pdf_reader = PdfReader(io.BytesIO(file_bytes))
                for page in pdf_reader.pages:
                    extracted = page.extract_text()
                    if extracted:
                        text += extracted + "\n"
                    if "/Annots" in page:
                        for annot_ref in page["/Annots"]:
                            annot_obj = annot_ref.get_object()
                            if "/A" in annot_obj and "/URI" in annot_obj["/A"]:
                                uri = str(annot_obj["/A"]["/URI"]).strip()
                                text += f"\nCertificate Verification URL: {uri}\n"
            except Exception:
                pass
        return text

    @classmethod
    def ocr_image_text(cls, image_bytes: bytes, reader: str = "rapidocr") -> str:
        """Text OCR'd from an image: RapidOCR, or Tesseract multi-pass with the OS's own OCR as the fallback."""
        # RapidOCR finds the text regions itself, so one pass is enough
        if reader == "rapidocr":
            return rapidocr_text(image_bytes)

        # Tesseract multi-pass
        if pytesseract and Image:
            collected_ocr_lines = []

            # Pass 1: Direct PIL Image
            try:
                pil_img = Image.open(io.BytesIO(image_bytes))
                t1 = pytesseract.image_to_string(pil_img)
                if t1.strip():
                    collected_ocr_lines.extend(t1.splitlines())
            except Exception:
                pass

            # Pass 2: Grayscale with 1.5x upscaling (clearer font rendering)
            if cv2 is not None and np is not None:
                try:
                    nparr = np.frombuffer(image_bytes, np.uint8)
                    cv_img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
                    if cv_img is not None:
                        gray = cv2.cvtColor(cv_img, cv2.COLOR_BGR2GRAY)
                        scaled = cv2.resize(gray, None, fx=1.5, fy=1.5, interpolation=cv2.INTER_CUBIC)
                        t2 = pytesseract.image_to_string(scaled)
                        if t2.strip():
                            collected_ocr_lines.extend(t2.splitlines())
                except Exception:
                    pass

            # Pass 3: Preprocessed filtered/binarized image
            try:
                processed_img = cls.preprocess_image(image_bytes)
                if processed_img:
                    t3 = pytesseract.image_to_string(processed_img)
                    if t3.strip():
                        collected_ocr_lines.extend(t3.splitlines())
            except Exception:
                pass

            # Deduplicate and merge lines
            unique_lines = []
            for l in collected_ocr_lines:
                clean_l = l.strip()
                if clean_l and clean_l not in unique_lines:
                    unique_lines.append(clean_l)

            if unique_lines:
                return "\n".join(unique_lines)

        # Fallback: OS-native OCR (Windows.Media.Ocr / Apple Vision)
        try:
            native_text = native_os_ocr(image_bytes)
            if native_text and len(native_text) > 10:
                return native_text
        except Exception:
            pass
        return ""

    @classmethod
    def detect_platform(cls, text: str) -> str:
        """
        Module 2: Scans text for platform markers and branding keywords.
        """
        text_lower = text.lower()

        if "infosys" in text_lower or "onwingspan.com" in text_lower or "verify.springboard.com" in text_lower:
            return "Infosys"
        if "coursera" in text_lower or "coursera.org/verify" in text_lower:
            return "Coursera"
        elif "nptel" in text_lower or "swayam" in text_lower or "nptel.ac.in" in text_lower:
            return "NPTEL"
        elif "credly" in text_lower or "google career certificates" in text_lower or "aws certified" in text_lower or "amazon web services" in text_lower or "linux foundation" in text_lower:
            return "Credly"
        elif "cisco" in text_lower or "netacad" in text_lower or "networking academy" in text_lower or "certmetrics" in text_lower:
            if "credly" in text_lower:
                return "Credly"
            return "Cisco"
        elif "udemy" in text_lower or "ude.my" in text_lower or bool(re.search(r'\buc-[a-z0-9-]{4,}', text_lower)):
            return "Udemy"
        elif any(k in text_lower for k in ["university", "institute of technology", "autonomous college", "degree", "academic transcript", "transcript portal", "artportal", "artp-"]):
            return "University"
        else:
            return "Unknown"

    @classmethod
    def parse_certificate_fields(cls, raw_text: str, platform: str) -> Dict[str, Any]:
        """
        Module 1: Structured Attribute Extraction using Contextual Structural Layout Parsing.
        Accurately distinguishes Learner/Candidate Name, Course/Degree Award Title,
        Instructor/Signatory Titles, Certificate ID, Date, and Verification URL.
        """
        fields = {
            "name": None,
            "course": None,
            "cert_id": None,
            "date": None,
            "verification_url": None,
            "platform": platform,
            "confidence_score": 0.0
        }

        norm_text = raw_text.replace('\u2013', '-').replace('\u2014', '-').replace('\u2212', '-')
        lines = [l.strip() for l in norm_text.splitlines() if l.strip()]

        # 0. Signatory / Instructor Exclusion List
        signatory_blacklist = {
            "vice president", "president", "chief executive", "ceo", "cto", "cfo", "coo",
            "senior vice president", "svp", "director", "authorized signature", "training and certification",
            "instructor", "course instructor", "founder", "head of", "secretary", "registrar", "dean", "chancellor",
            "principal", "examination", "requirements", "certification examination", "signature",
            "global head", "general manager", "managing director", "aws training", "laura quintana",
            "cisco networking academy", "cisco systems", "academic affairs",
            "program director", "executive director", "corporate vp", "dr. jonathan tomkin",
            "jonathan tomkin", "dr.", "dr", "ph.d.", "associate director", "research associate professor",
            "associate professor", "assistant professor", "professor", "scott page", "scott e. page",
            "andrew ng", "school of earth", "society, and environment", "complex systems", "political science",
            "department of", "school of", "division of", "university of michigan", "university of illinois"
        }

        # 1. Verification Link Regex
        url_patterns = [
            r"((?:https?://)?(?:www\.)?udemy\.com/certificate/[a-zA-Z0-9_/-]+)",
            r"((?:https?://)?(?:www\.)?ude\.my/[a-zA-Z0-9_/-]+)",
            r"(?:Certificate\s*(?:url|link|verification)[:.\s]*)(https?://[^\s<>\"']+|ude\.my/[^\s<>\"']+|credly\.com/[^\s<>\"']+)",
            r"(?:verify\s*at[:.\s]*|validate\s*at[:.\s]*)(https?://[^\s<>\"']+|ude\.my/[^\s<>\"']+|credly\.com/[^\s<>\"']+)",
            r"(?:ude\s*\.?\s*my\s*/\s*)([a-zA-Z0-9_-]+)",
            r"\b(ude\.my/UC-[a-zA-Z0-9_-]+)\b",
            r"((?:https?://)?(?:www\.)?coursera[\.,]org/verify/[a-zA-Z0-9_/-]+)",
            r"(?:coursera[\.,]org/verify/)([a-zA-Z0-9_/-]+)",
            r"((?:https?://)?(?:www\.)?credly\.com/(?:badges|earner/earned/badge|org/[^/]+/badge)/[a-zA-Z0-9_/-]+)",
            r"((?:https?://)?(?:www\.)?credly\.com/badges/[a-zA-Z0-9_/-]+)",
            r"((?:https?://)?nptel\.ac\.in/noc/Ecertificate/\?q=[a-zA-Z0-9_/-]+)",
            r"((?:https?://)?cp\.certmetrics\.com/cisco/en/public/verify/credential[^\s<>\"']*)",
            r"(https?://[^\s<>\"']+/(?:verify|certificate|badge|credentials|credential)/[a-zA-Z0-9_/-]+)"
        ]
        # QR payloads and PDF link annotations are exact; OCR'd copies of the same URL often are not
        exact_urls = re.findall(r"Certificate Verification URL:\s*(\S+)", norm_text)
        if exact_urls:
            url_patterns = [r"Certificate Verification URL:\s*(\S+)"] + url_patterns
        for pat in url_patterns:
            m_url = re.search(pat, norm_text, re.IGNORECASE)
            if m_url:
                vlink = m_url.group(1).strip().rstrip(".,;)")
                vlink = vlink.replace("coursera,org", "coursera.org").replace("hitps://", "https://")
                if not vlink.startswith("http://") and not vlink.startswith("https://"):
                    if vlink.startswith("ude.my") or "ude.my" in vlink:
                        vlink = "https://" + vlink.lstrip("/")
                    elif vlink.startswith("UC-"):
                        vlink = f"https://ude.my/{vlink}"
                    elif vlink.startswith("coursera.org"):
                        vlink = "https://" + vlink
                    elif "credly.com" in vlink:
                        vlink = "https://" + vlink.lstrip("/")
                    else:
                        vlink = "https://" + vlink
                fields["verification_url"] = vlink
                if "udemy" in vlink.lower() or "ude.my" in vlink.lower():
                    fields["platform"] = "Udemy"
                    platform = "Udemy"
                elif "coursera" in vlink.lower():
                    fields["platform"] = "Coursera"
                    platform = "Coursera"
                elif "nptel" in vlink.lower():
                    fields["platform"] = "NPTEL"
                    platform = "NPTEL"
                elif "credly" in vlink.lower():
                    fields["platform"] = "Credly"
                    platform = "Credly"
                elif "cisco" in vlink.lower() or "netacad" in vlink.lower() or "certmetrics" in vlink.lower():
                    if "credly" not in vlink.lower():
                        fields["platform"] = "Cisco"
                        platform = "Cisco"
                break

        # 2. Certificate ID Regex
        cert_id_patterns = [
            r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})", # UUID first
            r"(ARTP-[A-Za-z0-9_-]+)", # ARTPortal Certificate ID
            r"(?:ude\.my\/|udemy\.com\/certificate\/)(UC-[a-zA-Z0-9_-]{6,50})", # Direct Udemy link
            r"\b(UC-[a-zA-Z0-9_-]{6,50})\b", # Full Udemy UC- ID
            r"(?:coursera[\.,]org\/verify\/|verify at coursera[\.,]org\/verify\/|verify\/)([a-zA-Z0-9_-]{6,36})",
            r"(NPTEL\d{2}[A-Za-z0-9]+)", # NPTEL
            r"(?:Validation Number|Validation No|Verification Code|Badge ID|Digest ID|Certificate ID|Cert ID|Certificate No|Cert No)[:.\s-]*([A-Za-z0-9_-]*\d[A-Za-z0-9_-]*)",
            r"(?:Roll No|Registration No)[:.\s-]*([A-Za-z0-9_-]*\d[A-Za-z0-9_-]*)"
        ]

        for pat in cert_id_patterns:
            match = re.search(pat, norm_text, re.IGNORECASE)
            if match:
                raw_id = match.group(1).strip()
                if platform == "Coursera" and len(raw_id) >= 10:
                    raw_id = raw_id.replace(" ", "")
                fields["cert_id"] = raw_id
                break

        if not fields["cert_id"] and fields["verification_url"]:
            m_id = re.search(r'([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|UC-[a-zA-Z0-9_-]+|[A-Za-z0-9]{8,24})', fields["verification_url"], re.I)
            if m_id:
                fields["cert_id"] = m_id.group(1).strip()

        if fields["cert_id"] and not fields["verification_url"]:
            cid = fields["cert_id"]
            if cid.upper().startswith("UC-"):
                fields["verification_url"] = f"https://ude.my/{cid}"
                fields["platform"] = "Udemy"
                platform = "Udemy"
            elif cid.upper().startswith("NPTEL"):
                fields["verification_url"] = f"https://nptel.ac.in/noc/Ecertificate/?q={cid}"
                fields["platform"] = "NPTEL"
                platform = "NPTEL"
            elif platform == "Coursera":
                fields["verification_url"] = f"https://www.coursera.org/verify/{cid}"
            elif platform == "Credly" or len(cid) == 36:
                fields["verification_url"] = f"https://www.credly.com/badges/{cid}"
                fields["platform"] = "Credly"
                platform = "Credly"

        # 3. Date Regex
        date_patterns = [
            r"(?:Date|Date of Conferment|completed on|Issue Date|Date of Issue|on)[:.\s-]*(\d{4}-\d{2}-\d{2})",
            r"\b(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\b",
            r"\b((?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},?\s+\d{4})\b",
            r"\b((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\.?\s+\d{1,2},?\s+\d{4})\b",
            r"\b((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z.]*\s+\d{1,2}(?:[.,]?\s+\d{4})?)\b",
            r"\b(\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z.]*\s+\d{4})\b"
        ]

        for pat in date_patterns:
            match = re.search(pat, raw_text, re.IGNORECASE)
            if match:
                fields["date"] = match.group(1).strip().rstrip(".,")
                break

        # 4. Coursera Dedicated Spatial Parser
        if fields["platform"] == "Coursera" or "coursera" in norm_text.lower():
            desc_idx = -1
            for idx, l in enumerate(lines):
                if re.search(r'(?:an\s+online\s+non-credit\s+course|a\s+\d+[\s-]week\s+online\s+non-credit|authorized\s+by|offered\s+through\s+coursera)', l, re.I):
                    desc_idx = idx
                    break

            boilerplate_skips = [
                "has successfully completed", "successfully completed", "has completed", "completed", "course",
                "certificate", "course certificate", "specialization certificate", "statement of accomplishment",
                "this is to certify that", "certifies that", "illinois", "michigan", "university"
            ]

            if desc_idx > 0:
                cand_course = lines[desc_idx - 1].strip()
                cand_name = None
                for prev_i in range(desc_idx - 2, -1, -1):
                    prev_l = lines[prev_i].strip()
                    prev_l_lower = prev_l.lower()
                    if (not re.search(r'\b\d{4}\b|\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b', prev_l, re.I) and
                        not any(bp in prev_l_lower for bp in boilerplate_skips) and
                        not any(sig in prev_l_lower for sig in signatory_blacklist)):
                        cand_name = prev_l
                        break

                if cand_course and not re.search(r'\b\d{4}\b', cand_course) and not any(bp == cand_course.lower() for bp in ["course certificate", "statement of accomplishment"]):
                    fields["course"] = cand_course
                if cand_name:
                    fields["name"] = cand_name

        # 5. General Layout & Anchor Parsing (for Udemy, Cisco, NPTEL, Credly, University)
        if not fields["name"] or not fields["course"]:
            for idx, line in enumerate(lines):
                m_recip = re.search(r'^(?:this\s+is\s+to\s+certify\s+that|certifies\s+that|presented\s+to|proudly\s+presented\s+to|awarded\s+to|this\s+(?:certificate|badge|award)\s+is\s+(?:awarded|presented)\s+to)[:.\s-]*\s*(.*)$', line, re.I)
                if m_recip:
                    inline_name = m_recip.group(1).strip()
                    if inline_name and len(inline_name) >= 3 and not re.search(r'\b(?:course|certificate|university)\b', inline_name, re.I):
                        fields["name"] = inline_name
                        break
                    elif idx + 1 < len(lines):
                        next_l = lines[idx + 1].strip().lstrip(':').lstrip('.').strip()
                        if len(next_l) >= 3 and not re.search(r'\d|\b(?:course|certificate)\b', next_l, re.I):
                            fields["name"] = next_l
                            break

        if not fields["course"]:
            m_cisco = re.search(r'(?:completing the Cisco Networking Academy[®\s]*)(.+?)(?:\s+course|\s+curriculum|[\r\n]|$)', raw_text, re.I)
            if m_cisco:
                fields["course"] = m_cisco.group(1).strip()
            else:
                m_udemy = re.search(r'(?:total\s+hours\s+of|successfully\s+completed\s+the\s+online\s+course|completed\s+the\s+course|for\s+successfully\s+completing\s+the\s+course)\s+[\"\']?([A-Za-z0-9\s:,\-\'.&]{4,80}?)(?:[\"\']?\s+(?:online\s+course|on\b|with\b|authorized\s+by)|$)', raw_text, re.I)
                if m_udemy:
                    fields["course"] = m_udemy.group(1).strip()

        # Fallback Industry Certifications
        if not fields["course"]:
            cert_title_patterns = [
                r'(?:recognized as an|recognized as a|credential of|certified as)?\s*([A-Za-z0-9 \t–-]+? Certified [A-Za-z0-9 \t–-]+?)(?:[\r\n]|$|\s+certification|\s+examination|\s+on\s+)',
                r'(?:awarded the credential|awarded the certification of|awarded the certificate of)\s*[\r\n]+([A-Za-z0-9\s:,\-\'.&]{4,80})',
                r'(?:conferred the degree of|admitted to the degree of)\s*[\r\n]+([A-Za-z0-9\s:,\-\'.&]{4,80})',
                r'(?:Certificate of Completion for|completion of)\s+[\"\']?([A-Za-z0-9\s:,\-\'.&]{4,80})[\"\']?',
                r'(?:course title|degree of|program)[:.\s-]*([A-Za-z0-9\s:,\-\'.&]{4,80})'
            ]
            for pat in cert_title_patterns:
                m = re.search(pat, raw_text, re.I)
                if m:
                    c_cand = m.group(1).strip()
                    if len(c_cand) > 3 and not any(sig in c_cand.lower() for sig in signatory_blacklist):
                        fields["course"] = c_cand
                        break

        # Fallback Candidate Name Regex
        if not fields["name"]:
            for pat in [
                r'(?:Candidate(?:\s*Name)?|Student(?:\s*Name)?|Learner(?:\s*Name)?|Participant(?:\s*Name)?|Recipient(?:\s*Name)?|Name)[:.\s-]*([A-Za-z\t .\x27-]{2,45})(?:[\r\n]|$)',
                r'([A-Za-z\t .\x27-]{3,45})\s*[\r\n]+\s*(?:has successfully completed|has completed|has earned the)',
                r'(?:conferred upon|awarded upon|issued to|grant to|granted to|given to)[:.\s-]*[\r\n]*([A-Za-z\t .\x27-]{2,45})(?:[\r\n]|$)'
            ]:
                m = re.search(pat, raw_text, re.I)
                if m:
                    c = m.group(1).strip()
                    if len(c) >= 3 and not any(sig in c.lower() for sig in signatory_blacklist):
                        fields["name"] = c
                        break

        if fields["course"]:
            fields["course"] = re.split(r"\n\s*(?:Classification|Grade|Date of Conferment|Certificate ID)\b", fields["course"], maxsplit=1, flags=re.I)[0].strip()
            fields["course"] = re.sub(r'\s+(?:course|curriculum)$', '', fields["course"], flags=re.I).strip()

        fields["raw_text"] = raw_text
        score = 0.5
        if fields["name"]:
            score += 0.25
        if fields["course"]:
            fields["course"] = re.split(r"\n\s*(?:Classification|Grade|Date of Conferment|Certificate ID)\b", fields["course"], maxsplit=1, flags=re.I)[0].strip()
            score += 0.25
        if fields["cert_id"]:
            score += 0.25
        fields["confidence_score"] = round(min(1.0, score), 2)
        return fields

    @classmethod
    def pdf_text_layer(cls, file_bytes: bytes, sort: bool) -> str:
        """A PDF's own text (no OCR); "" for images. sort=False keeps the order the generator wrote it in."""
        if not file_bytes.startswith(b"%PDF") or fitz is None:
            return ""
        with fitz.open(stream=file_bytes, filetype="pdf") as doc:
            return "\n".join(page.get_text("text", sort=sort) for page in doc)

    @classmethod
    def pdf_lines(cls, file_bytes: bytes) -> List[tuple]:
        """(x0, y0, x1, y1, text) of every text line on a PDF's first page; [] for images."""
        if not file_bytes.startswith(b"%PDF") or fitz is None:
            return []
        with fitz.open(stream=file_bytes, filetype="pdf") as doc:
            page = doc[0]
            # Text bboxes ignore the PDF /Rotate flag; compare lines in displayed coordinates.
            return [(*(fitz.Rect(line["bbox"]) * page.rotation_matrix), "".join(span["text"] for span in line["spans"]))
                    for block in page.get_text("dict")["blocks"] for line in block.get("lines", [])]

    @classmethod
    def exactly_read_text(cls, file_bytes: bytes, raw_text: str) -> str:
        """Text known to be read without OCR: QR payloads, PDF links and a PDF's own text layer."""
        exact = re.findall(r"Certificate Verification URL:\s*(\S+)", raw_text or "")
        exact.append(cls.pdf_text_layer(file_bytes, sort=True))
        return "\n".join(exact)

    @classmethod
    def process_certificate(cls, file_bytes: bytes, filename: str = "", reader: str = "rapidocr") -> Dict[str, Any]:
        """
        End-to-end extraction pipeline:
        File -> Text -> Platform Detection -> Structured Field Extraction.
        """
        raw_text = cls.extract_text_from_file(file_bytes, filename, reader)
        platform = cls.detect_platform(raw_text)
        parsed = cls.parse_certificate_fields(raw_text, platform)
        # Official layouts of supported platforms are parsed exactly; generic heuristics fill the rest.
        # A PDF's text in generator order keeps multi-column layouts (e.g. Coursera Specializations) intact.
        parsed.update(parse_layout(parsed["platform"], raw_text))
        parsed.update(parse_layout(parsed["platform"], cls.pdf_text_layer(file_bytes, sort=platform == "Infosys")))
        parsed.update(parse_pdf_layout(parsed["platform"], cls.pdf_lines(file_bytes)))
        if (file_bytes.startswith(b"%PDF") and cls.pdf_text_layer(file_bytes, sort=True).strip()
                and (not parsed.get("name") or not parsed.get("course"))):
            # A partial text layer can omit labels painted into the background.
            # Read displayed pages too; names/titles still come only from the document.
            with fitz.open(stream=file_bytes, filetype="pdf") as document:
                rendered = []
                for page in document:
                    zoom = min(200 / 72, 3500 / max(page.rect.width, page.rect.height))
                    rendered.append(cls.ocr_image_text(page.get_pixmap(matrix=fitz.Matrix(zoom, zoom)).tobytes("png"), reader))
            visual_text = "\n".join(rendered)
            visual_fields = cls.parse_certificate_fields(visual_text, parsed["platform"])
            visual_fields.update(parse_layout(parsed["platform"], visual_text))
            for key in ("name", "course"):
                if visual_fields.get(key):
                    parsed[key] = visual_fields[key]
            parsed["raw_text"] += "\nRendered page OCR:\n" + visual_text
            parsed["rendered_page_ocr"] = True
            parsed["confidence_score"] = min(1.0, 0.5 + 0.25 * sum(bool(parsed.get(key)) for key in ("name", "course", "cert_id")))
        if platform == "Infosys":
            from infosys import credential_fields, compare_claims
            claims = []
            parsed["printed_fields"] = {key: parsed.get(key) for key in ("name", "course")}
            parsed["qr_credentials"] = []
            for payload in qr_payloads(file_bytes, filename):
                fields = credential_fields(payload)
                if fields:
                    claims.append(fields)
                    parsed["qr_credentials"].append(payload)
            if claims:
                # Multiple differing credentials must never silently choose a recipient.
                conflicts = compare_claims(parsed, claims[0])
                if any(item != claims[0] for item in claims[1:]):
                    conflicts.append("multiple_credentials")
                parsed["qr_fields"] = claims[0]
                parsed["qr_conflicts"] = conflicts
                parsed["qr_signature_verified"] = False
                parsed["qr_evidence_note"] = "QR claims decoded locally; issuer signature has not been verified."
                if not conflicts:
                    for key in ("name", "course"):
                        if not parsed.get(key) and claims[0].get(key):
                            parsed[key] = claims[0][key]
        parsed["exact_text"] = cls.exactly_read_text(file_bytes, raw_text)

        return {
            "success": True,
            "platform": platform,
            "extracted_fields": parsed,
            "raw_text_snippet": raw_text[:500] if raw_text else "",
            "has_raw_text": bool(raw_text.strip())
        }
