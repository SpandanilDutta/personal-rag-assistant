# Security Policy

## Protecting Secrets & Credentials

- **Never commit `.env`** or any file containing real API keys (`GEMINI_API_KEY`, `GROQ_API_KEY`), database passwords (`DATABASE_URL`), or AWS/S3 credentials (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`).
- Use `.env.example` as a template for local configuration. `.env` is listed in `.gitignore` and must remain untracked.
- Uploaded documents, local Chroma vector stores (`store/`), and local SQLite/PostgreSQL data may contain sensitive personal files—keep `store/` and `docs/` out of version control.

## Reporting a Vulnerability

If you discover a security vulnerability (for example, Zip Slip bypass, path traversal, prompt-injection bypass, or credential exposure):

1. **Do not** open a public GitHub issue with exploit details.
2. Report it privately via GitHub **Security Advisories** (*Security -> Advisories -> Report a vulnerability*) or contact the maintainer directly.
3. Include steps to reproduce, affected files, and potential impact. We will acknowledge receipt and work on a fix before public disclosure.
