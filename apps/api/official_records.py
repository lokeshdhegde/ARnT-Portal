"""
Fetches a certificate's official record from the issuing platform itself.

  Coursera  https://www.coursera.org/api/certificate.v1/pdf/<code>   official PDF, 404 when the code does not exist
  Udemy     https://udemy-certificate.s3.amazonaws.com/image/<UC-id>.jpg   official image, 403 when the ID does not exist
  NPTEL     https://archive.nptel.ac.in/noc/Ecertificate/?q=<id>     page embedding the certificate image, or "Sorry you dont have a Certificate"
  Credly    https://www.credly.com/badges/<uuid>                     og:title "<badge> was issued by <issuer> to <name>."

Every fetcher returns {"status": "FOUND" | "NOT_FOUND" | "UNREACHABLE" | "CANNOT_CHECK", "student_name", "course_name",
"issue_date", "score" (NPTEL's consolidated score, e.g. "83%"), "url" (public verification page), "source", "detail"}.
"""
import re
import html
import base64
from urllib.parse import urljoin, urlsplit
from typing import Dict, Any, Optional

import pymupdf
import requests

from platform_layouts import parse_coursera
from extraction import DEFAULT_ENGINE, read_official_copy

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}
TIMEOUT = (5, 25)

# Placeholder Coursera prints when a learner hides their name
HIDDEN_NAMES = {"coursera learner"}


# The platform's public page for a certificate, the link a person follows to check it there
PUBLIC_PAGES = {
    "coursera": "https://www.coursera.org/verify/{}",
    "udemy": "https://www.udemy.com/certificate/{}/",
    "nptel": "https://archive.nptel.ac.in/noc/Ecertificate/?q={}",
    "credly": "https://www.credly.com/badges/{}",
}


def public_page(platform: str, cert_id: str) -> str:
    return PUBLIC_PAGES[platform.lower()].format(cert_id)


def record(status, url, source, student_name=None, course_name=None, issue_date=None, detail=None, score=None) -> Dict[str, Any]:
    return {
        "status": status,
        "student_name": student_name,
        "course_name": course_name,
        "issue_date": issue_date,
        "score": score,
        "url": url,
        "source": source,
        "detail": detail,
    }


def get(url):
    """GET with browser-like headers; network failures become None so callers report UNREACHABLE."""
    try:
        return requests.get(url, headers=HEADERS, timeout=TIMEOUT, allow_redirects=True)
    except requests.RequestException:
        return None


def coursera_verify_page(code: str) -> Optional[Dict[str, Any]]:
    """
    Second source: Coursera's public verify page server-renders "Completed by <name>" for course certificates.
    It shows the same generic page for Specializations, hidden names and unknown codes, so it can confirm a
    certificate but never prove one does not exist.
    """
    url = public_page("coursera", code)
    resp = get(url)
    owner = re.search(r"Completed by <strong>(.*?)</strong>", resp.text) if resp is not None and resp.ok else None
    if not owner:
        return None
    course = re.search(r'<meta[^>]*property="og:title"[^>]*content="Completion Certificate for ([^"]*)"', resp.text)
    return record("FOUND", url, "Coursera", html.unescape(owner.group(1)), html.unescape(course.group(1)) if course else None,
                  None, "Coursera verify page (the certificate PDF was unavailable)")


def coursera(code: str, engine: str) -> Dict[str, Any]:
    code = code.upper()
    url = public_page("coursera", code)
    resp = get(f"https://www.coursera.org/api/certificate.v1/pdf/{code}")
    if resp is not None and resp.status_code == 404:
        return record("NOT_FOUND", url, "Coursera", detail="Coursera has no certificate with this code")
    if resp is None or not resp.ok or "pdf" not in resp.headers.get("Content-Type", ""):
        reason = "Coursera could not be reached" if resp is None else f"Coursera answered HTTP {resp.status_code}"
        return coursera_verify_page(code) or record("UNREACHABLE", url, "Coursera", detail=reason)

    with pymupdf.open(stream=resp.content, filetype="pdf") as doc:
        # Coursera generates these PDFs in logical reading order; re-sorting by position interleaves
        # the signer column with the learner's name on two-column (Specialization) certificates
        text = "".join(page.get_text() for page in doc)
    fields = parse_coursera(text)
    name = fields.get("name")
    detail = "Official certificate PDF from Coursera"
    if name and name.lower() in HIDDEN_NAMES:
        name, detail = None, "The learner has hidden their name on Coursera"
    return record("FOUND", fields.get("verification_url") or url, "Coursera", name, fields.get("course"), fields.get("date"), detail)


def udemy(cert_id: str, engine: str) -> Dict[str, Any]:
    url = public_page("udemy", cert_id)
    resp = get(f"https://udemy-certificate.s3.amazonaws.com/image/{cert_id}.jpg")
    if resp is None:
        return record("UNREACHABLE", url, "Udemy", detail="Udemy could not be reached")
    if resp.status_code in (403, 404):
        return record("NOT_FOUND", url, "Udemy", detail="Udemy has no certificate with this ID")
    if not resp.ok:
        return record("UNREACHABLE", url, "Udemy", detail=f"Udemy answered HTTP {resp.status_code}")
    fields = read_official_copy(engine, resp.content, "Udemy")
    return record("FOUND", url, "Udemy", fields.get("name"), fields.get("course"), fields.get("date"), fields.get("note") or "Official certificate image from Udemy")


# The printed roll number (e.g. NPTEL22CS47S33195096) is 20 characters; the certificate ID in the
# QR code / verification link is the roll number plus a serial, so it is longer
NPTEL_CERT_ID = re.compile(r"^NPTEL[A-Z0-9]{20,}$", re.I)


