"""Persist uploaded documents and their results independently of verification success."""
import hashlib
from datetime import datetime, timezone
from pathlib import PurePath

from gridfs import GridFS
from gridfs.errors import FileExists


def document_hash(content):
    return "0x" + hashlib.sha256(content).hexdigest()


def find_record(db, identifier):
    bare = identifier.removeprefix("0x")
    record = (db.certificates.find_one({"cert_id": identifier})
              or db.certificates.find_one({"issued_document_hash": "0x" + bare})
              or db.certificates.find_one({"$or": [
        {"cert_hash": {"$in": [bare, "0x" + bare]}},
        {"document_hashes": "0x" + bare},
    ]}))
    # A provisional upload can later become the issuer-confirmed certificate.
    if not record and identifier.startswith("UPLOAD-"):
        upload = db.upload_documents.find_one({"_id": "0x" + identifier[7:]})
        if upload:
            record = db.certificates.find_one({"cert_id": upload["record_id"]})
    return record


def saved_upload(db, record):
    return db.upload_documents.find_one({"_id": record.get("latest_upload_hash") or record.get("cert_hash")})


def stored_result(db, record, verdict, digest=None):
    upload = db.upload_documents.find_one({"_id": digest}) if digest else saved_upload(db, record)
    result = upload.get("result", {}) if upload else {}
    return result if record.get("record_origin") == "upload" and result.get("verdict") == verdict else {}


def media_type(content):
    if content.startswith(b"%PDF"):
        return "application/pdf"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    return "application/octet-stream"


def persist_upload_result(db, content, filename, result, engine="rapidocr", scope="document"):
    """Save all verdicts without replacing a genuine certificate with an unconfirmed claim."""
    if db is None:
        return result
    from decision_engine import jsonable

    digest = document_hash(content)
    now = datetime.now(timezone.utc)
    filename = PurePath(filename.replace("\\", "/")).name or "certificate"
    files = GridFS(db, collection="uploaded_files")
    if not files.exists(digest):
        try:
            files.put(content, _id=digest, filename=filename, content_type=media_type(content))
        except FileExists:
            pass

    saved = result.get("persisted_record")
    if saved:
        record = db.certificates.find_one({"cert_id": saved["cert_id"]})
    else:
        record = None
    if record is None:
        previous = db.upload_documents.find_one({"_id": digest})
        previous_record = db.certificates.find_one({"cert_id": previous["record_id"]}) if previous else None
        if previous_record is None:
            # Older versions saved some uploads as confirmed without retaining their
            # files or checking every field. Replace that file's stale verdict too.
            previous_record = db.certificates.find_one({"cert_hash": {"$in": [digest, digest[2:]]}, "certificate_type": "ThirdParty"})
        if (previous_record and previous_record.get("cert_hash", "").removeprefix("0x") != digest[2:]
                and result["verdict"] != "VERIFIED"):
            # A rejected photo/edited copy must not change another file's issuer
            # record or remain in the set of that record's confirmed file hashes.
            db.certificates.update_one({"_id": previous_record["_id"]}, {"$pull": {"document_hashes": digest}})
            previous_record = None
        record_id = (previous_record["cert_id"] if previous_record
                     and previous_record.get("certificate_type") != "FirstParty" else "UPLOAD-" + digest[2:])
        # An unverified/forged upload must never overwrite the real record for its printed ID.
        fields = result.get("extracted_fields") or {}
        scraped = result.get("scraped_data") or (result.get("cross_verification") or {}).get("scraped_data") or {}
        qr = fields.get("qr_fields") or {}
        doc = {
            "record_origin": "upload", "verification_scope": scope,
            "claimed_cert_id": fields.get("cert_id"), "cert_id": record_id,
            "student_name": fields.get("name") or scraped.get("student_name") or qr.get("name"),
            "course_name": fields.get("course") or scraped.get("course_name") or qr.get("course"),
            "platform": fields.get("platform") or ("Infosys" if result.get("rule", "").startswith("infosys.") else "Unknown"),
            "institution_name": fields.get("issuer") or fields.get("institution"),
            "certificate_type": "UploadedDocument",
            "issue_date": fields.get("date") or scraped.get("issue_date"),
            "status": result["verdict"], "verdict": result["verdict"],
            "verdict_code": result.get("verdict_code"), "rule": result.get("rule"),
            "is_revoked": result["verdict"] == "REVOKED",
            "details": result.get("details") or result.get("reason") or result.get("message"),
            "confidence_score": result.get("confidence_score", result.get("match_score", 0)),
            "comparison": result.get("comparison"), "source": result.get("source"),
            "framework_used": result.get("framework_used"),
            "verification_link_opened": result.get("verification_link_opened") or fields.get("verification_url"),
            "checked_at": now,
            "verified_at": now if result["verdict"] == "VERIFIED" else None,
        }
        if previous_record:
            for key in ("student_name", "course_name", "issue_date", "institution_name", "claimed_cert_id", "verification_link_opened"):
                if not doc.get(key):
                    doc[key] = previous_record.get(key)
            if doc["platform"] == "Unknown":
                doc["platform"] = previous_record.get("platform", "Unknown")
        db.certificates.update_one({"cert_id": record_id}, {
            "$set": doc, "$setOnInsert": {"cert_hash": digest, "created_at": now},
            "$addToSet": {"document_hashes": digest},
        }, upsert=True)
        record = db.certificates.find_one({"cert_id": record_id})

    upload_metadata = {"has_upload": True, "latest_upload_hash": digest, "updated_at": now}
    if not record.get("has_issued_document"):
        upload_metadata["filename"] = filename
    db.certificates.update_one({"_id": record["_id"]}, {"$set": upload_metadata})
    record = db.certificates.find_one({"_id": record["_id"]})
    # Store the complete result once, without recursively storing its record snapshot.
    snapshot = {k: v for k, v in result.items() if k != "persisted_record"}
    db.upload_documents.update_one({"_id": digest}, {"$set": {
        "record_id": record["cert_id"], "filename": filename, "engine": engine,
        "scope": scope, "result": snapshot, "checked_at": now,
        "claimed_cert_id": (result.get("extracted_fields") or {}).get("cert_id"),
        "claimed_platform": (result.get("extracted_fields") or {}).get("platform"),
        "printed_name": (result.get("extracted_fields") or {}).get("printed_fields", result.get("extracted_fields") or {}).get("name"),
        "printed_course": (result.get("extracted_fields") or {}).get("printed_fields", result.get("extracted_fields") or {}).get("course"),
    }, "$setOnInsert": {"created_at": now}}, upsert=True)
    return {**result, "doc_hash": digest, "record_id": record["cert_id"],
            "persisted_record": jsonable(record), "saved_to_db": True, "verification_scope": scope}
