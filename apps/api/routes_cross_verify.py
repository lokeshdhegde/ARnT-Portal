"""Verifies a third-party certificate (Coursera, Udemy, NPTEL, Credly) against the issuing platform's own record."""
import logging
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from pymongo.database import Database

from blockchain import log_third_party
from cross_verifier import PlatformCrossVerifier
from deps import get_db
from extraction import DEFAULT_ENGINE, ENGINES

router = APIRouter()
log = logging.getLogger(__name__)


class LinkCheck(BaseModel):
    """A certificate's public verification link, with the name and course the candidate claims (both optional)."""
    model_config = ConfigDict(str_strip_whitespace=True)

    verification_url: str = ""
    student_name: str = ""
    course_name: str = ""
    engine: Literal[ENGINES] = DEFAULT_ENGINE

    def claim(self) -> dict:
        # Without a claimed name there is nothing to compare; the platform's record itself is the answer
        return {"name": self.student_name, "course": self.course_name, "link_only": not self.student_name}


class PlatformCheck(LinkCheck):
    """A certificate identified by platform and certificate ID (or by verification_url when those are missing)."""
    platform: str = ""
    cert_id: str = ""
    cert_hash: str = Field("", pattern=r"^((0x)?[0-9a-fA-F]{64})?$", description="SHA-256 of the certificate file; when given, the verdict is also logged on the blockchain")
    student_wallet: str = Field("", pattern=r"^(0x[0-9a-fA-F]{40})?$", description="The student's Ethereum address (optional)")


@router.post("/verify")
def verify_on_platform(check: PlatformCheck, db: Database = Depends(get_db)):
    """Compares the claimed name and course with the platform's official record of the certificate."""
    if not (check.platform and check.cert_id):
        if not check.verification_url:
            raise HTTPException(status_code=400, detail="platform and cert_id (or verification_url) are required fields.")
        result = PlatformCrossVerifier.verify_by_link(check.verification_url, check.claim(), engine=check.engine)
        return {"success": True, "verdict": result["verdict"], "verification": result, "blockchain_tx": None}

    result = PlatformCrossVerifier.verify(check.platform, check.cert_id, check.claim(), engine=check.engine)

    blockchain_tx = None
    if check.cert_hash:
        cert_hash = check.cert_hash if check.cert_hash.startswith("0x") else f"0x{check.cert_hash}"
        try:
            blockchain_tx = log_third_party(
                cert_hash_hex=cert_hash,
                student_wallet=check.student_wallet,
                platform=check.platform.lower(),
                ipfs_cid="",
                verdict=result["verdict_code"],
            )
        except Exception as e:  # the platform's verdict stands even when the contract rejects the entry (it holds each hash once)
            log.warning("Third-party verdict for %s not logged on-chain: %s", cert_hash, e)

    db.third_party_verifications.insert_one({
        "platform": check.platform,
        "cert_id": check.cert_id,
        "cert_hash": check.cert_hash,
        "verdict": result["verdict"],
        "verdict_code": result["verdict_code"],
        "verdict_color": result["verdict_color"],
        "match_score": result.get("match_score"),
        "scraped_data": result.get("scraped_data"),
        "blockchain_tx": blockchain_tx,
        "timestamp": datetime.now(timezone.utc),
    })
    return {"success": True, "verdict": result["verdict"], "verification": result, "blockchain_tx": blockchain_tx}


@router.post("/url")
def verify_by_link(check: LinkCheck):
    """Verifies an external certificate by its public verification link."""
    if not check.verification_url:
        raise HTTPException(status_code=400, detail="verification_url is required.")
    result = PlatformCrossVerifier.verify_by_link(check.verification_url, check.claim(), engine=check.engine)
    return {"success": True, "verdict": result["verdict"], "verification": result}
