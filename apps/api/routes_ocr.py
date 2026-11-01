import hashlib
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pymongo.database import Database

from deps import get_db
from extraction import DEFAULT_ENGINE, extract_document

router = APIRouter()


@router.post("/analyze")
def analyze_certificate_document(
    file: UploadFile = File(description="Certificate image or PDF"),
    db: Database = Depends(get_db),
):
    """
    Module 1 & 2: Certificate Document OCR & Platform Analysis Endpoint
    Computes the document's SHA-256 hash and runs the OCR extraction pipeline to return parsed fields.
    Nothing is verified here.
    """
    file_bytes = file.file.read()
    if not file_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file contains 0 bytes.")

    doc_hash = "0x" + hashlib.sha256(file_bytes).hexdigest()
    extraction_result = extract_document(DEFAULT_ENGINE, file_bytes, filename=file.filename or "")

    db.ocr_extraction_logs.insert_one({
        "doc_hash": doc_hash,
        "filename": file.filename,
        "platform": extraction_result.get("platform"),
        "confidence_score": extraction_result.get("extracted_fields", {}).get("confidence_score", 0),
        "timestamp": datetime.now(timezone.utc)
    })

    return {
        "success": True,
        "doc_hash": doc_hash,
        "filename": file.filename,
        "platform": extraction_result.get("platform"),
        "extracted_fields": extraction_result.get("extracted_fields"),
        "raw_text_snippet": extraction_result.get("raw_text_snippet"),
        "has_raw_text": extraction_result.get("has_raw_text")
    }
