import re
import html
import unicodedata
import requests
from difflib import SequenceMatcher
from typing import Dict, Any, Optional

from verdicts import decide
from official_records import HEADERS, TIMEOUT, fetch_official_record, link_target
from extraction import DEFAULT_ENGINE


def fold(text: Optional[str]) -> str:
    """Lowercase with accents removed ("Castellón" -> "castellon")."""
    return unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()


def calculate_similarity(str1: Optional[str], str2: Optional[str]) -> float:
    """Calculates normalized Levenshtein-like similarity ratio between two strings (0.0 to 1.0)."""
    if not str1 or not str2:
        return 0.0
    s1 = re.sub(r'[^a-z0-9\s]', '', fold(str1).strip())
    s2 = re.sub(r'[^a-z0-9\s]', '', fold(str2).strip())
    if not s1 or not s2:
        return 0.0
    return SequenceMatcher(None, s1, s2).ratio()


def get_ocr_candidate_variants(cert_id: str) -> list:
    """Generates candidate variants for common OCR letter/digit confusions."""
    cid = cert_id.strip()
    variants = [cid]

    # Common OCR character confusions: S <-> 5, O <-> 0, I <-> 1
    pairs = [('S', '5'), ('5', 'S'), ('O', '0'), ('0', 'O'), ('I', '1'), ('1', 'I')]
    for c1, c2 in pairs:
        if c1 in cid:
            variants.append(cid.replace(c1, c2))

    return list(dict.fromkeys(variants))


FRAMEWORK = "Official platform record (requests + PDF/OCR reader)"
NOT_READ = "Not extracted"
NOT_AVAILABLE = "Not available on platform"


def normalize_text(text: Optional[str]) -> str:
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9\s]', '', fold(text))).strip()


# Letters OCR confuses in sans-serif type ("Iyer" read as "lyer"), compared as one
OCR_LOOKALIKES = str.maketrans("l105", "iios")


def word_match(word: str, other: str) -> bool:
    word, other = word.translate(OCR_LOOKALIKES), other.translate(OCR_LOOKALIKES)
    if len(word) == 1 or len(other) == 1:
        return word[0] == other[0]  # an initial stands for the word
    return SequenceMatcher(None, word, other).ratio() >= 0.8  # tolerates an OCR slip, not a different word


def same_person(name_a: Optional[str], name_b: Optional[str]) -> bool:
    """
    Whether two readings of a name are the same person: every word of the shorter name matches a word of the
    longer one. Extra middle names, initials, accents and small OCR slips pass; a different first name or
    surname does not (whole-string similarity would let "Arjun Castellanos" pass for "Juan Castellanos").
    """
    a, b = normalize_text(name_a).split(), normalize_text(name_b).split()
    if not a or not b:
        return False
    shorter, longer = sorted([a, b], key=len)
    # OCR may drop spaces ("AnnaMaria De Souza"): a word may also match 2-3 adjacent words joined
    candidates = longer + ["".join(longer[i:i + n]) for n in (2, 3) for i in range(len(longer) - n + 1)]
    return all(any(word_match(w, other) for other in candidates) for w in shorter)


def compare_names(document_name: str, raw_text: Optional[str], registry_name: Optional[str]):
    """
    Compares the name on the document with the platform's record of the owner.
    Returns (match, similarity, document_value); match is None when no comparison was possible.
    """
    if not registry_name:
        return None, 0.0, document_name
    # Fewer than 4 letters is OCR debris (e.g. a salutation read as "Tk"), not a name
    if len(re.sub(r"[^a-z]", "", (document_name or "").lower())) < 4:
        return None, 0.0, document_name
    if document_name.lower() not in ("not extracted", "n/a", "none"):
        return same_person(document_name, registry_name), calculate_similarity(document_name, registry_name), document_name
    # No name read from the document: ownership cannot be confirmed, but nothing proves a forgery either
    return None, 0.0, document_name


def compare_courses(document_course: str, raw_text: Optional[str], registry_course: Optional[str]):
    """Returns (match, similarity); match is None when either side is missing."""
    if not registry_course:
        return None, None
    if not document_course or document_course.lower() in ("not extracted", "n/a", "none"):
        return None, None
    # Compare the extracted title itself. Shared boilerplate, a badge thumbnail or
    # a skill list cannot overrule a contradictory title in the completion claim.
    document_tokens = re.findall(r"[a-z0-9]+[+#]*", fold(document_course))
    registry_tokens = re.findall(r"[a-z0-9]+[+#]*", fold(registry_course))
    document, registry = "".join(document_tokens), "".join(registry_tokens)
    if not document or not registry:
        return None, None
    similarity = SequenceMatcher(None, document, registry).ratio()
    if re.findall(r"\d+(?:\.\d+)*", document_course) != re.findall(r"\d+(?:\.\d+)*", registry_course):
        return False, similarity
    if document == registry:
        return True, 1.0
    words_match = len(document_tokens) == len(registry_tokens) and all(
        a == b or (min(len(a), len(b)) >= 5 and SequenceMatcher(None, a, b).ratio() >= 0.85)
        for a, b in zip(document_tokens, registry_tokens))
    return similarity >= 0.93 and words_match, similarity


