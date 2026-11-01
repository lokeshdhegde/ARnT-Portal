"""
Verdict for an uploaded certificate. The checks run in this order, and the first one that can decide does:

  1. chain     the file's SHA-256 is on the blockchain as a revoked or a first-party certificate
  2. record    this exact file is a registry record (an issued certificate, or a document verified before)
  3. document  the fields printed on it are read with the chosen extraction engine
  4. registry  a first-party ID (ARTP-...): the document against the registry record for that ID
     platform  a Coursera / Udemy / NPTEL / Credly certificate: the document against the platform's record

A verdict that rests on what the reading missed (unsure_reading) gets a second look by another engine.
The checks only collect evidence: every verdict, with its rule id and message, comes from verdicts.RULES.
"""
import re
import hashlib
from typing import Dict, Any, Optional
from datetime import datetime, timezone

from extraction import DEFAULT_ENGINE, ExtractionError, extract_document, read_in_order, second_look_engines
from cross_verifier import PlatformCrossVerifier, calculate_similarity, compare_courses, same_person
from blockchain import log_third_party
from verdicts import blockchain_info_for, chain_verdict, decide, record_verdict
from verification_policy import CURRENT_VERIFICATION_POLICY

# Grade similarity; names and course titles use the shared field comparisons.
FIELD_MATCH_THRESHOLDS = {"grade": 0.8}
FIELD_LABELS = {"candidate_name": "Name", "course_title": "Course", "grade": "Grade"}
PLATFORMS = ("Coursera", "NPTEL", "Credly", "Udemy")

# Rules whose verdict rests on what the reading of the document missed, not on the issuer's record: no ID, link
# code or name was read, or an ID read from an image is not on the platform (it may be misread)
UNSURE_READINGS = {
    "registry.name_unread",
    "registry.course_unread",
    "platform.no_id",
    "platform.not_found_ocr_id",
    "platform.cannot_check",  # NPTEL: only the roll number was read, not the certificate ID
    "platform.owner_unread",  # unless the platform hides its owner's name (see unsure_reading)
    "platform.course_unread",
    "link.code_unreadable",
    "link.unreachable",
    "document.unmatched",
}


def unsure_reading(result: Dict[str, Any]) -> bool:
    """The verdict rests on what the reading missed (UNSURE_READINGS), so another reading may decide it."""
    if result["rule"] == "platform.owner_unread":
        # No name on the platform's record (e.g. "Coursera Learner"): no reading of the document can be compared with it
        return bool(result["cross_verification"]["scraped_data"]["student_name"])
    return result["rule"] in UNSURE_READINGS


def read_grade(raw_text: str) -> Optional[str]:
    m = re.search(r"(?:Classification\s*/\s*Merit|Grade|Class)\s*[:\-]\s*(.+)", raw_text or "", re.I)
    return m.group(1).strip() if m else None


def compare_with_registry(extracted: Dict[str, Any], cert: Dict[str, Any]) -> Dict[str, Any]:
    """Side-by-side comparison of document fields vs the registry record; fields that could not be read are left out."""
    pairs = {
        "candidate_name": (extracted.get("name"), cert.get("student_name")),
        "course_title": (extracted.get("course"), cert.get("course_name")),
        "grade": (read_grade(extracted.get("raw_text", "")), cert.get("grade")),
    }
    comparison = {}
    for field, (document_value, registry_value) in pairs.items():
        if not document_value or not registry_value:
            continue
        similarity = calculate_similarity(document_value, registry_value)
        if field == "candidate_name":
            match = same_person(document_value, registry_value)
        elif field == "course_title":
            match, _ = compare_courses(document_value, None, registry_value)
        else:
            match = similarity >= FIELD_MATCH_THRESHOLDS[field]
        comparison[field] = {
            "document_value": document_value,
            "official_registry": registry_value,
            "similarity": round(similarity, 2),
            "match": match
        }
    return comparison


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def jsonable(doc: Dict[str, Any]) -> Dict[str, Any]:
    """A MongoDB document with its ObjectId and datetimes as strings."""
    return {k: str(v) if k == "_id" or isinstance(v, datetime) else v for k, v in doc.items()}


def upload_result(verdict, doc_hash, audit_trail, confidence, source, **found) -> Dict[str, Any]:
    """API response for an upload: the verdict with its rule and message, and what the checks found."""
    return {
        "verdict": verdict["verdict"],
        "verdict_code": verdict["verdict_code"],
        "verdict_color": verdict["verdict_color"],
        "rule": verdict["rule"],
        "details": verdict["message"],
        "confidence_score": confidence,
        "doc_hash": doc_hash,
        "source": source,
        **found,
        "audit_trail": audit_trail,
    }


