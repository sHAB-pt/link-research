# Foundation audit

Scope covers the repository's API, SQLite schema, frontend, evidence handling, build context, and rootless container launch. This is a source review and local verification, not an external penetration test.

| Finding | Remediation or disposition |
| --- | --- |
| Legacy APIs returned every case, record, count, export, and original without authentication. | HTTP endpoints use shared case and evidence scopes. Migration defaults legacy records to private. Fresh installs expose only the two descriptive starter stories. |
| No staff identity, CSRF validation, or role checks. | Added Argon2id passwords, expiring opaque sessions, per-session CSRF tokens, role checks, revocation on account changes, and console-only administrator bootstrap. |
| Uploads allowed arbitrary file extensions and lacked duplicate detection, review status, and redistribution metadata. | Added extension and signature checks, bounded streaming, atomic duplicate checking within a case, provenance/rights fields, and a separate review workflow. Existing original bytes remain unchanged. |
| Downloads, previews, and exports could bypass UI-only filtering. | Applied visibility to each route using case ownership, moderation state, and platform publication settings. For unauthorized private identifiers, return 404. |
| JSON request bodies and login attempts previously had no app-level bounds. | Capped JSON at 1 MiB and added bounded, configurable per-peer request limits. The upload cap is 100 MiB and the upload deadline is 120 seconds. |
| Outbound source fetching would create an SSRF boundary. | Source URLs are validated and recorded only. No server fetch or archive importer exists. The optional NASA layer sends client-side tile requests only. |
| Uploaded source text and evidence filenames are attacker-controlled. | React text rendering, same-origin policy, constrained HTTP(S) links, generated UUID storage keys, CSP, MIME restrictions, and attachment-only download. Raster/audio/video decoding remains browser-side. |
| Parameterized SQL was already in place. | Preserved bound parameters. Dynamic field and table names come from fixed application routes and dictionaries. Writes that require serial checks use SQLite write transactions. |
| Large workspaces load metadata eagerly. | Dashboard now uses scoped SQL counts and limits recent cases. Frontend does no remote fetching or indexing of file content. Pagination and full-text indexing remain future improvements. |
| Decorative or ambiguous action state could obscure access boundaries. | Added labeled forms, keyboard-operable controls, status and error feedback, and explicit private/public labels. Country selection, case lists, and timeline remain alternatives to interacting with the map. A comprehensive WCAG audit is pending. |
| Seed material could be mistaken for verified evidence. | Preserved explicitly qualified starter stories and unknown/unverified geography. No real files or invented statistics were added. |
| No CI or dependency update policy. | Added frontend tests and type checking, backend lint and integration checks, dependency and history secret scans, container build, migration tests, and Dependabot. |

## Remaining risks

Single-host rate limits reset on process restart and share the proxy's peer address behind a reverse proxy. Establish trusted proxy rules and distributed or upstream rate limits before any public deployment. The MVP lacks MFA, self-service account recovery, quotas, antivirus/sandboxed file scanning, encrypted-at-rest evidence, a tamper-evident audit store, per-case collaboration groups, and a production-scale performance benchmark. Moderators can download originals submitted for review. Review file content and permissions before approving it, and treat browser previews and opened downloads as untrusted.

A crash between storing bytes and committing their row can leave an orphan; backups retain these files for manual reconciliation. Duplicate detection is intentionally case-scoped. Review informs publication visibility and does not establish a claim's factual accuracy. Administrators remain trusted to see all records, publish stories, and control accounts.

## Local verification

The rootless Podman build passed TypeScript checking and the production bundle build. The container acceptance suite passed legacy migrations from schemas v1, v2, and v3, restart persistence, and the role, CSRF, evidence moderation, duplicate, session-revocation, and rate-limit checks. Firefox was used on a disposable container to confirm anonymous Atlas access, sign-in, private case creation, safe rendering of markup as text, and removal of private results after sign-out. The frontend unit tests passed. Ruff, npm audit, pip-audit, and Gitleaks found no issues within their checked scope.
