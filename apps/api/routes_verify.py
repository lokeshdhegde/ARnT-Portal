"""
Public verification: by certificate ID, by SHA-256 hash, by uploaded document or by QR code, plus the
statistics, history and activity feeds shown on the dashboards.
"""
import base64
import hashlib
import io
import re
from datetime import datetime, timezone
from typing import Literal, NamedTuple, Optional, Union

import pymupdf
import qrcode
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from pymongo.database import Database
from starlette.datastructures import UploadFile as FormFile

from cross_verifier import PlatformCrossVerifier
from decision_engine import VerificationDecisionEngine, stored_file
from deps import get_db
from extraction import DEFAULT_ENGINE, ENGINES, engine_status
from ocr_engine import qr_payloads
from infosys import credential_fields
from official_records import link_target
from settings import settings
from verdicts import blockchain_info_for, chain_verdict, decide, record_verdict
from upload_store import find_record, persist_upload_result, stored_result
from decision_engine import known_file

router = APIRouter()

@router.get("/conflicts")
def credential_conflicts(db: Database = Depends(get_db)):
    from credential_conflicts import conflict_alerts
    return conflict_alerts(db)


FLAGGED_VERDICTS = ["TAMPERED_OR_NOT_FOUND", "NOT_FOUND", "REVOKED", "FAKE", "FORGED", "SUSPICIOUS"]
# What the QR code on our certificates carries: the verification page link (from any host, since the
# LAN address changes) or the bare certificate ID
OWN_CERTIFICATE = re.compile(r"^(?:\S*/verify/)?(ARTP-[A-Z0-9-]+)/?$", re.I)


class Upload(NamedTuple):
    content: bytes
    filename: str


class UploadOrJson:
    """
    Dependency for endpoints that take either a multipart file upload (form field "file") or a JSON object
    of `model`; it gives an Upload or the parsed model. `openapi` documents both forms for /docs.
    """

    def __init__(self, model: type[BaseModel]):
        self.model = model
        file_form = {"type": "object", "properties": {"file": {"type": "string", "format": "binary"}}, "required": ["file"]}
        self.openapi = {"requestBody": {"required": True, "content": {
            "multipart/form-data": {"schema": file_form},
            "application/json": {"schema": model.model_json_schema()},
        }}}

    async def __call__(self, request: Request):
        if request.headers.get("content-type", "").startswith("multipart/form-data"):
            async with request.form() as form:  # closes the uploaded files' spool on exit
                file = form.get("file")
                if not isinstance(file, FormFile):
                    raise RequestValidationError([{"type": "missing", "loc": ("body", "file"), "msg": "Field required", "input": None}])
                return Upload(await file.read(), file.filename or "")
        try:
            return self.model.model_validate_json(await request.body())
        except ValidationError as e:
            raise RequestValidationError([{**error, "loc": ("body", *error["loc"])} for error in e.errors(include_url=False)])


