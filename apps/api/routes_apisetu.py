"""
DigiLocker (API Setu) sandbox: the OAuth sign-in, the student's document list, and fetching a document,
which fingerprints it and logs it on the blockchain. The documents are demo data.
"""
import hashlib
import secrets
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from pymongo.database import Database

from blockchain import log_third_party, verify_cert
from deps import get_db
from settings import settings

router = APIRouter()

SANDBOX_AUTHORIZE_URL = "https://sandbox.apisetu.gov.in/oauth/v2/authorize"
SCOPE = "digilocker.documents.read"
NO_WALLET = "0x0000000000000000000000000000000000000000"

# Sign-in codes handed out by /authorize and not exchanged yet, by OAuth state (CSRF protection)
pending_codes = {}

# Demo Pre-populated DigiLocker Documents for Academic Records & Transcript Portal
MOCK_DIGILOCKER_DOCUMENTS = [
    {
        "doc_id": "ARTP-DEG-2024-CS001",
        "doc_type": "DEGREE_MARKSHEET",
        "title": "Bachelor of Technology (Computer Science) - 6th Semester Marksheet",
        "issuer": "National Institute of Technology",
        "student_name": "Student",
        "usn": "ARTP21CS001",
        "semester": 6,
        "sgpa": 8.75,
        "issue_date": "2024-07-15",
        "raw_xml": (
            "<Marksheet>\n"
            "  <StudentName>Student</StudentName>\n"
            "  <USN>ARTP21CS001</USN>\n"
            "  <University>National Institute of Technology</University>\n"
            "  <Semester>6</Semester>\n"
            "  <SGPA>8.75</SGPA>\n"
            "  <IssueDate>2024-07-15</IssueDate>\n"
            "  <Signature>DIGILOCKER_GOV_CERT_RSA_SIG_VALID_2024</Signature>\n"
            "</Marksheet>"
        )
    },
    {
        "doc_id": "ARTP-DEG-2024-CS042",
        "doc_type": "DEGREE_MARKSHEET",
        "title": "Bachelor of Technology (Computer Science) - Degree Certificate",
        "issuer": "National Institute of Technology",
        "student_name": "Student",
        "usn": "ARTP21CS042",
        "semester": 8,
        "sgpa": 9.15,
        "issue_date": "2024-08-20",
        "raw_xml": (
            "<Marksheet>\n"
            "  <StudentName>Student</StudentName>\n"
            "  <USN>ARTP21CS042</USN>\n"
            "  <University>National Institute of Technology</University>\n"
            "  <Semester>8</Semester>\n"
            "  <SGPA>9.15</SGPA>\n"
            "  <IssueDate>2024-08-20</IssueDate>\n"
            "  <Signature>DIGILOCKER_GOV_CERT_RSA_SIG_VALID_2024</Signature>\n"
            "</Marksheet>"
        )
    }
]
CATALOG_FIELDS = ("doc_id", "doc_type", "title", "issuer", "student_name", "usn", "issue_date")

sandbox_bearer = HTTPBearer(auto_error=False, scheme_name="DigiLocker sandbox token", description="access_token from /api/apisetu/token")


def require_sandbox_token(credentials: Optional[HTTPAuthorizationCredentials] = Depends(sandbox_bearer)):
    if credentials is None:
        raise HTTPException(status_code=401, detail="Missing or invalid Bearer token")


class TokenRequest(BaseModel):
    code: str
    state: str = Field(description="The state returned by /authorize")


class FetchRequest(BaseModel):
    doc_id: str
    student_wallet: str = Field(NO_WALLET, pattern=r"^0x[0-9a-fA-F]{40}$")


