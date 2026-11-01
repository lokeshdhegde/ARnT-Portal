"""
First-party certificates: issuing, revoking and editing them (institution and admin profiles), the signed-in
student's vault, the downloadable certificate image, and the public registry records and statistics.
"""
import datetime
import re
import secrets
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from pymongo import ReturnDocument
from pymongo.database import Database

from blockchain import issue_first_party, record_hash, revoke_certificate as revoke_on_chain
from certificate_renderer import render_certificate_png
from deps import get_db, require_roles
from settings import settings
from upload_store import find_record, saved_upload
from institution_access import require_record_owner
from issued_documents import MAX_DOCUMENT_BYTES, save_document, validate_document

router = APIRouter()
from course_issuance import router as course_router
router.include_router(course_router)

ZERO_ADDRESS = "0x0000000000000000000000000000000000000000"
WALLET = r"^(0x[0-9a-fA-F]{40})?$"
PLATFORMS = ["Coursera", "Udemy", "NPTEL", "Credly", "Cisco", "Infosys", "University"]
SEARCH_FIELDS = ["student_name", "course_name", "cert_id", "claimed_cert_id", "cert_hash", "institution_name", "filename"]
# Records their issuer confirmed and nobody revoked
VERIFIED_RECORDS = {"status": {"$in": ["VERIFIED", "ISSUED"]}, "is_revoked": {"$ne": True}}


class IssueRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    student_name: str = Field(min_length=1, max_length=200)
    student_id: str = Field(min_length=1, max_length=100)
    course_name: str = Field(min_length=1, max_length=500)
    grade: str = "First Class with Distinction"
    issue_date: str = Field("", description="YYYY-MM-DD; empty means today")
    student_email: str = Field("", description="Shows the certificate in the vault of the student profile with this email")
    student_wallet: str = Field("", pattern=WALLET, description="The student's Ethereum address (optional)")

    @field_validator("issue_date")
    @classmethod
    def valid_date(cls, value):
        if value:
            datetime.date.fromisoformat(value)
        return value

    @field_validator("student_email")
    @classmethod
    def valid_email(cls, value):
        if value and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError("Enter a valid student email.")
        return value.lower()


class InstitutionAssignmentRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    institution_id: str = Field(min_length=1, max_length=200)
    student_id: str = Field("", max_length=100)


class RevokeRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    cert_id: str = Field("", description="Certificate ID or hash; either this or cert_hash is required")
    cert_hash: str = ""
    reason: str = "Revocation / Academic Integrity Review"


class CertificateEdit(BaseModel):
    """Record metadata that may be corrected; certificate IDs, hashes and the verification status cannot be edited."""
    student_name: Optional[str] = None
    course_name: Optional[str] = None
    institution_name: Optional[str] = None
    issue_date: Optional[str] = None
    platform: Optional[str] = None
    grade: Optional[str] = None
    student_id: Optional[str] = None
    verification_url: Optional[str] = None
    details: Optional[str] = None


def now():
    return datetime.datetime.now(datetime.timezone.utc)


def matching(identifier: str) -> dict:
    """Filter for a certificate by its ID or its hash (stored with or without the 0x prefix)."""
    bare = identifier.removeprefix("0x")
    return {"$or": [{"cert_id": identifier}, {"cert_hash": {"$in": [f"0x{bare}", bare]}}]}


def new_cert_id(db: Database, year: str) -> str:
    """An unused certificate ID such as ARTP-DEG-2026-3F9A1C."""
    while True:
        cert_id = f"ARTP-DEG-{year}-{secrets.token_hex(3).upper()}"
        if not db.certificates.count_documents({"cert_id": cert_id}, limit=1):
            return cert_id


@router.post("/issue", status_code=201)
def issue_certificate(
    cert: IssueRequest,
    user: dict = Depends(require_roles("institution", "admin")),
    db: Database = Depends(get_db),
):
    """Issues a first-party certificate in the signed-in institution's name and anchors its hash on the blockchain."""
    return create_issued_certificate(cert, user, db)