class HashQuery(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    hash: str = Field(min_length=1, description="SHA-256 hex digest, with or without 0x")


HASH_INPUT = UploadOrJson(HashQuery)


class QrPayload(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    payload: str = Field(min_length=1, description="Text of the QR code, when it was decoded on the device")


QR_INPUT = UploadOrJson(QrPayload)


def verify_url(cert_id: str) -> str:
    """The certificate's public verification page; its QR code encodes this."""
    return f"{settings.verify_base_url}/verify/{cert_id}"


def log_verification(db: Database, request: Request, query_type: str, query_value: str, verdict: str, **details):
    db.verification_logs.insert_one({
        "query_type": query_type,
        "query_value": query_value,
        **details,
        "verdict": verdict,
        "source_ip": request.client.host,
        "timestamp": datetime.now(timezone.utc),
    })


def lookup_by_id(db: Database, cert_id: str):
    """(HTTP status, result) of looking a certificate up by its ID in the registry and on the blockchain."""
    cert = find_record(db, cert_id)
    if not cert:
        return 404, {**decide("lookup", query="id", government_document=False), "status": "NOT_FOUND", "cert_id": cert_id}

    blockchain_info = blockchain_info_for(cert.get("cert_hash"))
    decision = record_verdict(cert, blockchain_info)
    return 200, {
        **decision,
        **stored_result(db, cert, decision["verdict"]),
        "certificate": {
            "cert_id": cert.get("cert_id"),
            "student_name": cert.get("student_name"),
            "student_id": cert.get("student_id"),
            "course_name": cert.get("course_name"),
            "issue_date": cert.get("issue_date"),
            "grade": cert.get("grade"),
            "institution_name": cert.get("institution_name") or "Verified Institution",
            "platform": cert.get("platform"),
            "cert_hash": cert.get("cert_hash"),
            "status": cert.get("status"),
            "tx_hash": cert.get("tx_hash"),
            "ipfs_cid": cert.get("ipfs_cid", ""),
        },
        "blockchain": blockchain_info,
        "verification_url": verify_url(cert_id),
        "verification_link_opened": cert.get("verification_link_opened"),  # the issuing platform's own page, if any
        **known_file(cert),
    }


@router.get("/id/{cert_id}")
def verify_by_id(cert_id: str, request: Request, response: Response, db: Database = Depends(get_db)):
    """Looks a certificate up by its ID in the institution registry and checks its state on the blockchain."""
    status, result = lookup_by_id(db, cert_id)
    log_verification(db, request, "id", cert_id, result["verdict"], cert_hash=(result.get("certificate") or {}).get("cert_hash"))
    response.status_code = status
    return result


@router.post("/hash", openapi_extra=HASH_INPUT.openapi)
def verify_by_hash(
    request: Request,
    body: Union[Upload, HashQuery] = Depends(HASH_INPUT),
    db: Database = Depends(get_db),
):
    """Checks a SHA-256 hash (or the hash of an uploaded file) against the registry, DigiLocker and the blockchain."""
    bare = (hashlib.sha256(body.content).hexdigest() if isinstance(body, Upload) else body.hash.lower()).removeprefix("0x")
    cert_hash = f"0x{bare}"
    stored_as = {"$in": [cert_hash, bare]}  # hashes are stored with or without the 0x prefix

    blockchain_info = blockchain_info_for(cert_hash)
    cert = db.certificates.find_one({"issued_document_hash": cert_hash}) or db.certificates.find_one(stored_file(cert_hash))
    government_document = None if cert else db.government_documents.find_one({"doc_hash": stored_as})
    if cert:
        if cert.get("certificate_type") == "FirstParty":
            blockchain_info = blockchain_info_for(cert.get("cert_hash"))
        result = record_verdict(cert, blockchain_info)
        certificate = {
            "cert_id": cert.get("cert_id"),
            "student_name": cert.get("student_name"),
            "course_name": cert.get("course_name"),
            "issue_date": cert.get("issue_date"),
            "cert_hash": cert.get("cert_hash"),
            "status": cert.get("status"),
        }
    elif government_document:
        result = decide("lookup", query="hash", government_document=True)
        certificate = {
            "cert_id": government_document.get("doc_id"),
            "student_name": government_document.get("student_name"),
            "course_name": f"B.Tech Semester {government_document.get('semester')} Marksheet (SGPA {government_document.get('sgpa')})",
            "issue_date": government_document.get("issue_date"),
            "cert_hash": government_document.get("doc_hash"),
            "status": "VERIFIED",
        }
    elif blockchain_info["exists_on_chain"]:
        result, certificate = chain_verdict(blockchain_info), None
    else:
        result, certificate = decide("lookup", query="hash", government_document=False), None

    log_verification(db, request, "hash", cert_hash, result["verdict"])
    return {**result, **(stored_result(db, cert, result["verdict"], cert_hash) if cert else {}),
            "hash": cert_hash, "certificate": certificate, "blockchain": blockchain_info,
            **(known_file(cert) if cert else {})}


def verifiable(payload: str) -> bool:
    """Whether a QR payload names one of our certificates or a supported platform's certificate."""
    return bool(OWN_CERTIFICATE.match(payload) or link_target(payload)[0] or credential_fields(payload))


def verify_qr_payload(db: Database, payload: str):
    """(HTTP status, result) for a QR payload: our certificate, a supported platform's verification link, or anything else."""
    if credential_fields(payload):
        return 200, PlatformCrossVerifier.verify_infosys({"qr_credentials": [payload]}, qr_only=True)
    own = OWN_CERTIFICATE.match(payload)
    if own:
        return lookup_by_id(db, own.group(1))
    if link_target(payload)[0]:
        return 200, PlatformCrossVerifier.verify_by_link(payload, {"link_only": True})
    return 200, decide("qr", payload=payload)


@router.post("/scan-qr", openapi_extra=QR_INPUT.openapi)
def scan_qr(
    request: Request,
    response: Response,
    body: Union[Upload, QrPayload] = Depends(QR_INPUT),
    db: Database = Depends(get_db),
):
    """
    Verifies what a QR code points to: an ARTPortal certificate (its verification link or ID), a Coursera, Udemy,
    NPTEL or Credly verification link, or anything else (UNVERIFIED). Send a photo, screenshot or PDF showing the
    code, or the text already decoded from it. Returns that check's result plus "qr_payload".
    """
    if isinstance(body, QrPayload):
        payload = body.payload
    else:
        try:
            payloads = qr_payloads(body.content, body.filename)
        except (OSError, pymupdf.FileDataError):  # Pillow / PyMuPDF cannot open it
            raise HTTPException(status_code=422, detail="Could not read this file as an image or PDF.") from None
        if not payloads:
            raise HTTPException(status_code=422, detail="No QR code found. Hold the code flat and in focus so it fills more of the picture, or upload a screenshot or the PDF.")
        infosys_payloads = [p for p in payloads if credential_fields(p)]
        if len(set(infosys_payloads)) > 1:
            result = PlatformCrossVerifier.verify_infosys({"qr_credentials": infosys_payloads}, qr_only=True)
            log_verification(db, request, "qr", "multiple Infosys credentials", result["verdict"])
            return persist_upload_result(db, body.content, body.filename, result, scope="qr")
        payload = next((p for p in payloads if verifiable(p)), payloads[0])
        if link_target(payload)[0]:
            # A valid badge URL authenticates its issuer record, not the fields on
            # the uploaded certificate. Compare those fields even in Scan QR.
            result = VerificationDecisionEngine.evaluate_document(body.content, body.filename, db)
            log_verification(db, request, "qr", payload, result["verdict"], cert_hash=result["doc_hash"])
            return {**result, "qr_payload": payload}
    status, result = verify_qr_payload(db, payload)
    log_verification(db, request, "qr", payload, result["verdict"])
    response.status_code = status
    result = {**result, "qr_payload": payload, "verification_scope": "qr"}
    if isinstance(body, Upload):
        result = persist_upload_result(db, body.content, body.filename, result, scope="qr")
    return result


@router.get("/qr/{cert_id}", response_class=Response, responses={200: {"content": {"image/png": {}}}})
def certificate_qr(cert_id: str, format: Optional[str] = Query(None, description='"json" for a data URL instead of the PNG')):
    """QR code of the certificate's public verification page, for scanning with a phone."""
    url = verify_url(cert_id)
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_H, box_size=10, border=4)
    qr.add_data(url)
    png = io.BytesIO()
    qr.make_image(fill_color="#1a3a5c", back_color="white").save(png, format="PNG")
    if format == "json":
        data_url = "data:image/png;base64," + base64.b64encode(png.getvalue()).decode()
        return JSONResponse({"cert_id": cert_id, "verification_url": url, "qr_base64": data_url})
    return Response(png.getvalue(), media_type="image/png")


@router.get("/stats")
def verification_stats(db: Database = Depends(get_db)):
    """Public totals for the portal dashboard."""
    return {
        "total_issued_certificates": db.certificates.count_documents({}),
        "successful_verifications": db.verification_logs.count_documents({"verdict": "VERIFIED"}),
        "flagged_or_tampered": db.verification_logs.count_documents({"verdict": {"$in": FLAGGED_VERDICTS}}),
        "registered_institutions": db.institutions.count_documents({}),
    }


@router.get("/history")
def verification_history(limit: int = Query(50, ge=1), db: Database = Depends(get_db)):
    """The latest verification lookups, newest first."""
    logs = [{**doc, "_id": str(doc["_id"])} for doc in db.verification_logs.find().sort("timestamp", -1).limit(limit)]
    return {"history": logs, "total": len(logs)}


def iso_time(value) -> str:
    """A stored timestamp as ISO 8601 text; a record without one counts as just now."""
    return value.isoformat() if isinstance(value, datetime) else str(value or datetime.now(timezone.utc).isoformat())


@router.get("/activity")
def verification_activity(limit: int = Query(30, ge=1), db: Database = Depends(get_db)):
    """Verifications, issuances and revocations as one feed, newest first."""
    events = [
        {
            "id": str(doc["_id"]),
            "type": "verification",
            "action": f"Verified credential ({doc.get('verdict', 'COMPLETED')})",
            "target": doc.get("query_value") or doc.get("cert_hash") or "Credential",
            "verdict": doc.get("verdict"),
            "timestamp": iso_time(doc.get("timestamp")),
        }
        for doc in db.verification_logs.find().sort("timestamp", -1).limit(limit)
    ]
    events += [
        {
            "id": f"cert-{doc['_id']}",
            "type": "issuance",
            "action": "Revoked credential" if doc.get("is_revoked") else "Issued credential on ledger",
            "target": f"{doc.get('cert_id')} - {doc.get('student_name')}",
            "verdict": "REVOKED" if doc.get("is_revoked") else "ISSUED",
            "timestamp": iso_time(doc.get("created_at")),
        }
        for doc in db.certificates.find().sort("created_at", -1).limit(limit)
    ]
    events.sort(key=lambda event: event["timestamp"], reverse=True)
    return {"activity": events[:limit]}


@router.post("/evaluate")
def evaluate_document(
    request: Request,
    file: UploadFile = File(..., description="Certificate image or PDF"),
    engine: Literal[ENGINES] = Form(DEFAULT_ENGINE),
    student_wallet: Optional[str] = Form(None),
    force_recheck: bool = Form(False),
    db: Database = Depends(get_db),
):
    """
    Full verification of an uploaded certificate: document hash, registry record, field extraction with the
    chosen engine, the issuing platform's official record, and the blockchain.
    """
    content = file.file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    result = VerificationDecisionEngine.evaluate_document(
        file_bytes=content,
        filename=file.filename or "",
        mongo_db=db,
        student_wallet=student_wallet,
        engine=engine,
        bypass_cache=force_recheck,
    )
    log_verification(db, request, "upload", result["record_id"], result["verdict"],
                     cert_hash=result["doc_hash"], filename=file.filename)
    return result


@router.get("/engines")
def extraction_engines():
    """Extraction engines and whether each one can be used (installed locally)."""
    return engine_status()
