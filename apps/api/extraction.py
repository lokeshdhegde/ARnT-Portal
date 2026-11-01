"""Local CPU-only certificate extraction. No hosted model or API key is used."""
import io
from typing import Dict, Any
import pymupdf
import pytesseract
from PIL import Image
from ocr_engine import OCRExtractionEngine, RapidOCR
from platform_layouts import parse_layout

class ExtractionError(Exception):
    pass

OCR_READERS = ("rapidocr", "tesseract")
ENGINES = OCR_READERS
DEFAULT_ENGINE = "rapidocr"
PDF_DPI = 200
MAX_SIDE = 2400

def tesseract_installed():
    try:
        pytesseract.get_tesseract_version()
        return True
    except (pytesseract.TesseractNotFoundError, OSError):
        return False

def engine_available(engine):
    return RapidOCR is not None if engine == "rapidocr" else tesseract_installed() if engine == "tesseract" else False

def engine_status():
    return {e: {"available": engine_available(e), "label": "RapidOCR" if e == "rapidocr" else "Tesseract OCR", "missing": "local OCR installation"} for e in ENGINES}

def is_pdf(data, filename=""):
    return data.startswith(b"%PDF") or filename.lower().endswith(".pdf")

def document_png(data, filename=""):
    if is_pdf(data, filename):
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            return doc[0].get_pixmap(dpi=PDF_DPI).tobytes("png")
    image=Image.open(io.BytesIO(data)).convert("RGB")
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    out=io.BytesIO(); image.save(out,"PNG"); return out.getvalue()

def printed_links_text(file_bytes: bytes, filename: str = "") -> str:
    """QR payload and PDF text/links: exact machine-readable data that needs no OCR."""
    parts = []
    if is_pdf(file_bytes, filename):
        with pymupdf.open(stream=file_bytes, filetype="pdf") as doc:
            for page in doc:
                parts.append(page.get_text("text", sort=True))
                parts.extend(link["uri"] for link in page.get_links() if link.get("uri"))
    qr = OCRExtractionEngine.scan_qr_code(document_png(file_bytes, filename))
    if qr:
        parts.append(qr)
    return "\n".join(parts)



def read_in_order(engines, file_bytes, filename=""):
    failures=[]
    for engine in engines:
        if engine not in ENGINES:
            failures.append({"engine":engine,"error":"Unsupported local OCR engine"}); continue
        try:
            result=OCRExtractionEngine.process_certificate(file_bytes, filename, reader=engine)
            if not result.get("has_raw_text"):
                raise ExtractionError("No readable text found")
            return {**result,"engine":engine,"fallbacks":failures}
        except Exception as error:
            failures.append({"engine":engine,"error":str(error)})
    raise ExtractionError("; ".join(f["error"] for f in failures))

def _semantic_finish(read, file_bytes, filename):
    from semantic_extraction import enhance
    return enhance(read, file_bytes, filename)

def extract_document(engine, file_bytes, filename=""):
    if engine not in ENGINES:
        raise ExtractionError("Choose rapidocr or tesseract")
    readers = [engine, *(other for other in ENGINES if other != engine and engine_available(other))]
    first = read_in_order(readers, file_bytes, filename)
    fields = first.get("extracted_fields", {})
    first["readers_used"] = [first["engine"]]
    if fields.get("name") and fields.get("course"):
        return _semantic_finish(first, file_bytes, filename)
    # Retry incomplete local readings too, not only a reader that raises an exception.
    remaining = [reader for reader in readers if reader != first["engine"]]
    if not remaining:
        return _semantic_finish(first, file_bytes, filename)
    try:
        second = read_in_order(remaining, file_bytes, filename)
    except ExtractionError:
        return _semantic_finish(first, file_bytes, filename)
    first["readers_used"].append(second["engine"])
    other = second.get("extracted_fields", {})
    quality = lambda f: sum(bool(f.get(key)) for key in ("name", "course", "cert_id"))
    if quality(other) > quality(fields):
        second["readers_used"] = first["readers_used"]
        second["fallbacks"] = first["fallbacks"] + [{"engine": first["engine"], "error": "Incomplete candidate/course reading"}] + second["fallbacks"]
        return _semantic_finish(second, file_bytes, filename)
    return _semantic_finish(first, file_bytes, filename)

def second_look_engines(first):
    tried={first["engine"],*first.get("readers_used", []),*(f["engine"] for f in first.get("fallbacks",[]))}
    return [e for e in ENGINES if e not in tried and engine_available(e)]

def read_official_copy(engine, file_bytes, platform, filename="official.jpg"):
    reader=engine if engine in ENGINES else DEFAULT_ENGINE
    result=extract_document(reader,file_bytes,filename)
    fields = {**result["extracted_fields"], **parse_layout(platform, result["extracted_fields"].get("raw_text", ""))}
    return {**fields,"read_by":result["engine"],"note":None}
