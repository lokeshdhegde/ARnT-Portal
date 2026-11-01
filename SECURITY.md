# Security

This repository is private and currently targets trusted local development.

- Keep `.env`, API tokens, personal certificates, databases, blockchain state and model weights out of Git.
- The API bootstraps known development accounts. Replace development authentication/bootstrap defaults and set a random JWT secret before exposing it outside a trusted machine/network.
- The local launcher binds services for local/LAN use. Public deployment requires a separate review of authentication, authorization, CORS, TLS, upload limits, rate limits, certificate-data access and backup policies.
- OCR and Qwen extract printed claims. Authenticity requires the verification policy’s issuer, cryptographic or registry evidence. Do not treat extraction confidence as proof of authenticity.
- Report suspected issues privately to the repository owner. Do not attach personal certificate documents or credentials to issues.