@router.post("/issue-document", status_code=201)
def issue_document(
    file: UploadFile = File(...),
    student_name: str = Form(...),
    student_id: str = Form(...),
    course_name: str = Form(...),
    grade: str = Form(""),
    issue_date: str = Form(""),
    student_email: str = Form(""),
    student_wallet: str = Form(""),
    user: dict = Depends(require_roles("institution", "admin")),
    db: Database = Depends(get_db),
):
    """Issue and anchor an institution's own original PDF or Word certificate."""
    try:
        cert = IssueRequest(student_name=student_name, student_id=student_id, course_name=course_name,
                            grade=grade, issue_date=issue_date, student_email=student_email, student_wallet=student_wallet)
    except ValidationError as exc:
        raise RequestValidationError([{**error, "loc": ("body", *error["loc"])} for error in exc.errors(include_url=False)]) from None
    content = file.file.read(MAX_DOCUMENT_BYTES + 1)
    metadata = validate_document(content, file.filename)
    return create_issued_certificate(cert, user, db, content, metadata)


def create_issued_certificate(cert, user, db, document=None, document_metadata=None, *, cert_id=None, extra_fields=None):
    issue_date = cert.issue_date or datetime.date.today().isoformat()
    year = issue_date.split("-")[0] if "-" in issue_date else str(datetime.date.today().year)
    cert_id = cert_id or new_cert_id(db, year)

    # The anchored hash covers exactly these fields, so any later change to them is detectable
    content = {
        "cert_id": cert_id,
        "university_id": user["user_id"],
        "student_name": cert.student_name,
        "student_id": cert.student_id,
        "course_name": cert.course_name,
        "grade": cert.grade,
        "issue_date": issue_date,
        "certificate_type": "FirstParty",
    }
    if document_metadata:
        if db.certificates.find_one({"issued_document_hash": document_metadata["sha256"]}):
            raise HTTPException(status_code=409, detail="This exact document has already been issued. Open the existing certificate instead.")
        content["issued_document_hash"] = document_metadata["sha256"]
    cert_hash = record_hash(content)
    record = {
        **content,
        "cert_hash": cert_hash,
        "institution_name": user.get("institution_name") or user.get("name"),
        "student_email": cert.student_email.lower() or None,
        "student_wallet": cert.student_wallet or ZERO_ADDRESS,
        "status": "ISSUED",
        "is_revoked": False,
        "revocation_reason": None,
        "tx_hash": None,
        "ipfs_cid": f"ipfs://artportal/{cert_id}",
        "created_at": now(),
    }
    if extra_fields:
        record.update(extra_fields)
    file_id = None
    try:
        if document_metadata:
            file_id = save_document(db, cert_id, document, document_metadata)
            record.update({
                "issued_document_id": file_id, "has_issued_document": True,
                "filename": document_metadata["filename"], "document_content_type": document_metadata["content_type"],
                "document_size": document_metadata["size"], "document_hashes": [document_metadata["sha256"]],
            })
        record["tx_hash"] = issue_first_party(cert_hash_hex=cert_hash, student_wallet=record["student_wallet"], ipfs_cid=record["ipfs_cid"])
        db.certificates.insert_one(dict(record))
    except Exception:
        if file_id:
            from gridfs import GridFS
            GridFS(db, collection="uploaded_files").delete(file_id)
        raise
    return {
        "success": True,
        "cert_id": cert_id,
        "cert_hash": cert_hash,
        "tx_hash": record["tx_hash"],
        "verification_url": f"{settings.verify_base_url}/verify/{cert_id}",
        "certificate": record,
        "has_issued_document": bool(document_metadata),
        "document_hash": document_metadata["sha256"] if document_metadata else None,
        "filename": document_metadata["filename"] if document_metadata else None,
        "message": f"Academic record {cert_id} issued and anchored on the blockchain.",
    }


