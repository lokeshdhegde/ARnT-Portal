"""
The verdict table. Every verdict the API gives comes from one rule in RULES, and every result carries that
rule's id ("rule") and message, so each verdict can be traced to the row that gave it.

Each check collects its evidence as a flat dict and calls decide(check, **evidence); the first rule of that
check whose condition holds decides. The rules only read evidence: the checks do the I/O (blockchain_info_for
below collects the chain's evidence for the "chain" and "record" rules).
"""
from collections import namedtuple

from blockchain import record_hash, verify_cert

# verdict -> (verdict_code, verdict_color) as the frontend shows them
VERDICT_STYLES = {
    "VERIFIED": (1, "green"),
    "SUSPICIOUS": (2, "yellow"),
    "FAKE": (3, "red"),
    "FORGED": (3, "red"),
    "REVOKED": (3, "red"),
    "NOT_FOUND": (3, "red"),
    "UNVERIFIED": (0, "yellow"),
    "AI_EXTRACTED": (0, "yellow"),
    "AI_ASSESSED": (0, "yellow"),
}

# Statuses that mean the issuer (institution registry or platform check) confirmed the record
CONFIRMED_STATUSES = {"VERIFIED", "ISSUED"}
# Verdicts stored on records that were never confirmed (e.g. by the old AI fallback) are shown as stored
STORED_VERDICTS = set(VERDICT_STYLES) - CONFIRMED_STATUSES

# On-chain verdict codes written by the contract: 0=unverified, 1=verified, 2=suspicious, 3=fake
ON_CHAIN_FLAGS = {2: "SUSPICIOUS", 3: "FAKE"}

MISREAD_HINT = "The reading may be wrong: upload the original PDF or a sharper image, or try the other local OCR engine."

Rule = namedtuple("Rule", "id verdict when message")


def always(evidence):
    return True


