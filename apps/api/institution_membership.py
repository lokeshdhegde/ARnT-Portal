"""Institution portfolios link to verified certificates without changing their issuer."""
import hashlib
import unicodedata
from datetime import datetime, timezone

from fastapi import HTTPException

from institution_access import institution_records_query, issuer_ids
from upload_store import find_record
from verdicts import blockchain_info_for, record_verdict


def normalized_name(value):
    text = unicodedata.normalize("NFKC", value or "").casefold()
    return " ".join("".join(char if char.isalnum() or char.isspace() else " " for char in text).split())


def registered_institutions(db):
    institutions = {}
    by_email = {}
    for account in db.users.find({"role": "institution", "institution_name": {"$nin": [None, ""]}}):
        key = str(account["_id"])
        email = (account.get("email") or "").lower()
        institutions[key] = {"id": key, "name": account["institution_name"], "official_email": email,
                             "issuer_ids": [key]}
        if email:
            by_email[email] = key
    for institution in db.institutions.find():
        key = str(institution["_id"])
        email = (institution.get("admin_email") or "").lower()
        account_id = by_email.get(email) if email else None
        if account_id:
            institutions[account_id]["issuer_ids"].append(key)
        elif institution.get("name"):
            institutions[key] = {"id": key, "name": institution["name"], "official_email": email,
                                 "issuer_ids": [key]}
    return sorted(institutions.values(), key=lambda item: (item["name"].casefold(), item["id"]))


def assignment_options(db, user):
    allowed = set(issuer_ids(db, user)) if user.get("role") != "admin" else None
    return [{key: item[key] for key in ("id", "name", "official_email")} for item in registered_institutions(db)
            if allowed is None or allowed.intersection(item["issuer_ids"])]


def annotate_assignments(db, records):
    ids = [record["_id"] for record in records if record.get("_id") is not None]
    links = {}
    by_id = {str(record["_id"]): record for record in records if record.get("_id") is not None}
    for link in db.institution_certificate_links.find({"certificate_id": {"$in": ids}}):
        record = by_id[str(link["certificate_id"])]
        changed_name = normalized_name(record.get("student_name")) != normalized_name(link["candidate_name"])
        links.setdefault(str(link["certificate_id"]), []).append({
            "institution_id": link["institution_id"], "institution_name": link["institution_name"],
            "student_id": link.get("student_id"),
            "needs_review": bool(link.get("needs_review") or changed_name and link.get("student_id")),
        })
    return [{**record, "institution_assignments": links.get(str(record.get("_id")), [])} for record in records]


def roster_entries(db, user):
    institutions = registered_institutions(db)
    canonical = {alias: item for item in institutions for alias in item["issuer_ids"]}
    entries = {}
    for record in db.certificates.find(institution_records_query(db, user)):
        owner = str(record.get("university_id", ""))
        institution = canonical.get(owner, {"id": owner, "name": record.get("institution_name")})
        entries[(institution["id"], str(record["_id"]))] = {
            "record": record, "institution_id": institution["id"], "institution_name": institution["name"],
            "student_name": record.get("student_name") or "Unnamed student", "student_id": record.get("student_id"),
            "email": record.get("student_email"), "assigned": False,
        }
    query = {} if user.get("role") == "admin" else {"institution_id": {"$in": issuer_ids(db, user)}}
    links = list(db.institution_certificate_links.find(query))
    certificates = {str(record["_id"]): record for record in db.certificates.find({
        "_id": {"$in": [link["certificate_id"] for link in links]},
    })}
    for link in links:
        record = certificates.get(str(link["certificate_id"]))
        if not record:
            continue
        target = canonical.get(link["institution_id"], {"id": link["institution_id"], "name": link["institution_name"]})
        key = (target["id"], str(record["_id"]))
        if key in entries:
            continue
        current_name = record.get("student_name") or link["candidate_name"]
        changed_name = normalized_name(current_name) != normalized_name(link["candidate_name"])
        review = bool(link.get("needs_review") or changed_name and link.get("student_id"))
        entries[key] = {
            "record": record, "institution_id": target["id"], "institution_name": target["name"],
            "student_name": current_name if record.get("status") in ("VERIFIED", "ISSUED") else link["candidate_name"],
            "student_id": None if review else link.get("student_id"),
            "email": None, "assigned": True, "needs_review": review,
        }
    return sorted(entries.values(), key=lambda entry: str(entry["record"].get("created_at") or ""), reverse=True)