@router.post("/revoke")
def revoke_certificate(revoke: RevokeRequest, user: dict = Depends(require_roles("institution", "admin")), db: Database = Depends(get_db)):
    """Revokes a certificate in the registry and on the blockchain."""
    identifier = revoke.cert_id or revoke.cert_hash
    if not identifier:
        raise HTTPException(status_code=400, detail="Either cert_id or cert_hash is required to revoke.")
    cert = find_record(db, identifier)
    if not cert:
        raise HTTPException(status_code=404, detail=f"Certificate '{identifier}' not found in registry.")
    require_record_owner(db, user, cert)

    cert_id = cert["cert_id"]
    if cert.get("is_revoked"):
        raise HTTPException(status_code=409, detail=f"Record {cert_id} is already revoked.")
    cert_hash = "0x" + cert["cert_hash"].removeprefix("0x")
    tx_hash = revoke_on_chain(cert_hash, reason=revoke.reason)

    db.certificates.update_one({"_id": cert["_id"]}, {"$set": {
        "is_revoked": True,
        "status": "REVOKED",
        "revocation_reason": revoke.reason,
        "revoked_at": now(),
    }})
    return {
        "success": True,
        "cert_id": cert_id,
        "cert_hash": cert_hash,
        "tx_hash": tx_hash,
        "message": f"Record {cert_id} revoked in the registry and on-chain.",
    }


@router.get("/vault")
def student_vault(user: dict = Depends(require_roles("student")), db: Database = Depends(get_db)):
    """The signed-in student's certificates, matched by the student ID or email on their profile."""
    owner = []
    if user.get("student_id"):
        owner.append({"student_id": user["student_id"]})
    if user.get("email"):
        owner.append({"student_email": user["email"].lower()})
    if not owner:
        return {"credentials": []}

    cursor = db.certificates.find({"$or": owner, "is_revoked": {"$ne": True}}).sort("created_at", -1)
    return {"credentials": [
        {
            "id": doc.get("cert_id"),
            "title": doc.get("course_name"),
            "student_name": doc.get("student_name"),
            "issuer": doc.get("institution_name", "Accredited University"),
            "type": doc.get("certificate_type", "FirstParty"),
            "status": "VERIFIED",
            "hash": doc.get("cert_hash"),
            "date": doc.get("issue_date"),
        }
        for doc in cursor
    ]}


@router.get("/records")
def registry_records(
    q: str = "",
    platform: str = "ALL",
    status: str = "ALL",
    limit: int = Query(50, ge=1, le=200),
    db: Database = Depends(get_db),
):
    """Registry records, newest first, filtered by search text, platform and status."""
    q, platform, status = q.strip(), platform.strip(), status.strip()
    conditions = []
    if platform not in ("", "ALL"):
        conditions.append({"platform": {"$regex": f"^{re.escape(platform)}", "$options": "i"}})
    if status == "REVOKED":
        conditions.append({"$or": [{"is_revoked": True}, {"status": "REVOKED"}]})
    elif status == "VERIFIED":
        conditions.append(VERIFIED_RECORDS)
    elif status not in ("", "ALL"):
        conditions.append({"status": status})
    if q:
        conditions.append({"$or": [{field: {"$regex": re.escape(q), "$options": "i"}} for field in SEARCH_FIELDS]})

    query = {"$and": conditions} if conditions else {}
    cursor = db.certificates.find(query).sort("created_at", -1).limit(limit)
    from institution_membership import annotate_assignments
    records = [{**doc, "_id": str(doc["_id"])} for doc in annotate_assignments(db, list(cursor))]
    return {"records": records, "total": db.certificates.count_documents(query)}


@router.get("/stats")
def registry_stats(db: Database = Depends(get_db)):
    """Registry totals and the latest records, for the admin and verifier dashboards."""
    certificates = db.certificates
    return {
        "total_records": certificates.count_documents({}),
        "verified_count": certificates.count_documents(VERIFIED_RECORDS),
        "first_party_count": certificates.count_documents({"certificate_type": "FirstParty"}),
        "third_party_count": certificates.count_documents({"certificate_type": "ThirdParty"}),
        "revoked_count": certificates.count_documents({"$or": [{"is_revoked": True}, {"status": "REVOKED"}]}),
        "platforms": {
            p: certificates.count_documents({"$or": [
                {"platform": {"$regex": f"^{p}", "$options": "i"}},
                {"institution_name": {"$regex": f"^{p}", "$options": "i"}},
            ]})
            for p in PLATFORMS
        },
        "recent_verifications": [
            {
                "id": doc.get("cert_id"),
                "student_name": doc.get("student_name"),
                "course_name": doc.get("course_name"),
                "platform": doc.get("platform") or ("University" if doc.get("certificate_type") == "FirstParty" else "ThirdParty"),
                "status": "REVOKED" if doc.get("is_revoked") else "VERIFIED" if doc.get("status") == "ISSUED" else doc.get("status", "UNVERIFIED"),
                "hash": doc.get("cert_hash"),
                "date": doc.get("issue_date"),
            }
            for doc in certificates.find().sort("created_at", -1).limit(6)
        ],
    }