RULES = [
    # chain: a document hash on the blockchain that has no registry record
    Rule("chain.revoked", "REVOKED", lambda e: e["is_revoked"],
         "Certificate exists on-chain but has been revoked."),
    Rule("chain.flagged", "{chain_flag}", lambda e: e["chain_flag"],
         "The on-chain record flags this certificate as {chain_flag}."),
    Rule("chain.anchored", "VERIFIED", always,
         "Hash verified directly on the Ethereum blockchain ({cert_type})."),

    # record: a registry record found by certificate ID or document hash (an issued certificate,
    # or a document verified earlier against its platform)
    Rule("record.revoked", "REVOKED", lambda e: e["revoked"],
         "This certificate has been revoked by the issuing institution (reason: {revocation_reason})."),
    Rule("record.flagged", "{chain_flag}", lambda e: e["chain_flag"],
         "The on-chain record flags this certificate as {chain_flag}."),
    # an issued certificate's record must still hash to the hash anchored when it was issued
    Rule("record.altered", "SUSPICIOUS", lambda e: e["altered"],
         "Tampering detected: the registry record for '{cert_id}' was changed after it was issued, so it no longer matches the hash anchored on the blockchain."),
    Rule("record.unanchored", "UNVERIFIED", lambda e: e["unanchored"],
         "The registry record for '{cert_id}' is not on the blockchain, so it cannot be confirmed as issued."),
    Rule("record.anchored", "VERIFIED", lambda e: e["status"] in CONFIRMED_STATUSES and e["on_chain"],
         "Certificate matches the issuer's registry record and is anchored on the blockchain."),
    Rule("record.confirmed", "VERIFIED", lambda e: e["status"] in CONFIRMED_STATUSES,
         "Certificate matches the issuer's registry record (not found on the blockchain)."),
    Rule("record.stored_verdict", "{status}", lambda e: e["status"] in STORED_VERDICTS,
         "Record exists, but it was never confirmed by its issuer."),
    Rule("record.unconfirmed", "UNVERIFIED", always,
         "Record exists, but it was never confirmed by its issuer."),

    # registry: an uploaded first-party certificate (ARTP-...) against the record for its ID,
    # once that record passed the record rules
    Rule("registry.document_mismatch", "SUSPICIOUS", lambda e: e.get("document_mismatch", False),
         "This document differs from the original file anchored by the institution for '{cert_id}'. Download the issued original to verify its exact fingerprint."),
    Rule("registry.owner_mismatch", "FORGED", lambda e: e["name_mismatch"],
         "Forgery detected: this document claims to be '{cert_id}', but that certificate was issued to someone else."),
    Rule("registry.field_mismatch", "SUSPICIOUS", lambda e: e["mismatched"],
         "Tampering detected: this document claims to be '{cert_id}', but it does not match the issued record ({mismatched})."),
    Rule("registry.name_unread", "UNVERIFIED", lambda e: not e["name_compared"],
         "The certificate ID exists, but the candidate name could not be read from the document to confirm it."),
    Rule("registry.course_unread", "UNVERIFIED", lambda e: not e["course_compared"],
         "The candidate name matches the registry, but the printed course title could not be read and compared."),
    Rule("registry.match", "VERIFIED", lambda e: e["anchored"],
         "Document matches the registry record for '{cert_id}' (matched: {matched}), and the record's hash is on the blockchain."),
    Rule("registry.match_off_chain", "VERIFIED", always,
         "Document matches the registry record for '{cert_id}' (matched: {matched}); the record is not on the blockchain."),

    # platform: a Coursera / Udemy / NPTEL / Credly certificate against the platform's official record
    Rule("platform.no_id", "UNVERIFIED", lambda e: not e["cert_id"],
         "No certificate ID could be read from the document."),
    Rule("platform.unsupported", "UNVERIFIED", lambda e: e["official_status"] is None,
         "Automatic verification is not available for {platform} certificates."),
    # Only an exactly read ID (QR code, PDF text, link, typed in) proves the certificate does not exist;
    # an ID read by OCR from an image may simply be misread
    Rule("platform.not_found_ocr_id", "UNVERIFIED", lambda e: e["official_status"] == "NOT_FOUND" and not e["id_exact"],
         "No {platform} certificate has the ID read from this image ('{cert_id}'). " + MISREAD_HINT),
    Rule("platform.not_found_exact", "FAKE", lambda e: e["official_status"] == "NOT_FOUND",
         "{detail} ('{cert_id}')."),
    Rule("platform.cannot_check", "UNVERIFIED", lambda e: e["official_status"] == "CANNOT_CHECK",
         "Could not check {platform}: {detail}. The certificate is not verified."),
    Rule("platform.unreachable", "UNVERIFIED", lambda e: e["official_status"] != "FOUND",
         "Could not check {platform}: {detail}. The certificate is not verified."),
    # Only a link or ID was given, no document: the platform's record is the proof, so show whose it is
    Rule("platform.link_only_owner_hidden", "UNVERIFIED", lambda e: e["link_only"] and not e["owner"],
         "The {platform} certificate ({cert_id}) for '{course}' exists, but its owner's name is hidden, so it cannot be tied to the candidate."),
    Rule("platform.link_only", "VERIFIED", lambda e: e["link_only"],
         "Genuine {platform} certificate ({cert_id}) issued to {owner} for '{course}'. Check that this is the candidate's name."),
    Rule("platform.owner_mismatch", "FORGED", lambda e: e["name_match"] is False,
         "CRITICAL FORGERY DETECTED: The candidate name on this document ('{doc_name}') does NOT match the official {platform} record ('{owner}')."),
    Rule("platform.owner_unread", "UNVERIFIED", lambda e: e["name_match"] is None,
         "The {platform} record ({cert_id}) exists, but its owner's name could not be compared with this document, so ownership is not confirmed. ({detail}.)"),
    Rule("platform.course_mismatch", "SUSPICIOUS", lambda e: e["course_match"] is False,
         "The name matches the official {platform} record, but the course title differs. Manual review recommended."),
    Rule("platform.score_mismatch", "SUSPICIOUS", lambda e: e["score_match"] is False,
         "Tampering detected: score on document {doc_score} differs from {platform} record {official_score}."),
    Rule("platform.course_unread", "UNVERIFIED", lambda e: e["course_match"] is None,
         "The candidate name matches, but the printed course title could not be compared with the official {platform} record. The document is not verified."),
    Rule("platform.match", "VERIFIED", always,
         "Official {platform} record ({cert_id}) matches this document. ({detail}.)"),

    # Infosys: signed QR claims against the printed fields, never raw QR text.
    Rule("infosys.signature_unverified", "UNVERIFIED", lambda e: not e["signature_verified"],
         "Infosys QR authenticity could not be confirmed: {detail}."),
    Rule("infosys.qr_verified", "VERIFIED", lambda e: e["qr_only"],
         "Infosys QR digital signature is valid. These are the signed recipient and course details; compare them with the candidate and printed certificate. {detail}"),
    Rule("infosys.owner_mismatch", "FORGED", lambda e: e["name_match"] is False,
         "Candidate name on the document differs from the signed Infosys QR credential."),
    Rule("infosys.course_mismatch", "SUSPICIOUS", lambda e: e["course_match"] is False,
         "Course title on the document differs from the signed Infosys QR credential."),
    Rule("infosys.fields_unread", "UNVERIFIED", lambda e: e["name_match"] is None or e["course_match"] is None,
         "Infosys QR signature is valid, but the printed candidate and course could not both be compared."),
    Rule("infosys.match", "VERIFIED", always,
         "Printed candidate and course match the digitally signed Infosys QR credential. {detail}"),

    # link: a verification link that is not a supported platform's
    Rule("link.missing", "UNVERIFIED", lambda e: not e["url"],
         "No verification link provided on the certificate."),
    Rule("link.code_unreadable", "UNVERIFIED", lambda e: e["supported_host"],
         "This looks like a {supported_host} link, but its certificate code could not be read ({url}). " + MISREAD_HINT),
    Rule("link.unreachable", "UNVERIFIED", lambda e: e["error"],
         "Could not open the verification link {url} ({error}). " + MISREAD_HINT),
    Rule("link.not_found", "FAKE", lambda e: e["http_status"] == 404,
         "Verification link returned 404 Not Found ({url}). Record does not exist on the issuer's site."),
    Rule("link.unsupported_issuer", "UNVERIFIED", always,
         "Opened '{page}', but automatic owner verification is only supported for Coursera, Udemy, NPTEL and Credly."),

    # document: an upload that no issuer check could decide
    Rule("document.unreadable", "UNVERIFIED", lambda e: e["error"],
         "Could not read the certificate with {engine}: {error}. Try another extraction engine."),
    Rule("document.unmatched", "UNVERIFIED", always,
         "Document parsed but could not be matched against an authoritative registry."),

    # lookup: a certificate ID or hash looked up directly, with no registry record and nothing on-chain
    Rule("lookup.government_document", "VERIFIED", lambda e: e["government_document"],
         "Cryptographically authenticated government document verified from DigiLocker (API Setu Sandbox)."),
    Rule("lookup.id_not_found", "NOT_FOUND", lambda e: e["query"] == "id",
         "Certificate not found in registry."),
    Rule("lookup.hash_not_found", "NOT_FOUND", always,
         "Hash not found in primary institutional ledger. For third-party credentials (Udemy, Coursera, NPTEL), upload the certificate document so it can be verified against the platform registry."),

    # qr: a scanned QR code that is neither an ARTPortal verification link nor a supported platform's link
    Rule("qr.unrecognized", "UNVERIFIED", always,
         "The QR code reads '{payload}': it is not an ARTPortal verification link or a Coursera, Udemy, NPTEL or Credly certificate link, so it cannot be verified."),
]