@router.get("/authorize")
def get_authorization_url(redirect_uri: Optional[str] = None):
    """
    Step 1: the OAuth 2.0 authorization URL of the DigiLocker sandbox, with a state value against CSRF.
    For the demo it also returns a simulated callback (sign-in code and state).
    """
    state = secrets.token_hex(16)
    demo_code = f"SANDBOX_CODE_{secrets.token_hex(6).upper()}"
    pending_codes[state] = demo_code
    redirect_uri = redirect_uri or f"{settings.verify_base_url}/vault/callback"
    query = urlencode({
        "response_type": "code",
        "client_id": settings.api_setu_client_id,
        "redirect_uri": redirect_uri,
        "scope": SCOPE,
        "state": state,
    })
    return {
        "authorization_url": f"{SANDBOX_AUTHORIZE_URL}?{query}",
        "state": state,
        "redirect_uri": redirect_uri,
        "simulation": {
            "is_sandbox": True,
            "demo_auth_code": demo_code,
            "callback_url": f"{redirect_uri}?{urlencode({'code': demo_code, 'state': state})}",
        },
    }


@router.post("/token")
def exchange_token(body: TokenRequest):
    """Step 2: exchanges the sign-in code for an access token; code and state must be a pair handed out by /authorize."""
    if pending_codes.pop(body.state, None) != body.code:
        raise HTTPException(status_code=400, detail="Unknown, mismatched or already used sign-in code: start again at /authorize.")
    return {
        "access_token": f"SANDBOX_ACCESS_TOKEN_{secrets.token_hex(12)}",
        "token_type": "Bearer",
        "expires_in": 3600,
        "scope": SCOPE,
    }


@router.get("/documents", dependencies=[Depends(require_sandbox_token)])
def list_available_documents():
    """Step 3: the certificates in the student's DigiLocker (without their XML)."""
    return {
        "success": True,
        "documents": [{field: doc[field] for field in CATALOG_FIELDS} for doc in MOCK_DIGILOCKER_DOCUMENTS],
        "source": "DigiLocker / API Setu Sandbox",
    }


@router.post("/fetch-and-verify", dependencies=[Depends(require_sandbox_token)])
def fetch_and_verify_document(body: FetchRequest, db: Database = Depends(get_db)):
    """
    Step 4: pulls the document, accepts its DigiLocker signature (sandbox), computes its SHA-256 fingerprint
    and logs it on the blockchain as a third-party certificate.
    """
    doc = next((d for d in MOCK_DIGILOCKER_DOCUMENTS if d["doc_id"] == body.doc_id), None)
    if doc is None:
        raise HTTPException(status_code=404, detail=f"Document ID '{body.doc_id}' not found in DigiLocker.")

    doc_hash = "0x" + hashlib.sha256(doc["raw_xml"].encode("utf-8")).hexdigest()
    if verify_cert(doc_hash)[0]:
        # Fetched before: the contract accepts each hash once
        blockchain_tx = (db.government_documents.find_one({"doc_id": body.doc_id}) or {}).get("blockchain_tx")
    else:
        blockchain_tx = log_third_party(
            cert_hash_hex=doc_hash,
            student_wallet=body.student_wallet,
            platform="digilocker",
            ipfs_cid=f"ipfs://digilocker-mock/{body.doc_id}",
            verdict=1,  # VERIFIED
        )

    record = {
        "doc_id": body.doc_id,
        "doc_hash": doc_hash,
        "student_name": doc["student_name"],
        "usn": doc["usn"],
        "university": doc["issuer"],
        "semester": doc["semester"],
        "sgpa": doc["sgpa"],
        "issue_date": doc["issue_date"],
        "signature_valid": True,
        "signature_authority": "National Informatics Centre (NIC) DigiLocker CA",
        "source": "DigiLocker (API Setu Sandbox)",
        "verdict": "VERIFIED",
        "verdict_color": "green",
        "blockchain_tx": blockchain_tx,
        "timestamp": datetime.now(timezone.utc),
    }
    db.government_documents.update_one({"doc_id": body.doc_id}, {"$set": record}, upsert=True)
    return {
        "success": True,
        "verdict": "VERIFIED",
        "verdict_color": "green",
        "document": record,
        "blockchain_tx": blockchain_tx,
    }
