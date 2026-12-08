# Architecture

## Explore and case stories

React and TypeScript render the SPA, which FastAPI serves alongside the API. Explore applies country, region, and event-year filters to locally stored cases. The map uses an equirectangular projection of bundled Natural Earth land geometry. It renders approximate markers and links to stories. Cases without coordinates appear in the timeline and case list. The frontend uses local CSS and no map tiles, WebGL, remote fonts, or runtime external services.

Schema version 2 adds validated story metadata to the SQLite case record. It stores approximate coordinates and their stated basis, country and region labels, timeline events, analysis notes, and a topic used to suggest related cases. Timeline dates can have year, month, or day precision. Case status and story records preserve the distinction between observations, allegations, hypotheses, and generated material.

## Storage and boundaries

SQLite uses WAL and foreign keys. A persistent `/data` volume holds the database and original evidence. Uploads are streamed with a 100 MiB limit and SHA-256 digest. Generated IDs determine storage paths and original bytes are served as attachments. Opt-in PNG and JPEG previews use signature checks and leave the original unchanged. Source URLs are recorded without server-side fetching. JSON exports contain case stories and evidence metadata including digests.

The same-origin API covers health, cases, dashboard, evidence, hypotheses, sources, and metadata exports. The server validates allowed hosts, rejects cross-site writes, and restricts cross-origin API resource use. It runs under a non-root UID in one rootless Podman container. Bind it to loopback and back up the volume while the container is stopped.

## Pending capabilities

The MVP keeps analysis notes and hypotheses. Automated analysis jobs, artifact lineage, bounded FFmpeg and computer-vision workflows, geolocation validation, and opt-in external AI are future work. Public hosting requires a separate security review and authentication, authorization, TLS, quotas, and rate limits.
