# ARTPortal

Academic certificate verification and institution course-group issuing, with local OCR, issuer evidence, and an in-process Ethereum registry.

## Features

- Verify PDF and image certificates using RapidOCR or Tesseract, QR evidence, and official issuer records.
- Use a local Qwen3 1.7B model on Apple Silicon when name or course extraction is ambiguous. Model outputs must be grounded in OCR text; extraction alone never establishes authenticity.
- Check supported Coursera, Udemy, NPTEL, Credly/Cisco, and Infosys credentials. Issuer availability can affect verification results.
- Save original uploads and every verification verdict in MongoDB/GridFS.
- Upload up to 20 PDFs and verify them sequentially, with optional fresh OCR and issuer checks.
- Manage institution student portfolios and link verified external certificates.
- Issue course-group certificates to up to 200 students from a CSV roster and an editable DOCX template. Each student receives a separate document, certificate ID, file hash, and blockchain anchor; batches support ZIP download and safe retries.
- Customize Obsidian Gold backgrounds, homepage text, and an optional announcement banner.

## Screenshots

**Verification workspace**

[![ARTPortal homepage with the verification pipeline and upload area](docs/screenshots/verification-home.jpg)](docs/screenshots/verification-home.jpg)

| Sample verification result | Verification settings |
| --- | --- |
| [![Synthetic credential with the audit verdict and ledger details](docs/screenshots/credential-verification.jpg)](docs/screenshots/credential-verification.jpg) | [![Settings for the OCR engine, multiple PDF uploads, and fresh checks](docs/screenshots/verification-settings.jpg)](docs/screenshots/verification-settings.jpg) |

The sample verification result uses synthetic data.

## Requirements

The primary local setup targets macOS with Node.js, Python 3.12, MongoDB, and Tesseract. `setup.sh` installs the required tools and dependencies. The optional MLX semantic reader requires Apple Silicon; other systems retain local OCR.

Windows setup scripts are included. Windows users should configure the frontend API URL to match the backend port used by `run.bat`.

## Quick start on macOS

```sh
./setup.sh
./ARTPortal.command start
```

Open [the portal](http://localhost:3000) or [API documentation](http://localhost:5001/docs).

```sh
./ARTPortal.command stop
./ARTPortal.command restart
./ARTPortal.command status
```

Double-click `ARTPortal.command` for the start/stop menu. `./run.sh` provides a foreground launcher. Production frontend builds are reused until source or configuration changes.

Copy `.env.example` to `.env` if setup has not already done so. Set a strong `JWT_SECRET`. The frontend defaults to the same host on API port 5001; `apps/web/.env.example` documents an explicit override.

Local development accounts are bootstrapped by the API, including `admin@artportal.network` / `Admin@123` and `registrar@nit.edu` / `Registrar@123`. These are development defaults, not deployment credentials. Change the authentication/bootstrap configuration before exposing the application beyond a trusted local environment. Normal startup does not seed certificate demo data.

## Institution course certificates

Sign in as an institution and choose **Institution Portal → Issue certificates → Course group**. Enter the course, department, batch, dates, duration/credits, and authorized signatory. Paste or upload a CSV with these headers:

```csv
student_name,student_id,student_email,grade
```

Name and registration ID are required; email and grade are optional. Download the editable Word template from the form, or upload a DOCX design containing the documented placeholders. Review the roster before issuing. Each issued original is retained and can be verified independently. The single-student PDF/DOC/DOCX issuing flow remains available.

## Development and validation

```sh
npm ci --prefix apps/web
npm run build --prefix apps/web
npm ci --prefix apps/api/qr-verifier
apps/api/.venv/bin/python -m unittest discover -s tests
```

The full suite uses disposable MongoDB databases and temporary blockchain directories. One scenario accesses a public Credly page and requires network availability. The CI runner excludes that external-network scenario while preserving the remaining regression checks.

```sh
apps/api/.venv/bin/python scripts/run_ci_tests.py
```

To repair the optional local model on Apple Silicon:

```sh
apps/api/.venv/bin/python scripts/setup_semantic_model.py
```

Model weights are downloaded from the pinned official Qwen revision and checked by SHA-256. They are not stored in Git. See [local extraction](docs/LOCAL-EXTRACTION.md) and [architecture](docs/ARCHITECTURE.md).

## Repository layout

```text
apps/api/             FastAPI, OCR, verification, institution issuing, blockchain
apps/web/             Next.js / React frontend
apps/api/qr-verifier/ Infosys Linked Data signature verifier
apps/api/templates/   Editable university certificate template
scripts/              Setup and validation helpers
tests/                Regression suite and public/synthetic fixtures
docs/                 Project documentation
```

## Local data and security

Git excludes `.env` files, credentials, uploaded/sample certificates, MongoDB data, blockchain state, model weights, virtual environments, node modules, generated builds, logs, and local QA artifacts. A fresh clone starts with a new local database and chain; it does not contain this machine’s certificate records.

This is a local application, not a hardened public service. API Setu/DigiLocker functionality is a sandbox simulation. Read [SECURITY.md](SECURITY.md) before changing the deployment audience.

## License

[Apache License 2.0](LICENSE). The repository retains the license selected when it was created on GitHub.
