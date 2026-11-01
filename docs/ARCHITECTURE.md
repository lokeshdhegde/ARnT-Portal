# Architecture

The Next.js/React frontend uses the FastAPI REST API. MongoDB stores accounts, certificate records, upload metadata, institution links and course batches; GridFS retains uploaded originals and issued documents.

## Verification

Uploads are hashed and checked against authoritative first-party anchors and eligible exact-file records. Unresolved documents are read locally through RapidOCR or Tesseract. Explicit certificate layouts identify claims where possible; a local grounded Qwen3 model is an optional fallback on Apple Silicon. QR and issuer evidence then feed deterministic verification rules. All outcomes and originals are persisted, including unverified uploads. Fresh-check mode bypasses reusable external-upload verdicts while retaining authoritative first-party and revocation checks.

Infosys QR verification uses the local Node.js Linked Data signature verifier. Supported external platform checks retrieve the issuer’s own records; a badge URL by itself does not prove that an uploaded document’s printed claims match that badge.

## Blockchain

An in-process py-evm Ethereum chain holds the CertificateRegistry contract. Certificate field hashes are anchored on issuance. Custom issued documents also bind their original byte hashes. Existing legacy anchors remain compatible. Chain state lives under `var/chain` and is excluded from version control.

## Institution course groups

An authorized institution submits shared course details, a CSV roster and an optional DOCX template. Validation and review precede issuance. Every student receives a personalized document and individual anchored record. Course batches retain their template, per-student outcomes and request identity so partial failures can resume without reissuing successful records. Cohort ZIP downloads and resume operations enforce institution ownership.

## Local files

`.run` contains local database/log files, `var/models` holds optional model weights and `.verify` contains local QA artifacts. None is source code or part of the Git repository. Setup scripts recreate dependencies; verification data is not automatically recreated from a clone.