def compare_scores(document_score: Optional[str], official_score: Optional[str]) -> Optional[bool]:
    """Whether the score printed on the document ("83%") is the platform's; None unless both were read."""
    if not document_score or not official_score:
        return None
    return re.sub(r"\D", "", document_score) == re.sub(r"\D", "", official_score)


def compare_with_record(ocr_data: Dict[str, Any], official: Dict[str, Any], cert_id: str, registry_id: str):
    """The document's fields against the platform's record: (comparison table, evidence for the "platform" rules)."""
    raw_text = ocr_data.get("raw_text")
    doc_course = ocr_data.get("course") or ""
    name_match, name_sim, doc_name = compare_names(ocr_data.get("name") or "", raw_text, official["student_name"])
    # Some layouts print the name twice (NPTEL: cover letter and certificate). The second copy is compared
    # strictly, so editing only one of them is caught even though the other still carries the owner's name.
    second_name = ocr_data.get("certificate_name")
    if second_name and name_match is not False:
        second_match, second_sim, _ = compare_names(second_name, None, official["student_name"])
        if second_match is False:
            name_match, name_sim, doc_name = False, second_sim, second_name
    course_match, course_sim = compare_courses(doc_course, raw_text, official["course_name"])
    doc_score, official_score = ocr_data.get("score"), official.get("score")
    score_match = compare_scores(doc_score, official_score)

    comparison = {
        "candidate_name": {"document_value": doc_name or NOT_READ, "official_registry": official["student_name"] or NOT_AVAILABLE, "match": name_match},
        "course_title": {"document_value": doc_course or NOT_READ, "official_registry": official["course_name"] or NOT_AVAILABLE, "match": course_match},
        "credential_id": {"document_value": cert_id or NOT_READ, "official_registry": registry_id or NOT_AVAILABLE, "match": True},
    }
    if doc_score or official_score:
        comparison["score"] = {"document_value": doc_score or NOT_READ, "official_registry": official_score or NOT_AVAILABLE, "match": score_match}
    evidence = {
        "doc_name": doc_name or NOT_READ,
        "name_match": name_match,
        "course_match": course_match,
        "doc_score": doc_score,
        "official_score": official_score,
        "score_match": score_match,
        "similarity": round(name_sim if course_sim is None else (name_sim + course_sim) / 2, 2),
    }
    return comparison, evidence


def open_link(url: str) -> Dict[str, Any]:
    """What an issuer's verification link answers: the final URL, HTTP status and page title, or the request error."""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT, allow_redirects=True)
    except requests.RequestException as e:
        return {"error": type(e).__name__}
    title = re.search(r"<title[^>]*>(.*?)</title>", resp.text, re.I | re.S)
    return {"url": resp.url, "http_status": resp.status_code, "page": html.unescape(title.group(1).strip()) if title else resp.url}


# match_score of a verdict other than VERIFIED (a VERIFIED match scores the similarity of the compared fields)
MATCH_SCORES = {"FORGED": 0.15, "SUSPICIOUS": 0.6}


def platform_result(decision, url, comparison=None, scraped=None, ocr=None, similarity=1.0):
    verdict = decision["verdict"]
    return {
        "verdict": verdict,
        "verdict_code": decision["verdict_code"],
        "verdict_color": decision["verdict_color"],
        "rule": decision["rule"],
        "match_score": similarity if verdict == "VERIFIED" else MATCH_SCORES.get(verdict, 0.0),
        "reason": decision["message"],
        "verification_link_opened": url,
        "framework_used": FRAMEWORK,
        "comparison": comparison,
        "scraped_data": scraped,
        "ocr_input": ocr
    }