def student_groups(db, user):
    entries = roster_entries(db, user)
    known_ids = {}
    for entry in entries:
        if entry.get("student_id"):
            known_ids.setdefault((entry["institution_id"], normalized_name(entry["student_name"])), set()).add(entry["student_id"].strip().casefold())
    groups = {}
    own_ids = set(issuer_ids(db, user))
    for entry in entries:
        record = entry["record"]
        local_id = (entry.get("student_id") or "").strip()
        same_name_ids = (set() if entry.get("needs_review") else
                         known_ids.get((entry["institution_id"], normalized_name(entry["student_name"])), set()))
        identity = ("id:" + local_id.casefold() if local_id else "id:" + next(iter(same_name_ids)) if len(same_name_ids) == 1
                    else "name:" + normalized_name(entry["student_name"]))
        key = hashlib.sha256((entry["institution_id"] + "\0" + identity).encode()).hexdigest()
        if key not in groups:
            groups[key] = {"key": key, "student_name": entry["student_name"], "student_id": local_id or None,
                           "email": entry["email"], "institution_id": entry["institution_id"],
                           "institution_name": entry["institution_name"], "credentials_count": 0, "active_count": 0,
                           "revoked_count": 0, "review_count": 0, "certificates": []}
        group = groups[key]
        group["student_id"] = group["student_id"] or local_id or None
        group["email"] = group["email"] or entry["email"]
        group["credentials_count"] += 1
        status = str(record.get("status") or "UNVERIFIED").upper()
        counter = ("revoked_count" if record.get("is_revoked") or status == "REVOKED" else "review_count" if entry.get("needs_review")
                   else "active_count" if status in ("VERIFIED", "ISSUED") else "review_count")
        group[counter] += 1
        group["certificates"].append({**record, "_id": str(record["_id"]),
            "portfolio_institution_name": entry["institution_name"], "portfolio_student_id": local_id or None,
            "is_institution_assignment": entry["assigned"],
            "assignment_needs_review": bool(entry.get("needs_review")),
            "can_revoke": record.get("certificate_type") == "FirstParty" and
                          (user.get("role") == "admin" or record.get("university_id") in own_ids)})
    return sorted(groups.values(), key=lambda item: (item["student_name"].casefold(), item.get("student_id") or ""))


def assign_certificate(db, user, identifier, institution_id, student_id=""):
    target = next((item for item in assignment_options(db, user) if item["id"] == institution_id), None)
    if not target:
        raise HTTPException(status_code=403, detail="Choose a registered institution that you can manage.")
    certificate = find_record(db, identifier)
    if not certificate:
        raise HTTPException(status_code=404, detail="Certificate not found.")
    name = (certificate.get("student_name") or "").strip()
    if (not name or sum(char.isalpha() for char in name) < 2 or normalized_name(name) in
            {"unknown", "unnamed student", "not available", "name not extracted", "academic candidate"}):
        raise HTTPException(status_code=409, detail="A verified candidate name is required before adding this certificate.")
    if (certificate.get("verification_scope") == "qr" or certificate.get("rule") == "infosys.qr_verified"):
        raise HTTPException(status_code=409, detail="Verify the full certificate document before adding it to an institution. This record only confirms a QR code.")
    decision = record_verdict(certificate, blockchain_info_for(certificate.get("cert_hash")))
    if decision["verdict"] != "VERIFIED":
        raise HTTPException(status_code=409, detail="Only currently verified, non-revoked certificates can be added to an institution.")
    student_id = (student_id or "").strip()
    key = hashlib.sha256((institution_id + "\0" + str(certificate["_id"])).encode()).hexdigest()
    existing = db.institution_certificate_links.find_one({"_id": key})
    changed_name = existing and normalized_name(existing["candidate_name"]) != normalized_name(name)
    groups = [group for group in student_groups(db, user) if group["institution_id"] == institution_id]
    if student_id:
        matching_students = [group for group in groups if (group.get("student_id") or "").casefold() == student_id.casefold()]
        if any(normalized_name(group["student_name"]) != normalized_name(name) for group in matching_students):
            raise HTTPException(status_code=409, detail="That student ID belongs to a different candidate in this institution.")
    else:
        matches = [group for group in groups if normalized_name(group["student_name"]) == normalized_name(name) and group.get("student_id")]
        if len(matches) > 1:
            raise HTTPException(status_code=409, detail="More than one student has this name. Enter the student's registration number to select the correct student.")
        if matches:
            student_id = matches[0]["student_id"]
    if (existing and existing.get("student_id") and student_id and not changed_name and not existing.get("needs_review")
            and existing["student_id"].casefold() != student_id.casefold()):
        raise HTTPException(status_code=409, detail="This certificate is already assigned to another student ID in the institution.")
    if existing and not changed_name and not existing.get("needs_review") and not student_id:
        student_id = existing.get("student_id") or ""
    db.institution_certificate_links.update_one({"_id": key}, {"$set": {
        "candidate_name": name, "student_id": student_id or None, "needs_review": False,
    }, "$setOnInsert": {
        "institution_id": institution_id, "institution_name": target["name"], "certificate_id": certificate["_id"],
        "assigned_by": user["user_id"], "assigned_at": datetime.now(timezone.utc),
    }}, upsert=True)
    annotated = annotate_assignments(db, [certificate])[0]
    annotated["_id"] = str(annotated["_id"])
    return {"success": True, "certificate": annotated, "institution": target, "student_name": name,
            "message": f"{name}'s certificate is now in {target['name']}'s student records."}


def migrate_certificate_links(db, source_id, target_id):
    """Keep portfolio links when two confirmed copies merge into one issuer record."""
    for link in db.institution_certificate_links.find({"certificate_id": source_id}):
        key = hashlib.sha256((link["institution_id"] + "\0" + str(target_id)).encode()).hexdigest()
        target = db.institution_certificate_links.find_one({"_id": key})
        if target and link.get("student_id") and target.get("student_id") and link["student_id"].casefold() != target["student_id"].casefold():
            db.institution_certificate_links.update_one({"_id": key}, {"$set": {"needs_review": True}})
        elif target and not target.get("student_id") and link.get("student_id"):
            db.institution_certificate_links.update_one({"_id": key}, {"$set": {"student_id": link["student_id"]}})
        else:
            db.institution_certificate_links.update_one({"_id": key}, {"$setOnInsert": {
                **{field: value for field, value in link.items() if field != "_id"}, "certificate_id": target_id,
            }}, upsert=True)
        db.institution_certificate_links.delete_one({"_id": link["_id"]})
