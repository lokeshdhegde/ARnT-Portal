"""Issuer ownership is tied to account IDs, never a user-editable institution name."""
from fastapi import HTTPException


def issuer_ids(db, user):
    ids = [user["user_id"]]
    for institution in db.institutions.find({"admin_email": user.get("email", "")}):
        ids.append(str(institution["_id"]))
    return ids


def institution_records_query(db, user):
    query = {"certificate_type": "FirstParty"}
    if user.get("role") != "admin":
        query["university_id"] = {"$in": issuer_ids(db, user)}
    return query


def require_record_owner(db, user, record):
    if user.get("role") == "admin":
        return
    if record.get("certificate_type") != "FirstParty" or record.get("university_id") not in issuer_ids(db, user):
        raise HTTPException(status_code=403, detail="You can only manage certificates issued by your institution.")
