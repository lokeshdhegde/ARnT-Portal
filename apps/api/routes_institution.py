"""Institutions that issue certificates: the seeded registry, institution profiles and the issuers on certificates."""
from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo.database import Database

from deps import get_db, require_roles
from institution_membership import assignment_options, roster_entries, student_groups

router = APIRouter()


@router.get("/assignment-options")
def assignable_institutions(user: dict = Depends(require_roles("institution", "admin")), db: Database = Depends(get_db)):
    return {"institutions": assignment_options(db, user)}


@router.get("/students")
def institution_students(
    q: str = "", offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200),
    user: dict = Depends(require_roles("institution", "admin")), db: Database = Depends(get_db),
):
    groups = student_groups(db, user)
    query = q.strip().casefold()
    matching = [group for group in groups if not query or any(
        query in str(group.get(field) or "").casefold()
        for field in ("student_name", "student_id", "email", "institution_name")
    )]
    return {
        "students": [{k: v for k, v in group.items() if k != "certificates"} for group in matching[offset:offset + limit]],
        "total": len(matching), "total_students": len(groups),
        "total_certificates": sum(group["credentials_count"] for group in groups),
        "revoked_count": sum(group["revoked_count"] for group in groups),
    }


@router.get("/students/{key}")
def institution_student(
    key: str, user: dict = Depends(require_roles("institution", "admin")), db: Database = Depends(get_db),
):
    group = next((group for group in student_groups(db, user) if group["key"] == key), None)
    if not group:
        raise HTTPException(status_code=404, detail="Student not found in your institution's records.")
    return {"student": group}


@router.get("/records")
def institution_records(
    q: str = "", offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200),
    user: dict = Depends(require_roles("institution", "admin")), db: Database = Depends(get_db),
):
    records = []
    seen = set()
    own_ids = {str(user["user_id"])}
    from institution_access import issuer_ids
    own_ids.update(issuer_ids(db, user))
    for entry in roster_entries(db, user):
        record = entry["record"]
        key = str(record["_id"])
        if key in seen:
            continue
        seen.add(key)
        if q.strip() and not any(q.strip().casefold() in str(value or "").casefold()
                                for value in [record.get(field) for field in ("student_name", "student_id", "course_name", "cert_id", "institution_name")]
                                + [entry.get("student_id"), entry.get("institution_name")]):
            continue
        records.append({**record, "_id": key, "is_institution_assignment": entry["assigned"],
                        "portfolio_institution_name": entry["institution_name"],
                        "portfolio_student_id": entry.get("student_id"),
                        "assignment_needs_review": bool(entry.get("needs_review")),
                        "can_revoke": record.get("certificate_type") == "FirstParty" and
                                      (user.get("role") == "admin" or record.get("university_id") in own_ids)})
    return {"records": records[offset:offset + limit], "total": len(records)}


@router.get("/list")
@router.get("/", include_in_schema=False)
def list_institutions(db: Database = Depends(get_db)):
    """Every institution with its issued-certificate and student counts."""
    issued = {
        row["_id"]: row
        for row in db.certificates.aggregate([
            {"$match": {"institution_name": {"$nin": [None, ""]}}},
            {"$group": {
                "_id": "$institution_name",
                "issuer_id": {"$first": "$university_id"},
                "credentials": {"$sum": 1},
                "students": {"$addToSet": "$student_id"},
            }},
        ])
    }
    known = [(str(doc["_id"]), doc["name"], doc.get("admin_email")) for doc in db.institutions.find()]
    known += [
        (str(doc["_id"]), doc["institution_name"], doc["email"])
        for doc in db.users.find({"role": "institution", "institution_name": {"$nin": [None, ""]}})
    ]
    known += [(row["issuer_id"], name, None) for name, row in issued.items()]

    institutions = {}
    for institution_id, name, email in known:
        if name in institutions:
            continue
        counts = issued.get(name, {})
        institutions[name] = {
            "id": institution_id,
            "name": name,
            "institution_name": name,
            "official_email": email,
            "status": "Active",
            "credentials_count": counts.get("credentials", 0),
            "students_count": len(counts.get("students", [])),
        }
    return {"institutions": list(institutions.values())}