@router.get("/students")
def students(db: Database = Depends(get_db)):
    """Students who hold certificates in the registry, most recently active first."""
    pipeline = [
        {"$group": {
            "_id": {"student_id": "$student_id", "student_name": "$student_name"},
            "institution": {"$first": "$institution_name"},
            "credentials_count": {"$sum": 1},
            "last_active": {"$max": "$created_at"},
        }},
        {"$sort": {"last_active": -1}},
        {"$limit": 50},
    ]
    return {"students": [
        {
            "student_id": group["_id"].get("student_id") or "NA",
            "student_name": group["_id"].get("student_name") or "Student",
            "institution": group.get("institution"),
            "credentials_count": group["credentials_count"],
            "last_active": group.get("last_active") or now(),
            "status": "Active",
        }
        for group in db.certificates.aggregate(pipeline)
    ]}


@router.get("/{cert_id}/image", response_class=Response, responses={200: {"content": {"image/png": {}}}})
def certificate_image(cert_id: str, db: Database = Depends(get_db)):
    """The issued certificate as a PNG, with a QR code of its verification page, to keep, print or upload later."""
    cert = db.certificates.find_one({"cert_id": cert_id, "certificate_type": "FirstParty"})
    if not cert:
        raise HTTPException(status_code=404, detail="Certificate not found")

    png = render_certificate_png(
        title=(cert.get("institution_name") or "").upper(),
        student=cert.get("student_name", ""),
        degree=cert.get("course_name", ""),
        grade=cert.get("grade") or "-",
        date=cert.get("issue_date", ""),
        cert_id=cert_id,
        verify_url=f"{settings.verify_base_url}/verify/{cert_id}",
    )
    return Response(png, media_type="image/png", headers={"Content-Disposition": f'attachment; filename="{cert_id}.png"'})


@router.post("/{identifier}/institution")
def add_to_institution(
    identifier: str, body: InstitutionAssignmentRequest,
    user: dict = Depends(require_roles("institution", "admin")), db: Database = Depends(get_db),
):
    from institution_membership import assign_certificate
    return assign_certificate(db, user, identifier, body.institution_id, body.student_id)


@router.get("/{identifier}/document")
def uploaded_document(identifier: str, db: Database = Depends(get_db)):
    from gridfs import GridFS
    from urllib.parse import quote
    from upload_store import media_type
    record = find_record(db, identifier)
    if record and record.get("issued_document_id"):
        file = GridFS(db, collection="uploaded_files").get(record["issued_document_id"])
        content = file.read()
        from upload_store import document_hash
        if document_hash(content) != record.get("issued_document_hash"):
            raise HTTPException(status_code=409, detail="The stored original no longer matches its issued fingerprint.")
        return Response(content, media_type=record.get("document_content_type", "application/octet-stream"), headers={
            "Content-Disposition": "attachment; filename*=UTF-8''" + quote(record["filename"], safe=""),
            "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox",
        })
    upload = saved_upload(db, record) if record else None
    if not upload:
        raise HTTPException(status_code=404, detail="No original upload is stored for this record.")
    file = GridFS(db, collection="uploaded_files").get(upload["_id"])
    content = file.read()
    return Response(content, media_type=media_type(content), headers={
        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(upload["filename"], safe=""),
        "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox",
    })