def known_file(cert: Dict[str, Any]) -> Dict[str, Any]:
    """Response fields for an upload whose exact file is a registry record."""
    return {
        "extracted_fields": {
            "name": cert.get("student_name"),
            "course": cert.get("course_name"),
            "cert_id": cert.get("claimed_cert_id") or cert.get("cert_id"),
            "date": cert.get("issue_date"),
            "platform": cert.get("platform"),
            "verification_url": cert.get("verification_link_opened"),
        },
        "certificate": {
            "cert_id": cert.get("cert_id"),
            "student_name": cert.get("student_name"),
            "course_name": cert.get("course_name"),
            "issue_date": cert.get("issue_date"),
            "institution_name": cert.get("institution_name"),
            "platform": cert.get("platform"),
            "cert_hash": cert.get("cert_hash"),
            "status": cert.get("status"),
            "grade": cert.get("grade"),
            "student_id": cert.get("student_id"),
            "tx_hash": cert.get("tx_hash"),
            "ipfs_cid": cert.get("ipfs_cid", ""),
        },
        "comparison": cert.get("comparison"),
        "verification_link_opened": cert.get("verification_link_opened"),
        "framework_used": cert.get("framework_used"),
        "record_id": cert.get("cert_id"),
        "persisted_record": jsonable(cert),
        "saved_to_db": True,
    }


def anchor_third_party(doc_hash: str, platform: str, cross: Dict[str, Any], student_wallet: Optional[str]) -> Dict[str, Any]:
    """Logs a document its platform confirmed on the blockchain and returns the audit step."""
    step = {"step": "BLOCKCHAIN_ANCHOR", "timestamp": timestamp()}
    try:
        tx_hash = log_third_party(cert_hash_hex=doc_hash, student_wallet=student_wallet, platform=platform.lower(),
                                  ipfs_cid="", verdict=cross["verdict_code"])
    except Exception as e:  # e.g. the contract already holds this hash: the platform's record has already decided the verdict
        return {**step, "status": "FAILED", "error": str(e)}
    return {**step, "status": "ANCHORED", "tx_hash": tx_hash}


def stored_file(doc_hash: str) -> Dict[str, Any]:
    """Filter for the registry record a file belongs to, by the file's hash (stored with or without the 0x prefix)."""
    bare = doc_hash.removeprefix("0x")
    return {"$or": [{"cert_hash": {"$in": [f"0x{bare}", bare]}}, {"document_hashes": f"0x{bare}"}]}


def cache_third_party(mongo_db, doc_hash: str, extracted: Dict[str, Any], cross: Dict[str, Any], platform: str) -> Dict[str, Any]:
    """
    Stores a certificate its platform confirmed, with the platform's own name, course and date. A certificate is one
    record however many files of it are confirmed (its PDF, a photo, a scan): each file's hash is added to the
    record's document_hashes, so every one of those files is recognised by its hash next time.
    """
    official = cross["scraped_data"]
    now = datetime.now(timezone.utc)
    cert_id = official.get("cert_id") or extracted.get("cert_id") or f"EXT-{doc_hash.removeprefix('0x')}"
    doc = {
        "cert_id": cert_id,
        "student_name": official["student_name"],
        "course_name": official["course_name"] or extracted.get("course"),
        "institution_name": f"{platform} Platform",
        "platform": platform,
        "certificate_type": "ThirdParty",
        "issue_date": official["issue_date"] or extracted.get("date"),
        "status": "VERIFIED",
        "verdict": cross["verdict"],
        "verdict_code": cross["verdict_code"],
        "rule": cross["rule"],
        "confidence_score": cross["match_score"],
        "source": f"{platform} Platform (Third-Party)",
        "comparison": cross["comparison"],
        "verification_link_opened": cross["verification_link_opened"],
        "framework_used": cross["framework_used"],
        "details": cross["reason"],
        "is_revoked": False,
        "verified_at": now,
        "verification_policy_version": CURRENT_VERIFICATION_POLICY,
    }
    canonical = mongo_db.certificates.find_one({"cert_id": cert_id})
    if (canonical and canonical.get("record_origin") == "upload"
            and canonical.get("status") not in ("VERIFIED", "ISSUED", "REVOKED")
            and canonical.get("cert_hash", "").removeprefix("0x") != doc_hash.removeprefix("0x")):
        # Older caches sometimes assigned an issuer ID to an altered document.
        # Preserve that rejected file as its own upload when a genuine copy arrives.
        rejected_id = "UPLOAD-" + canonical["cert_hash"].removeprefix("0x")
        mongo_db.certificates.update_one({"_id": canonical["_id"]}, {
            "$set": {"cert_id": rejected_id, "claimed_cert_id": cert_id},
            "$pull": {"document_hashes": doc_hash},
        })
        mongo_db.upload_documents.update_many({"record_id": cert_id}, {"$set": {"record_id": rejected_id}})
        canonical = None
    provisional = mongo_db.certificates.find_one({"cert_hash": {"$in": [doc_hash, doc_hash.removeprefix("0x")]}, "record_origin": "upload"})
    target = {"_id": provisional["_id"]} if provisional and not canonical else {"cert_id": cert_id}
    doc["record_origin"] = "upload"
    doc["verification_scope"] = "document"
    mongo_db.certificates.update_one(
        target,
        {"$set": doc, "$addToSet": {"document_hashes": doc_hash}, "$setOnInsert": {"cert_hash": doc_hash, "created_at": now}},
        upsert=True,
    )
    if provisional and canonical and provisional["_id"] != canonical["_id"]:
        from institution_membership import migrate_certificate_links
        migrate_certificate_links(mongo_db, provisional["_id"], canonical["_id"])
        mongo_db.certificates.delete_one({"_id": provisional["_id"]})
    return mongo_db.certificates.find_one({"cert_id": cert_id}, {"_id": 0})