def nptel(cert_id: str, engine: str) -> Dict[str, Any]:
    url = public_page("nptel", cert_id)
    if not NPTEL_CERT_ID.match(cert_id):
        return record("CANNOT_CHECK", url, "NPTEL", detail="only the roll number could be read; the certificate ID is in the QR code / verification link, which could not be read")
    resp = get(url)
    if resp is None:
        return record("UNREACHABLE", url, "NPTEL", detail="NPTEL could not be reached")
    if "dont have a Certificate" in resp.text or "don't have a Certificate" in resp.text:
        return record("NOT_FOUND", url, "NPTEL", detail="NPTEL has no certificate with this ID")
    images = re.findall(r"data:image/(?:jpe?g|png);base64,([A-Za-z0-9+/=]+)", resp.text)
    if not resp.ok or not images:
        return record("UNREACHABLE", url, "NPTEL", detail=f"NPTEL page could not be read (HTTP {resp.status_code})")
    fields = read_official_copy(engine, base64.b64decode(max(images, key=len)), "NPTEL")
    return record("FOUND", url, "NPTEL", fields.get("name"), fields.get("course"), None,
                  fields.get("note") or "Official certificate image from NPTEL", fields.get("score"))


def credly(badge_id: str, engine: str) -> Dict[str, Any]:
    if badge_id.startswith("go/"):
        short_url = "https://www.credly.com/" + badge_id
        url = short_url
        for _ in range(5):
            parsed = urlsplit(url)
            if (parsed.scheme != "https" or parsed.hostname not in ("credly.com", "www.credly.com")
                    or parsed.username or parsed.password or parsed.port not in (None, 443)):
                return record("UNREACHABLE", short_url, "Credly", detail="Credly short link left the trusted issuer domain")
            target = re.fullmatch(r"/badges/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})(?:/print)?/?", parsed.path, re.I)
            if target:
                result = credly(target.group(1), engine)
                result["resolved_cert_id"] = target.group(1)
                result["cert_id"] = target.group(1)
                return result
            try:
                response = requests.get(url, headers=HEADERS, timeout=TIMEOUT, allow_redirects=False)
            except requests.RequestException:
                break
            if response.status_code == 404:
                return record("NOT_FOUND", short_url, "Credly", detail="Credly has no badge with this short link")
            if response.status_code not in (301, 302, 303, 307, 308) or not response.headers.get("Location"):
                break
            url = urljoin(url, response.headers["Location"])
        return record("UNREACHABLE", short_url, "Credly", detail="Credly short link could not be resolved to a badge")
    url = public_page("credly", badge_id)
    resp = get(url)
    if resp is None:
        return record("UNREACHABLE", url, "Credly", detail="Credly could not be reached")
    if resp.status_code == 404:
        return record("NOT_FOUND", url, "Credly", detail="Credly has no badge with this ID")
    if not resp.ok:
        return record("UNREACHABLE", url, "Credly", detail=f"Credly answered HTTP {resp.status_code}")

    m = re.search(r'<meta[^>]*property="og:title"[^>]*content="([^"]*)"', resp.text)
    title = html.unescape(m.group(1)) if m else ""
    issued = re.match(r"^(.+?) was issued by (.+?) to (.+?)\.?$", title)
    if issued:
        badge, issuer, name = issued.groups()
        expired = "(Expired)" in badge
        badge = badge.replace("(Expired)", "").strip()
        detail = f"Badge issued by {issuer}" + (" (expired)" if expired else "")
        return record("FOUND", url, "Credly", name, badge, None, detail)
    # A real Credly page that is not a badge page (the badge ID does not exist)
    if re.search(r"<title>\s*Credly\s*</title>", resp.text):
        return record("NOT_FOUND", url, "Credly", detail="Credly has no badge with this ID")
    return record("UNREACHABLE", url, "Credly", detail="Credly page could not be read")


FETCHERS = {"coursera": coursera, "udemy": udemy, "nptel": nptel, "credly": credly}


def fetch_official_record(platform: str, cert_id: str, engine: str = DEFAULT_ENGINE) -> Optional[Dict[str, Any]]:
    """Official record for a supported platform, or None when the platform has no fetcher."""
    fetcher = FETCHERS.get((platform or "").lower())
    return fetcher(cert_id, engine) if fetcher else None


def link_target(url: str):
    """(platform, certificate ID) for a verification link of a supported platform, else (None, None)."""
    parsed = urlsplit(url or "")
    if parsed.hostname in ("credly.com", "www.credly.com") and parsed.scheme == "https":
        short = re.fullmatch(r"/go/([A-Za-z0-9_-]{4,80})/?", parsed.path)
        if short:
            return "Credly", "go/" + short.group(1)
    patterns = [
        ("Coursera", r"coursera\.org/(?:verify/(?:specialization/|professional-cert/)?|api/certificate\.v1/pdf/|account/accomplishments/(?:specialization/)?certificate/)([A-Z0-9]{8,20})"),
        ("Udemy", r"(?:ude\.my/|udemy\.com/certificate/|udemy-certificate\.s3\.amazonaws\.com/(?:image|pdf)/)(UC-[A-Za-z0-9-]+?)(?:\.jpg|\.pdf|/|$)"),
        ("NPTEL", r"nptel\.ac\.in/noc/(?:Ecertificate/\?q=|E_Certificate/)(NPTEL[A-Za-z0-9]+)"),
        ("Credly", r"credly\.com/(?:badges|earner/earned/badge)/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})"),
    ]
    for platform, pattern in patterns:
        m = re.search(pattern, url or "", re.I)
        if m:
            return platform, m.group(1)
    return None, None
