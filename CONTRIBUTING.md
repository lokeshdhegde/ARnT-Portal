# Contributing

Use a focused branch and describe the resulting behavior and relevant validation in each pull request. Preserve existing certificate hashes, ownership checks, original uploads and verification policy boundaries.

Run the frontend production build and relevant backend regression checks before submitting changes. Use disposable test databases and temporary chain directories; never populate the application database with test certificates.

Do not commit local credentials, personal documents, model weights, dependency directories or generated runtime data. Keep `.env.example` limited to placeholders. Document any new setup requirement or API behavior in the README or the relevant guide.