def decide(check, **evidence):
    """
    The first rule of `check` whose condition holds, as {"verdict", "verdict_code", "verdict_color", "rule", "message"}.
    Pure: no I/O. Every check ends with a rule that always holds.
    """
    for rule in RULES:
        if rule.id.startswith(check + ".") and rule.when(evidence):
            verdict = rule.verdict.format(**evidence)
            code, color = VERDICT_STYLES[verdict]
            return {"verdict": verdict, "verdict_code": code, "verdict_color": color, "rule": rule.id, "message": rule.message.format(**evidence)}
    raise ValueError(f"No verdict rule for check '{check}'")


def blockchain_info_for(cert_hash):
    """On-chain state of a certificate hash, in the shape the API returns as "blockchain"."""
    info = {
        "status": "OFFLINE_OR_PENDING",
        "exists_on_chain": False,
        "is_revoked": False,
        "on_chain_verdict": None,
        "issued_at_timestamp": None
    }
    if not cert_hash:
        return info
    try:
        result = verify_cert(cert_hash)
    except ValueError as e:  # a malformed hash: report it, the database stays authoritative
        info["error"] = str(e)
        return info
    if result:
        exists, is_revoked, verdict, cert_type, platform, issued_at = result
        info.update({
            "status": "CONFIRMED",
            "exists_on_chain": exists,
            "is_revoked": is_revoked,
            "on_chain_verdict": verdict,
            "cert_type": "FirstParty" if cert_type == 0 else "ThirdParty",
            "platform": platform,
            "issued_at_timestamp": issued_at
        })
    return info


def chain_verdict(blockchain_info):
    """Verdict for a hash that exists only on-chain (no database record)."""
    return decide(
        "chain",
        is_revoked=bool(blockchain_info.get("is_revoked")),
        chain_flag=ON_CHAIN_FLAGS.get(blockchain_info.get("on_chain_verdict")),
        cert_type=blockchain_info.get("cert_type"),
    )


def record_verdict(cert, blockchain_info=None):
    """
    Verdict for a stored certificate record. blockchain_info is the dict built by blockchain_info_for
    (exists_on_chain, is_revoked, on_chain_verdict) or None when the chain was not queried. An issued (first-party)
    record counts only while its fields still hash to its anchored hash and that hash is on the chain.
    """
    chain = blockchain_info or {}
    status = str(cert.get("status") or "").upper()
    on_chain = bool(chain.get("exists_on_chain"))
    first_party = cert.get("certificate_type") == "FirstParty"
    return decide(
        "record",
        cert_id=cert.get("cert_id"),
        status=status,
        altered=first_party and record_hash(cert) != cert.get("cert_hash"),
        unanchored=first_party and not on_chain,
        revoked=status == "REVOKED" or bool(cert.get("is_revoked")) or bool(chain.get("is_revoked")),
        revocation_reason=cert.get("revocation_reason") or "not given",
        on_chain=on_chain,
        chain_flag=ON_CHAIN_FLAGS.get(chain.get("on_chain_verdict")) if on_chain else None,
    )
