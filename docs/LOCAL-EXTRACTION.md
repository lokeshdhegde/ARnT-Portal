# Local certificate extraction

Extraction uses pretrained RapidOCR PP-OCR models through ONNX Runtime on the CPU, Tesseract as a local second reader, and a grounded local Qwen semantic fallback on Apple Silicon. There are no cloud vision providers, cloud credentials or hosted inference requests. The FastAPI service remains the application backend; verification still contacts supported issuers for authoritative records.

PDF text is preferred over OCR. Platform parsers identify recipient and wrapped course spans. Infosys PDFs use position-sorted text because their generator can store recipient/course text before the surrounding labels. Image uploads still use the local OCR models and the same platform parsers.

Infosys QR codes are decoded directly with ZXing, including PDF embedded images and rendered pages. The decoded credential is checked using Ed25519Signature2018 Linked Data proof verification, matching the cryptographic path used by https://verify.onwingspan.com/. Node.js dependencies are installed by setup.sh/setup.bat, or manually with `npm ci --prefix apps/api/qr-verifier`.

The public key, controller and contexts are pinned in apps/api/qr-verifier. trust-anchor.json records the exact HTTPS issuer script URL, retrieval date and SHA-256 digest. No public key supplied by an uploaded certificate is trusted. Unknown issuers, proofs or contexts, missing verifier dependencies, timeouts, invalid signatures and ambiguous QR sets fail closed as UNVERIFIED. Contexts are loaded locally and uploaded documents cannot trigger arbitrary context/DID fetches. Issuer key rotation requires review and updating the pinned anchor.

Scan QR checks the signature and shows signed recipient/course details, asking the user to compare them with the candidate. Document Upload independently compares printed_fields against signed claims: another candidate is FORGED, a different course is SUSPICIOUS, unreadable printed fields are UNVERIFIED, and matching fields with a valid signature are VERIFIED. The comparison does not search QR claims as if they were printed text. qr_fields remain extraction claims until signature verification succeeds; qr_signature_verified records the check result.

Expiration is checked when provided. Credentials containing a credentialStatus field currently remain UNVERIFIED because its issuer-specific status protocol is not implemented. Tested Infosys QR credentials contain no revocation/status pointer, so their signature validity cannot establish their current revocation status. Results state that limitation. No Selenium, external AI service or submission of private certificate details to a remote service is needed: the same signature check runs locally.

Validated against a public Infosys participation certificate and the user-provided Infosys course certificate in Downloads. Both printed recipient/title pairs match their decoded QR claims. The downloaded public sample is under .verify/infosys and is not a training dataset. Private user documents are read in place and not copied into the repository.

This change does not claim newly trained model weights. RapidOCR already contains pretrained detection/recognition models; the improvements here are parsing and exact QR/PDF extraction. Reliable fine-tuning requires consented, labeled image crops and an independent held-out evaluation set. Two working certificates are insufficient to establish accuracy for all certificate layouts.

Run checks:
```
apps/api/.venv/bin/python -m unittest discover -s tests
cd apps/web && npm run build
```

## Combined local OCR routing

Coursera, Udemy, NPTEL, Credly and institution certificates retain their platform parsers and local RapidOCR/Tesseract readers. The selected reader runs first; when it errors or misses the candidate/course, the other installed local reader retries. The more complete reading is retained. Official copies are parsed with the known issuer's layout even when OCR misses its logo. Infosys alone additionally uses its signed QR verifier.

Legacy Coursera certificates with numeric dates and “a 10 week online non-credit course” descriptions are supported. PDF text-line bounding boxes are transformed through the page rotation matrix before spatial recipient selection. This fixes rotated PDFs whose sorted text otherwise interleaves every word. Tested on the user's rotated Coursera PDF, an image rendering of it, and the user's scanned Udemy PDF.

## Upload persistence

