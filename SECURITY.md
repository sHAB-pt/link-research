# Security

Report vulnerabilities privately through GitHub's private vulnerability reporting if enabled or contact the maintainer privately. Include affected versions and a concise reproduction without credentials or private evidence. The service is not ready for unrestricted internet exposure.

## Access and publishing

| Role | Access |
| --- | --- |
| Visitor | Published case stories, maps and timelines, and approved evidence attached to public cases. |
| Researcher | Their own private investigations and original evidence; can submit their evidence for review and withdraw it. |
| Moderator | Researcher capabilities plus the pending evidence queue and approve/reject decisions. |
| Administrator | All workspace records, story publication, user provisioning, role and password changes, account disabling, global public browsing switch, and recent audit events. |

Publishing a case exposes its summary, location, notes, timeline, hypotheses, and source records. Evidence must separately be approved and attached to a public case before it is anonymously readable. Staff should include only distributable information in published material. Researcher edits to published story text, sources, and hypotheses are blocked until the administrator makes the story private again. Approval by a different account is required. An approval does not certify authenticity or transfer reproduction rights.

## Local controls

- Bootstrap the first administrator from the local console. No account is created automatically. There is no public registration, and the database stores Argon2id hashes.
- Session cookies are HttpOnly and SameSite Strict. The server checks an opaque-token digest and a 12-hour expiry. HTTPS deployments must enable Secure cookies through `LINK_PUBLIC_ORIGIN` or `LINK_SECURE_COOKIE=1`. The loopback HTTP setup uses an HTTP-compatible cookie.
- Writes enforce same-origin rules and a per-session CSRF token. Exports, previews, downloads, counts, and lists apply the same authorization scopes.
- `LINK_RATE_READ`, `LINK_RATE_WRITE`, `LINK_RATE_LOGIN`, and `LINK_RATE_UPLOAD` set per-peer requests per minute, defaulting to 600, 90, 6, and 6. Limits are in-memory and reset on process restart.
- Uploads preserve original bytes under UUID paths and record SHA-256. Extension and signature validation reduce risk but do not replace malware scanning. The service never fetches submitted source URLs.
- The SQLite audit table records account, sign-in, and publication actions and other state changes without passwords, session identifiers, or raw request bodies. Protect the volume and audit backups from operators who should not see those records.

See [the audit](docs/AUDIT.md) and [deployment guidance](docs/DEPLOYMENT.md) for known limits and future requirements.