@router.post("/{identifier}/reverify")
def reverify_upload(identifier: str, db: Database = Depends(get_db)):
    from gridfs import GridFS
    from decision_engine import VerificationDecisionEngine
    from extraction import DEFAULT_ENGINE
    record = find_record(db, identifier)
    if record and record.get("has_issued_document"):
        content = GridFS(db, collection="uploaded_files").get(record["issued_document_id"]).read()
        return VerificationDecisionEngine.evaluate_document(content, record["filename"], db, bypass_cache=True)
    upload = saved_upload(db, record) if record else None
    if not upload:
        raise HTTPException(status_code=404, detail="No original upload is stored for this record.")
    content = GridFS(db, collection="uploaded_files").get(upload["_id"]).read()
    if upload.get("scope") == "qr":
        from ocr_engine import qr_payloads
        from routes_verify import verifiable, verify_qr_payload
        from upload_store import persist_upload_result
        from infosys import credential_fields
        from cross_verifier import PlatformCrossVerifier
        payloads = qr_payloads(content, upload["filename"])
        credentials = [p for p in payloads if credential_fields(p)]
        if len(set(credentials)) > 1:
            result = PlatformCrossVerifier.verify_infosys({"qr_credentials": credentials}, qr_only=True)
        else:
            payload = next((p for p in payloads if verifiable(p)), payloads[0] if payloads else "")
            _, result = verify_qr_payload(db, payload)
            result = {**result, "qr_payload": payload}
        return persist_upload_result(db, content, upload["filename"], result, scope="qr")
    return VerificationDecisionEngine.evaluate_document(
        content, upload["filename"], db, engine=upload.get("engine", DEFAULT_ENGINE), bypass_cache=True)


@router.get("/{identifier}")
def get_certificate(identifier: str, db: Database = Depends(get_db)):
    """A registry record by certificate ID or hash."""
    cert = find_record(db, identifier.strip())
    if not cert:
        raise HTTPException(status_code=404, detail="Certificate not found")
    from decision_engine import jsonable
    from institution_membership import annotate_assignments
    return {"certificate": jsonable(annotate_assignments(db, [cert])[0])}


@router.delete("/{identifier}")
def delete_certificate(identifier: str, user: dict = Depends(require_roles("institution", "admin")), db: Database = Depends(get_db)):
    """Permanently deletes a registry record (by certificate ID or hash); its blockchain entry stays."""
    identifier = identifier.strip()
    cert = find_record(db, identifier)
    if not cert:
        raise HTTPException(status_code=404, detail=f"Record '{identifier}' not found in registry.")
    require_record_owner(db, user, cert)
    db.certificates.delete_one({"_id": cert["_id"]})
    db.institution_certificate_links.delete_many({"certificate_id": cert["_id"]})
    from gridfs import GridFS
    files = GridFS(db, collection="uploaded_files")
    if cert.get("issued_document_id"):
        files.delete(cert["issued_document_id"])
    for upload in db.upload_documents.find({"record_id": cert["cert_id"]}):
        db.upload_documents.delete_one({"_id": upload["_id"]})
        files.delete(upload["_id"])
    return {"success": True, "message": f"Credential record '{identifier}' was permanently deleted from the database."}


@router.put("/{identifier}")
@router.patch("/{identifier}")
def update_certificate(identifier: str, edit: CertificateEdit, user: dict = Depends(require_roles("institution", "admin")), db: Database = Depends(get_db)):
    """Corrects a record's metadata (by certificate ID or hash). What an issued certificate says cannot change."""
    changes = edit.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=400, detail="No valid editable metadata fields provided.")

    identifier = identifier.strip()
    cert = db.certificates.find_one(matching(identifier))
    if not cert:
        raise HTTPException(status_code=404, detail=f"Record '{identifier}' not found to update.")
    require_record_owner(db, user, cert)
    if cert.get("certificate_type") == "FirstParty" and record_hash({**cert, **changes}) != record_hash(cert):
        raise HTTPException(status_code=409, detail="An issued certificate cannot be changed: its hash is anchored on the blockchain. Revoke it and issue a corrected one.")
    updated = db.certificates.find_one_and_update(
        {"_id": cert["_id"]},
        {"$set": {**changes, "updated_at": now()}},
        projection={"_id": 0},
        return_document=ReturnDocument.AFTER,
    )
    return {"success": True, "message": f"Credential record '{identifier}' metadata successfully updated.", "certificate": updated}
