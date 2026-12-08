# Architecture

## Explore and case stories

React and TypeScript render the SPA, which FastAPI serves alongside the API. Atlas search and filters apply locally to case stories and linked metadata. The histogram uses distinct-case counts per bin. MapLibre renders globe and Mercator views with bundled Natural Earth country polygons and clustered case markers. The renderer is lazy-loaded, uses one worker and caps pixel density. The SVG fallback uses the same country geometry and supports pan, zoom, selection, and basic clustering. The optional NASA GIBS Blue Marble layer loads only after opt-in.

Schema version 3 preserves the existing story JSON and adds optional category, uncertainty radius, historical context, witness claims, and contradictions through the validated model. The SQLite migration adds evidence roles and optional archive and record identifiers to existing sources. These fields form the boundary for future archive adapters. No archive is contacted by the current application.

## Storage and boundaries

SQLite uses WAL and foreign keys. A persistent `/data` volume holds the database and original evidence. Uploads are streamed with a 100 MiB limit and SHA-256 digest. Generated IDs determine storage paths and original bytes are served as attachments. Opt-in PNG/JPEG and selected audio/video previews use signature checks and leave the original unchanged. Source URLs are recorded without server-side fetching. JSON exports contain case stories and evidence metadata including digests.

## Identity, visibility, and audit

Schema v4 adds users, sessions, audit events, platform controls, case ownership, and evidence submission/rights fields. A console bootstrap creates the first administrator. Credentials use Argon2id with bounded memory per verification. Session cookies carry opaque random tokens. SQLite stores only their digests, expiry, user, and CSRF token. Sessions are absolute 12-hour sessions with revocation on sign-out and administrator account changes.

Every API query applies shared case or evidence visibility scopes. Case counts, search inputs, exports, downloads, and previews follow the same policy. Administrators can publish case text, timeline, hypotheses and sources. Originals require separate approval by a reviewer other than their uploader and a public parent case. The moderator queue grants access to pending originals without exposing unrelated private case files. New evidence is private; approval does not change original bytes. Duplicate detection is serialized in SQLite by case and SHA-256.

The same-origin API validates allowed hosts, rejects cross-site writes, and requires a per-session CSRF header for authenticated mutations. Per-peer request limits and JSON limits bound ordinary requests. Hiding UI controls is presentation only. The audit log records security-relevant mutations and moderation decisions without credentials or raw evidence. The server runs under a non-root UID in one rootless Podman container. Bind to loopback and back up the volume while stopped.

## Pending capabilities

The MVP keeps analysis notes and hypotheses. Automated analysis jobs, artifact lineage, bounded FFmpeg and computer-vision workflows, geolocation validation, and opt-in external AI are future work. Public hosting requires a separate security review, HTTPS reverse-proxy validation, quota enforcement, malware scanning, and operational access controls.
