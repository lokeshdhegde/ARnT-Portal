"""Review signals for distinct documents claiming one issuer credential ID."""
from collections import defaultdict
from cross_verifier import same_person, compare_courses


def conflict_alerts(db, limit=30):
    groups = defaultdict(list)
    projection = {"record_id": 1, "filename": 1, "checked_at": 1, "scope": 1,
                  "claimed_cert_id": 1, "claimed_platform": 1, "printed_name": 1, "printed_course": 1,
                  "result.verdict": 1, "result.extracted_fields.cert_id": 1,
                  "result.extracted_fields.platform": 1, "result.extracted_fields.name": 1,
                  "result.extracted_fields.course": 1, "result.extracted_fields.printed_fields": 1}
    cursor = db.upload_documents.find({"scope": "document", "$or": [
        {"claimed_cert_id": {"$exists": True}}, {"result.extracted_fields.cert_id": {"$exists": True}}]}, projection)
    for doc in cursor:
        fields = doc.get("result", {}).get("extracted_fields") or {}
        printed = fields.get("printed_fields") if isinstance(fields.get("printed_fields"), dict) else fields
        issuer_id = (doc.get("claimed_cert_id") or fields.get("cert_id") or "").strip()
        platform = (doc.get("claimed_platform") or fields.get("platform") or "").strip()
        name = (doc.get("printed_name") or printed.get("name") or "").strip()
        course = (doc.get("printed_course") or printed.get("course") or "").strip()
        if not issuer_id or not platform or platform.lower() == "unknown" or not (name or course):
            continue
        groups[(platform.casefold(), issuer_id.casefold())].append({
            "doc_hash": doc["_id"], "record_id": doc.get("record_id"),
            "filename": doc.get("filename"), "name": name, "course": course,
            "verdict": doc.get("result", {}).get("verdict"), "checked_at": doc.get("checked_at")})
    alerts = []
    for (platform, issuer_id), documents in groups.items():
        if len(documents) < 2:
            continue
        disagreeing = []
        for i, first in enumerate(documents):
            for other in documents[i+1:]:
                different_name = bool(first["name"] and other["name"] and
                                      not same_person(first["name"], other["name"]))
                different_course = bool(first["course"] and other["course"] and
                                        not compare_courses(first["course"], None, other["course"])[0])
                if different_name or different_course:
                    disagreeing.extend((first, other))
        if disagreeing:
            seen = set()
            relevant = []
            for item in disagreeing:
                if item["doc_hash"] not in seen:
                    seen.add(item["doc_hash"])
                    relevant.append(item)
            alerts.append({"platform": platform.title(), "issuer_id": issuer_id,
                           "documents": relevant, "count": len(relevant)})
    alerts.sort(key=lambda item: max((doc["checked_at"] for doc in item["documents"] if doc["checked_at"]), default=""), reverse=True)
    return {"alerts": alerts[:limit], "total": len(alerts)}
