# Changelog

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