class VerificationDecisionEngine:
    """
    Module 7: Unified Decision Engine
    Runs the checks listed at the top of this module for an uploaded certificate and returns the first verdict.
    """

    @classmethod
    def _check_against_registry(cls, cert, extracted, doc_hash, audit_steps) -> Dict[str, Any]:
        """An uploaded first-party certificate: its registry record must stand, and every field read from it must match."""
        chain = blockchain_info_for(cert.get("cert_hash"))
        record = record_verdict(cert, chain)
        comparison = compare_with_registry(extracted, cert)
        mismatches = [f for f, c in comparison.items() if not c["match"]]
        audit_steps.append({
            "step": "REGISTRY_CONTENT_MATCH",
            "cert_id": cert.get("cert_id"),
            "registry_verdict": record["verdict"],
            "registry_rule": record["rule"],
            "comparison": comparison,
            "timestamp": timestamp()
        })
        verdict = record if record["verdict"] != "VERIFIED" else decide(
            "registry",
            cert_id=cert.get("cert_id"),
            document_mismatch=bool(cert.get("issued_document_hash") and cert["issued_document_hash"] != doc_hash),
            mismatched=", ".join(FIELD_LABELS[f].lower() for f in mismatches),
            name_mismatch="candidate_name" in mismatches,
            name_compared="candidate_name" in comparison,
            course_compared="course_title" in comparison,
            matched=", ".join(FIELD_LABELS[f].lower() for f in comparison),
            anchored=record["rule"] == "record.anchored",
        )
        found = {
            "extracted_fields": extracted,
            "comparison": comparison,
            "blockchain": chain,
            "certificate": {
                "cert_id": cert.get("cert_id"),
                "student_name": cert.get("student_name"),
                "course_name": cert.get("course_name"),
                "issue_date": cert.get("issue_date"),
                "grade": cert.get("grade")
            },
            "record_id": cert.get("cert_id"),
        }
        if verdict["rule"] in ("registry.owner_mismatch", "registry.field_mismatch"):
            found["anomalies"] = [
                f"{FIELD_LABELS[f]} on document ('{comparison[f]['document_value']}') does not match the registry ('{comparison[f]['official_registry']}')."
                for f in mismatches
            ]
        if verdict["verdict"] in ("VERIFIED", "REVOKED"):
            found.update(persisted_record=jsonable(cert), saved_to_db=True)
        similarity = round(sum(c["similarity"] for c in comparison.values()) / len(comparison), 2) if comparison else 0.0
        confidence = {"registry.match": similarity, "registry.match_off_chain": similarity, "registry.field_mismatch": 0.25, "registry.name_unread": 0.0, "registry.course_unread": 0.0}.get(verdict["rule"], 1.0)
        return upload_result(verdict, doc_hash, audit_steps, confidence, "Institution Registry (Content Match)", **found)

    @classmethod
    def _verify_with_issuer(cls, extracted, platform, doc_hash, audit_steps, mongo_db, student_wallet, engine) -> Dict[str, Any]:
        """Step 4: the document against its issuer's record (the registry for first-party IDs, else the platform)."""
        cert_id = extracted.get("cert_id") or ""
        # Issuing stores a registry record, not a file, so a first-party certificate is checked by comparing
        # what it says with the record for its ID
        if mongo_db is not None and cert_id and (cert_id.upper().startswith("ARTP-") or platform == "University"):
            registry_cert = mongo_db.certificates.find_one({"cert_id": cert_id})
            if registry_cert:
                return cls._check_against_registry(registry_cert, extracted, doc_hash, audit_steps)

        link = extracted.get("verification_url")
        target = "Udemy" if cert_id.upper().startswith("UC-") else "NPTEL" if cert_id.upper().startswith("NPTEL") else platform
        if platform == "Infosys":
            cross = PlatformCrossVerifier.verify_infosys(extracted)
            extracted["qr_signature_verified"] = cross.get("qr_signature_verified", False)
            extracted["qr_evidence_note"] = cross["reason"]
            signed_id = (cross.get("scraped_data") or {}).get("cert_id")
            if signed_id:
                extracted["cert_id"] = signed_id
        elif link:
            cross = PlatformCrossVerifier.verify_by_link(link, extracted, engine)
        elif target in PLATFORMS and cert_id:
            cross = PlatformCrossVerifier.verify(target, cert_id, extracted, engine)
        else:
            return upload_result(decide("document", error=None), doc_hash, audit_steps, extracted.get("confidence_score", 0.0),
                                 "Heuristic OCR Parser", extracted_fields=extracted)
        audit_steps.append({
            "step": "EXTERNAL_CROSS_VERIFICATION",
            "platform": target,
            "verification_url": link or cross["verification_link_opened"],
            "framework_used": cross["framework_used"],
            "result": cross,
            "timestamp": timestamp()
        })

        saved = None
        if cross["rule"] in ("platform.match", "infosys.match"):
            # The platform's record matched this document: anchor the file on-chain and remember it by its hash
            audit_steps.append(anchor_third_party(doc_hash, target, cross, student_wallet))
            if mongo_db is not None:
                saved = cache_third_party(mongo_db, doc_hash, extracted, cross, target)
        return upload_result(
            {**cross, "message": cross["reason"]}, doc_hash, audit_steps, cross["match_score"], f"{target} Platform (Third-Party)",
            extracted_fields=extracted,
            cross_verification=cross,
            verification_link_opened=cross["verification_link_opened"] or link,
            framework_used=cross["framework_used"],
            comparison=cross["comparison"],
            record_id=saved["cert_id"] if saved else None,  # only a stored record can be opened by its ID
            persisted_record=jsonable(saved) if saved else None,
            saved_to_db=bool(saved),
        )

    @classmethod
    def _second_look(cls, file_bytes, filename, read, engine, unsure_rule, doc_hash, audit_steps, mongo_db, student_wallet):
        """
        The verdict rests on what the first reading missed (e.g. a small printed ID misread in a photo or screenshot):
        the next engine reads the certificate again (extraction.second_look_engines), and its verdict is used unless
        it is unsure too. The verdict still comes from the issuer's record, so a second reading can confirm a
        certificate but never verify a wrong one.
        """
        engines = second_look_engines(read)
        if not engines:
            return None
        step = {"step": "SECOND_READING", "reason": f"the reading by {read['engine']} could not support a verdict ({unsure_rule})"}
        try:
            second = read_in_order(engines, file_bytes, filename)
        except ExtractionError as e:
            audit_steps.append({**step, "engines": engines, "status": "FAILED", "error": str(e), "timestamp": timestamp()})
            return None
        fields = second["extracted_fields"]
        audit_steps.append({**step, "engine": second["engine"], "fallbacks": second["fallbacks"],
                            "platform_detected": second["platform"], "fields": fields, "timestamp": timestamp()})
        result = cls._verify_with_issuer(fields, second["platform"], doc_hash, audit_steps, mongo_db, student_wallet, engine)
        return None if unsure_reading(result) else {**result, "second_reading": second["engine"]}

    @classmethod
    def evaluate_document(
        cls, file_bytes: bytes, filename: str = "", mongo_db=None,
        student_wallet: Optional[str] = None, engine: str = DEFAULT_ENGINE,
        bypass_cache: bool = False,
    ) -> Dict[str, Any]:
        from upload_store import persist_upload_result
        result = cls._evaluate_document(file_bytes, filename, mongo_db, student_wallet, engine, bypass_cache)
        return persist_upload_result(mongo_db, file_bytes, filename,
                                     {**result, "verification_policy_version": CURRENT_VERIFICATION_POLICY}, engine)

    @classmethod
    def _evaluate_document(
        cls,
        file_bytes: bytes,
        filename: str = "",
        mongo_db=None,
        student_wallet: Optional[str] = None,
        engine: str = DEFAULT_ENGINE,
        bypass_cache: bool = False,
    ) -> Dict[str, Any]:
        """Verdict for an uploaded certificate (image or PDF), from the first of the checks above that can decide."""
        doc_hash = "0x" + hashlib.sha256(file_bytes).hexdigest()
        audit_steps = []

        # 1. chain: a revoked or first-party hash is decided on-chain. A third-party entry only says the file
        #    was verified before, so its platform is asked again below.
        chain = blockchain_info_for(doc_hash)
        audit_steps.append({"step": "BLOCKCHAIN_LEDGER_CHECK", "status": chain["status"], "exists_on_chain": chain["exists_on_chain"], "timestamp": timestamp()})
        if chain["exists_on_chain"] and (chain["is_revoked"] or chain["cert_type"] == "FirstParty"):
            source = "Blockchain Ledger" if chain["is_revoked"] else "First-Party Institution (On-Chain)"
            return upload_result(chain_verdict(chain), doc_hash, audit_steps, 1.0, source, blockchain=chain)

        # 2. record: this exact file is in the registry. A record that was never confirmed (e.g. an old
        #    AI-only extraction) does not decide: the document is read and verified again.
        cert = ((mongo_db.certificates.find_one({"issued_document_hash": doc_hash})
                 or mongo_db.certificates.find_one(stored_file(doc_hash))) if mongo_db is not None else None)
        prior_upload = mongo_db.upload_documents.find_one({"_id": doc_hash}) if mongo_db is not None else None
        prior_result = prior_upload.get("result", {}) if prior_upload else {}
        current_proof = (prior_upload is not None and prior_upload.get("scope") == "document"
                         and prior_result.get("verification_policy_version") == CURRENT_VERIFICATION_POLICY
                         and prior_result.get("verdict") == "VERIFIED")
        exact_issued_document = bool(cert and cert.get("issued_document_hash") == doc_hash)
        if (cert and (not bypass_cache or exact_issued_document) and cert.get("verification_scope") != "qr"
                and (not cert.get("issued_document_hash") or exact_issued_document)
                and (cert.get("certificate_type") == "FirstParty" or current_proof)):
            record_chain = blockchain_info_for(cert.get("cert_hash")) if cert.get("certificate_type") == "FirstParty" else chain
            record = record_verdict(cert, record_chain)
            audit_steps.append({"step": "DATABASE_RECORD", "cert_id": cert.get("cert_id"), "verdict": record["verdict"], "rule": record["rule"], "timestamp": timestamp()})
            if record["verdict"] in ("VERIFIED", "REVOKED") or exact_issued_document:
                confidence = cert.get("confidence_score", 0.99) if record["verdict"] == "VERIFIED" else 1.0
                source = cert.get("source") or f"{cert.get('platform') or 'Institution'} Registry"
                return upload_result(record, doc_hash, audit_steps, confidence, source, blockchain=record_chain, **known_file(cert))

        # 3. document: the printed fields, read locally with automatic retry of incomplete readings
        try:
            read = extract_document(engine, file_bytes, filename)
        except ExtractionError as e:
            audit_steps.append({"step": "FIELD_EXTRACTION", "engine": engine, "status": "FAILED", "error": str(e), "timestamp": timestamp()})
            return upload_result(decide("document", engine=engine.upper(), error=str(e)), doc_hash, audit_steps, 0.0, f"{engine.upper()} extraction")
        extracted = read.get("extracted_fields", {})
        platform = read.get("platform", "Unknown")
        reading = {"engine": read["engine"], "fallbacks": read["fallbacks"]}
        audit_steps.append({"step": "OCR_EXTRACTION", **reading, "platform_detected": platform, "fields": extracted, "timestamp": timestamp()})

        # 4. registry / platform, with a second look by another engine when the reading could not support a verdict
        result = cls._verify_with_issuer(extracted, platform, doc_hash, audit_steps, mongo_db, student_wallet, engine)
        if unsure_reading(result):
            result = cls._second_look(file_bytes, filename, read, engine, result["rule"], doc_hash, audit_steps, mongo_db, student_wallet) or result
        return {**result, **reading}