Every processed document upload is saved with its actual verdict, including UNVERIFIED, FORGED, SUSPICIOUS and extraction failures. Empty files remain a validation error. MongoDB's uploaded_files GridFS bucket stores original bytes; upload_documents stores each hash's latest result and reader. The certificates collection drives Records for all statuses. Unconfirmed uploads use a stable UPLOAD-<SHA256> record ID and keep the printed ID separately as claimed_cert_id, so a forged upload cannot replace an authentic issuer record. Re-uploading identical bytes updates the same record. A later successful issuer check promotes it to the canonical certificate without duplicating the record.

Infosys document matches are persisted just like other verified documents. QR image uploads are saved too; a QR-only check remains scoped to the QR credential and is not reused as proof that printed document fields match. Records can download the original upload and Verify Again reruns the appropriate check from the stored file. Frontend refreshes invalidate stale requests after writes and display all saved statuses without keyword-based demo filtering. Demo fixtures remain disabled; that setting does not restrict real upload persistence.

## Printed claims and issuer comparison

A valid badge/QR link confirms the issuer record, not the uploaded certificate. Document verification requires both a readable recipient and a readable course title that match that record. Missing fields stay UNVERIFIED. A different recipient is FORGED; a different course is SUSPICIOUS. The extracted fields themselves are compared: a matching name/title elsewhere in the raw text, a QR payload, a skill list or a miniature badge cannot override a conflicting main claim.

Shared completion-statement parsers identify recipients and titles from the certificate wording across issuers, including student-level credentials and presented-to/completing layouts. No candidate names, course titles or file names are used as detection rules. Course comparisons tolerate spacing, punctuation, case and small OCR errors while distinguishing changed subjects, qualifiers, language suffixes and versions. The same course comparison applies to first-party and Infosys document checks.

Third-party exact-file shortcuts require a successful result for those exact bytes under the current verification policy. Earlier cached successes must go through extraction and issuer comparison again. Older file records with incomplete comparisons can be corrected in place rather than remaining a conflicting green record. Uploading a supported external certificate through Scan QR also runs the document comparison. QR-only results are labeled QR VERIFIED so they do not imply that printed document fields were authenticated.

## Whole-page semantic fallback (Apple Silicon)

RapidOCR and Tesseract still read the document. When explicit certificate layouts cannot identify both the recipient and main course claim, the application renders all PDF pages and uses the pretrained Qwen3-1.7B-MLX-4bit language model to interpret the complete OCR text. The model chooses recipient and awarded-program roles, distinguishing skills, signatures, logos and recommended next courses. It receives neither the uploaded filename nor the issuer's expected name/title.

This is pretrained inference, not fine-tuning on private certificates. Weights are pinned to official Qwen revision 21457c6f51ed54a7c16e988c0844db973815c137. Setup downloads approximately 915 MB of weights once. Certificate contents never go to a hosted model; runtime is offline, uses safetensors without remote code, and runs in an isolated apps/api/.semantic-venv worker. The worker is reused and stopped with the API. Concurrent requests serialize model calls; timeout and context limits prevent unbounded inference.

Every returned field must be a contiguous span of the page's OCR after Unicode/whitespace normalization. Unsupported expansions and invented titles are rejected. Missing or ambiguous model fields stay empty and cannot make a certificate VERIFIED. Explicit main completion claims remain authoritative over small badge thumbnails. Existing issuer name/course comparisons and signed Infosys QR validation determine authenticity independently. A local language model improves coverage but does not guarantee arbitrary unreadable or ambiguous layouts.

Install or repair on Apple Silicon with `apps/api/.venv/bin/python scripts/setup_semantic_model.py`, then restart the API. Normal macOS setup invokes this installer. Windows/Intel retain local RapidOCR/Tesseract; this MLX runtime requires Apple Silicon. `CERTIFICATE_SEMANTIC_ENABLED=0` disables the optional semantic fallback. The model's local directory is `var/models/certificate-extractor`.
