"""Offline Infosys QR extraction. Payload claims are not signature verification."""
import json
import re
from urllib.parse import urlsplit

def credential_fields(payload):
    try:
        data = json.loads(payload)
    except (ValueError, TypeError):
        return {}
    if not isinstance(data, dict):
        return {}
    contexts = data.get('@context', [])
    if isinstance(contexts, str):
        contexts = [contexts]
    # Recognize the issuer context, not arbitrary JSON with a name key.
    if not any(isinstance(c, str) and urlsplit(c).hostname in ('verify.onwingspan.com', 'verify.springboard.com') for c in contexts):
        return {}
    subject = data.get('credentialSubject')
    if not isinstance(subject, dict):
        return {}
    def text(*keys):
        for key in keys:
            value = subject.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        return None
    return {k:v for k,v in {'name':text('issuedTo','name'), 'course':text('courseName','course','event','achievement'), 'date': data.get('issuanceDate') if isinstance(data.get('issuanceDate'), str) else None}.items() if v}

def compare_claims(printed, claims):
    def normalize(s):
        return re.sub(r'[^\w]', '', s.casefold())
    return [key for key in ('name','course') if printed.get(key) and claims.get(key) and normalize(printed[key]) != normalize(claims[key])]


def verify_credentials(payloads):
    """Validate QR Linked Data signatures with the key published by Infosys's verifier.

    The helper uses pinned contexts and cannot follow credential-controlled URLs.
    Missing tools, unknown proof formats and ambiguous QR sets fail closed.
    """
    import hashlib
    import subprocess
    from datetime import datetime, timezone
    from pathlib import Path
    credentials = list(dict.fromkeys(p for p in payloads if credential_fields(p)))
    if len(credentials) != 1:
        return {'verified': False, 'error': 'Expected exactly one supported Infosys QR credential'}
    payload = credentials[0]
    if len(payload.encode()) > 100_000:
        return {'verified': False, 'error': 'QR credential exceeds size limit'}
    data = json.loads(payload)
    # Revocation/status checks need an issuer-specific resolver; never ignore them.
    if data.get('credentialStatus'):
        return {'verified': False, 'error': 'Issuer status/revocation check is not supported for this credential'}
    try:
        result = subprocess.run(['node', str(Path(__file__).parent/'qr-verifier'/'verify.mjs')],
                                input=payload, text=True, capture_output=True, timeout=20, check=True)
        check = json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return {'verified': False, 'error': 'Local signature verifier unavailable; install apps/api/qr-verifier npm dependencies'}
    if check.get('verified') is not True:
        return {**check, 'verified': False}
    for label, value in [('expirationDate', data.get('expirationDate')), ('expiry', data.get('credentialSubject', {}).get('expiry'))]:
        if value:
            try:
                expiry = datetime.fromisoformat(value.replace('Z', '+00:00'))
                if expiry.tzinfo is None:
                    raise ValueError('Missing time zone')
            except (ValueError, TypeError, AttributeError):
                return {'verified': False, 'error': f'Unsupported {label} date'}
            if expiry <= datetime.now(timezone.utc):
                return {'verified': False, 'error': 'Credential has expired'}
    return {**check, 'verified': True, 'fields': credential_fields(payload),
            'credential_id': hashlib.sha256(payload.encode()).hexdigest(),
            'detail': 'Ed25519 Linked Data signature verified against the public key published by Infosys Wingspan. No revocation status is included in this QR credential.'}
