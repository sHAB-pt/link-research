# Changelog

## v0.2.1 Security foundation

- Added roles and server-side authorization for anonymous exploration, private research, moderation, and administration.
- Added Argon2id credentials, revocable sessions, CSRF, bounded request rates, audit events, and console administrator bootstrap.
- Added scoped duplicate checking, evidence source and rights fields, moderation transitions, and private-by-default schema migration.
- Added integration tests, CI and Dependabot, a code audit, deployment guidance, and third-party notices. Adopted AGPL-3.0-only for original code after owner approval. Evidence and media retain separate terms.

## v0.2.0 Global Intelligence Atlas

- Added the fullscreen map-first workspace with globe, flat, and interactive offline modes, country selection, markers, clustering, uncertainty, layer controls, and opt-in NASA GIBS imagery.
- Added global metadata search, country/region/category/year filters, a selectable case-density histogram, and a contextual case panel.
- Expanded case stories with historical context, witness claims, contradictions, local maps, location photographs, documents, and on-demand audio/video previews.
- Migrated existing workspaces to add evidence roles and archive references while preserving originals and case records.

## v0.1.1 Earth-first exploration

- Added an offline global map and timeline with country, region, and year filters.
- Reworked case pages into editable stories with approximate geography, dated events, media and topic links.
- Migrated existing workspaces in place and enriched the original Reed and CARET seed stories.
- Updated dependencies identified in the release audit. Restricted cross-origin API resource use, rejected cross-site writes and embedded credentials in source URLs, and narrowed the container build context.
- Added migration and security regression checks and documented current limitations.

## v0.1.0 Foundation

- Added the React/TypeScript workspace and FastAPI service, served by one rootless Podman image.
- Added case CRUD, a SQLite schema migration, two explicitly unverified case seeds, and dashboard counts from stored records.
- Added bounded evidence uploads with provenance, classification, SHA-256 hashing, and original-byte downloads.
- Added hypothesis and source records, separate capture and event dates, and case or workspace metadata export.
- Added the live acceptance suite, loopback-only run instructions, and volume backup and restore instructions.