class PlatformCrossVerifier:
    """
    Module 3: Platform Cross-Verification Engine
    Fetches the certificate's official record from the issuing platform and compares it with the document.
    The verdict comes from the "platform" and "link" rules in verdicts.py.
    """

    @classmethod
    def official_record(cls, platform: str, cert_id: str, engine: str) -> Optional[Dict[str, Any]]:
        """The platform's record for this ID, retrying common OCR misreadings of the ID when it is not found."""
        record = fetch_official_record(platform, cert_id, engine)
        if record is None or record["status"] != "NOT_FOUND":
            return record
        for variant in get_ocr_candidate_variants(cert_id)[1:]:
            retry = fetch_official_record(platform, variant, engine)
            if retry["status"] == "FOUND":
                return {**retry, "resolved_cert_id": variant}
        return record

    @classmethod
    def verify(cls, platform: str, cert_id: str, ocr_data: Dict[str, Any], engine: str = DEFAULT_ENGINE) -> Dict[str, Any]:
        """Compares the document (or, with "link_only", just the ID) with the platform's official record."""
        official = (cls.official_record(platform, cert_id, engine) if cert_id else None) or {}
        registry_id = official.get("resolved_cert_id") or cert_id
        exact_text = ocr_data.get("exact_text")
        evidence = {
            "platform": platform,
            "cert_id": registry_id,
            "official_status": official.get("status"),
            "detail": official.get("detail"),
            # exact_text (QR payloads, PDF text and links) is None when no document was read: the ID was typed or pasted
            "id_exact": exact_text is None or (cert_id or "").lower() in exact_text.lower(),
            "link_only": bool(ocr_data.get("link_only")),
            "owner": official.get("student_name"),
            "course": official.get("course_name"),
        }
        comparison = None
        if evidence["official_status"] == "FOUND" and not evidence["link_only"]:
            comparison, matches = compare_with_record(ocr_data, official, cert_id, registry_id)
            evidence.update(matches)
        ocr_input = {"name": ocr_data.get("name") or "", "course": ocr_data.get("course") or ""} if cert_id else None
        scraped = {**official, "framework_used": FRAMEWORK} if official else None
        return platform_result(decide("platform", **evidence), official.get("url"), comparison, scraped, ocr_input, evidence.get("similarity", 1.0))

    @classmethod
    def verify_infosys(cls, extracted, qr_only=False):
        from infosys import verify_credentials
        check = verify_credentials(extracted.get("qr_credentials", []))
        fields = check.get("fields", {})
        printed = extracted.get("printed_fields", {})
        name_match = same_person(printed.get("name"), fields.get("name")) if printed.get("name") and fields.get("name") else None
        course_match, _ = compare_courses(printed.get("course"), None, fields.get("course"))
        evidence = {"signature_verified": check.get("verified") is True, "qr_only": qr_only, "name_match": name_match,
                    "course_match": course_match, "detail": check.get("detail") or check.get("error") or "No supported credential"}
        comparison = {label: {"document_value": printed.get(key) or NOT_READ, "official_registry": fields.get(key) or NOT_AVAILABLE, "match": match}
                      for key, label, match in [("name", "candidate_name", name_match), ("course", "course_title", course_match)]}
        result = platform_result(decide("infosys", **evidence), "https://verify.onwingspan.com/", comparison,
                                 {"source": "Infosys signed QR credential", "student_name": fields.get("name"),
                                  "course_name": fields.get("course"), "issue_date": fields.get("date"), "signature_verified": check.get("verified") is True,
                                  "cert_id": "INFOSYS-" + check["credential_id"] if check.get("verified") and check.get("credential_id") else None,
                                  "key_source": check.get("key_source"), "detail": evidence["detail"]}, printed)
        result["framework_used"] = "ZXing + Ed25519 Linked Data signature verification (Infosys Wingspan key)"
        result["qr_signature_verified"] = check.get("verified") is True
        result["source"] = "Infosys signed QR credential"
        return result

    @classmethod
    def verify_by_link(cls, verification_url: str, ocr_data: Dict[str, Any], engine: str = DEFAULT_ENGINE) -> Dict[str, Any]:
        """Verifies by the verification link printed on (or pasted from) a certificate."""
        url = (verification_url or "").strip().rstrip(".,;)")
        if url and not url.startswith(("http://", "https://")):
            url = "https://" + url

        platform, cert_id = link_target(url)
        if platform:
            result = cls.verify(platform=platform, cert_id=cert_id, ocr_data={**ocr_data, "cert_id": cert_id}, engine=engine)
            result["verification_link_opened"] = result["verification_link_opened"] or url
            return result

        supported_host = re.search(r"coursera\.org|udemy|ude\.my|nptel\.ac\.in|credly\.com", url, re.I)
        evidence = {"url": url, "supported_host": supported_host.group(0) if supported_host else None, "error": None, "http_status": None, "page": url}
        if url and not supported_host:
            # Unsupported issuer: the link can only be checked for existence, not for its owner
            evidence.update(open_link(url))
        return platform_result(decide("link", **evidence), evidence["url"] or None)
