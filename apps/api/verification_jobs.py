"""Persistent, sequential verification jobs; original PDFs live in private GridFS."""
import secrets
import threading
from datetime import datetime, timezone
from pathlib import PurePath

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from gridfs import GridFS
from pymongo import ReturnDocument
from pymongo.database import Database

from deps import get_db
from decision_engine import VerificationDecisionEngine
from extraction import ENGINES, DEFAULT_ENGINE

router = APIRouter()
_wake = threading.Event()
_started = False
_start_lock = threading.Lock()


def now():
    return datetime.now(timezone.utc)


def public_job(job):
    return {"id": job["_id"], "status": job["status"], "created_at": job["created_at"],
            "updated_at": job["updated_at"], "files": [{k: item.get(k) for k in
            ("name", "status", "verdict", "record_id", "error", "doc_hash") if k in item}
            for item in job["files"]]}


def run_one(db, job):
    index = next((i for i, item in enumerate(job["files"]) if item["status"] in ("queued", "processing")), None)
    if index is None:
        db.verification_jobs.update_one({"_id": job["_id"]}, {"$set": {"status": "done", "updated_at": now()}})
        return
    item = job["files"][index]
    db.verification_jobs.update_one({"_id": job["_id"]}, {"$set": {
        "status": "running", f"files.{index}.status": "processing", "updated_at": now()}})
    try:
        content = GridFS(db, collection="job_files").get(item["file_id"]).read()
        result = VerificationDecisionEngine.evaluate_document(content, item["name"], db,
                     engine=job["engine"], bypass_cache=job["fresh"])
        changes = {"status": "done", "verdict": result["verdict"],
                   "record_id": result.get("record_id"), "doc_hash": result.get("doc_hash")}
    except Exception as error:
        changes = {"status": "error", "error": str(error)[:300]}
    db.verification_jobs.update_one({"_id": job["_id"]}, {"$set": {
        **{f"files.{index}.{key}": value for key, value in changes.items()}, "updated_at": now()}})
    latest = db.verification_jobs.find_one({"_id": job["_id"]})
    if latest and not any(part["status"] == "queued" for part in latest["files"]):
        db.verification_jobs.update_one({"_id": job["_id"]}, {"$set": {"status": "done", "updated_at": now()}})


def worker(db):
    while True:
        try:
            job = db.verification_jobs.find_one_and_update({"status": "queued"},
                      {"$set": {"status": "running", "updated_at": now()}},
                      sort=[("created_at", 1)], return_document=ReturnDocument.AFTER)
            if job:
                run_one(db, job)
                latest = db.verification_jobs.find_one({"_id": job["_id"]})
                if latest and any(part["status"] == "queued" for part in latest["files"]):
                    db.verification_jobs.update_one({"_id": job["_id"], "status": "running"},
                                                    {"$set": {"status": "queued"}})
                continue
        except Exception:
            pass
        _wake.wait(1)
        _wake.clear()


def start_worker(db):
    global _started
    with _start_lock:
        if _started:
            return
        db.verification_jobs.update_many({"status": "running"}, {"$set": {"status": "queued"}})
        db.verification_jobs.update_many({"files.status": "processing"}, {"$set": {"files.$.status": "queued"}})
        threading.Thread(target=worker, args=(db,), daemon=True, name="verification-jobs").start()
        _started = True


@router.post("/jobs", status_code=202)
def create_job(files: list[UploadFile] = File(...), engine: str = Form(DEFAULT_ENGINE),
               fresh: bool = Form(False), db: Database = Depends(get_db)):
    if not 1 <= len(files) <= 20 or engine not in ENGINES:
        raise HTTPException(400, "Choose 1 to 20 PDFs and a supported OCR engine.")
    job_id = secrets.token_urlsafe(24)
    fs = GridFS(db, collection="job_files")
    items = []
    try:
        for file in files:
            content = file.file.read(25 * 1024 * 1024 + 1)
            if not content.startswith(b"%PDF") or not 0 < len(content) <= 25 * 1024 * 1024:
                raise HTTPException(400, "Each file must be a PDF up to 25 MB.")
            name = PurePath((file.filename or "certificate.pdf").replace("\\", "/")).name
            file_id = fs.put(content, filename=name, content_type="application/pdf")
            items.append({"file_id": file_id, "name": name, "status": "queued"})
        job = {"_id": job_id, "status": "queued", "files": items, "engine": engine,
               "fresh": fresh, "created_at": now(), "updated_at": now()}
        db.verification_jobs.insert_one(job)
    except Exception:
        for item in items:
            fs.delete(item["file_id"])
        raise
    start_worker(db)
    _wake.set()
    return public_job(job)


@router.get("/jobs/{job_id}")
def get_job(job_id: str, db: Database = Depends(get_db)):
    job = db.verification_jobs.find_one({"_id": job_id})
    if not job:
        raise HTTPException(404, "Verification job not found.")
    return public_job(job)


@router.post("/jobs/{job_id}/retry")
def retry_job(job_id: str, db: Database = Depends(get_db)):
    job = db.verification_jobs.find_one({"_id": job_id})
    if not job:
        raise HTTPException(404, "Verification job not found.")
    if job["status"] != "done":
        raise HTTPException(409, "Wait until this job has finished.")
    failed = [i for i, item in enumerate(job["files"]) if item["status"] == "error"]
    if not failed:
        raise HTTPException(409, "No failed files to retry.")
    changes = {f"files.{i}.status": "queued" for i in failed}
    for i in failed:
        changes[f"files.{i}.error"] = None
    db.verification_jobs.update_one({"_id": job_id, "status": "done"},
                                    {"$set": {**changes, "status": "queued", "updated_at": now()}})
    _wake.set()
    return public_job(db.verification_jobs.find_one({"_id": job_id}))


@router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: str, db: Database = Depends(get_db)):
    job = db.verification_jobs.find_one({"_id": job_id})
    if not job:
        raise HTTPException(404, "Verification job not found.")
    for i, item in enumerate(job["files"]):
        if item["status"] == "queued":
            db.verification_jobs.update_one({"_id": job_id}, {"$set": {f"files.{i}.status": "cancelled"}})
    db.verification_jobs.update_one({"_id": job_id}, {"$set": {"updated_at": now()}})
    latest = db.verification_jobs.find_one({"_id": job_id})
    if not any(item["status"] == "processing" for item in latest["files"]):
        db.verification_jobs.update_one({"_id": job_id}, {"$set": {"status": "done"}})
    return public_job(db.verification_jobs.find_one({"_id": job_id}))
