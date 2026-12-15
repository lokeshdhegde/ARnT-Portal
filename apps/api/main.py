"""
ARTPortal API. Run from apps/api:  python -m uvicorn main:app --host 0.0.0.0 --port 5000
Interactive documentation: http://127.0.0.1:5000/docs
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pymongo.errors import ServerSelectionTimeoutError
from starlette.exceptions import HTTPException

import blockchain
import routes_apisetu
import routes_auth
import routes_certificate
import routes_cross_verify
import routes_institution
import routes_ocr
import routes_system
import routes_verify
import verification_jobs
from deps import get_db
from settings import settings

log = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app: FastAPI):
    db = get_db()
    try:
        routes_auth.prepare_users(db)
        for field in ("cert_id", "cert_hash", "document_hashes", "student_id"):
            db.certificates.create_index(field)
        db.certificates.create_index([("created_at", -1)])
        db.upload_documents.create_index("record_id")
        db.upload_documents.create_index([("claimed_platform", 1), ("claimed_cert_id", 1)])
        db.verification_jobs.create_index([("status", 1), ("created_at", 1)])
        db.institution_certificate_links.create_index("certificate_id")
        db.institution_certificate_links.create_index("institution_id")
        db.certificates.create_index("issued_document_hash", unique=True,
                                     partialFilterExpression={"issued_document_hash": {"$type": "string"}})
    except ServerSelectionTimeoutError as exc:
        raise RuntimeError("MongoDB is not reachable (MONGO_URI in .env): start MongoDB, then the API.") from exc

    verification_jobs.start_worker(db)
    log.info("Blockchain: %s", blockchain.chain_status())
    yield


app = FastAPI(
    title="ARTPortal API",
    version="3",
    description="Academic certificate issuing and verification. Every /api/certificate and /api/institution "
                "endpoint is also served under the plural prefix (/api/certificates, /api/institutions).",
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException):
    """Errors keep the {"error": message} shape the web app reads."""
    return JSONResponse({"error": exc.detail}, status_code=exc.status_code, headers=exc.headers)


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError):
    """Invalid input: a readable "error" for the web app, plus FastAPI's usual "detail" list."""
    errors = jsonable_encoder(exc.errors())
    problems = []
    for error in errors:
        field = ".".join(str(part) for part in error["loc"][1:]) or error["loc"][0]
        problems.append(f"{field}: {error['msg']}")
    return JSONResponse({"error": "; ".join(problems), "detail": errors}, status_code=422)


@app.get("/health", tags=["System"])
@app.get("/api/health", include_in_schema=False)
def health_check():
    return {"status": "ok", "service": "cert-verifier-api"}


app.include_router(routes_auth.router, prefix="/api/auth", tags=["Profiles"])
app.include_router(routes_institution.router, prefix="/api/institution", tags=["Institutions"])
app.include_router(routes_institution.router, prefix="/api/institutions", include_in_schema=False)
app.include_router(routes_certificate.router, prefix="/api/certificate", tags=["Certificates"])
app.include_router(routes_certificate.router, prefix="/api/certificates", include_in_schema=False)
app.include_router(routes_verify.router, prefix="/api/verify", tags=["Verification"])
app.include_router(verification_jobs.router, prefix="/api/verify", tags=["Verification jobs"])
app.include_router(routes_ocr.router, prefix="/api/ocr", tags=["OCR"])
app.include_router(routes_cross_verify.router, prefix="/api/cross-verify", tags=["Platform records"])
app.include_router(routes_apisetu.router, prefix="/api/apisetu", tags=["DigiLocker sandbox"])
app.include_router(routes_system.router, prefix="/api/system", tags=["System"])


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=settings.port)
