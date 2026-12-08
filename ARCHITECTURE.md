# Architecture

## Explore and case stories

React and TypeScript render the SPA, which FastAPI serves alongside the API. Atlas search and filters apply locally to case stories and linked metadata. The histogram uses distinct-case counts per bin. MapLibre renders globe and Mercator views with bundled Natural Earth country polygons and clustered case markers. The renderer is lazy-loaded, uses one worker and caps pixel density. The SVG fallback uses the same country geometry and supports pan, zoom, selection, and basic clustering. The optional NASA GIBS Blue Marble layer loads only after opt-in.

Schema version 3 preserves the existing story JSON and adds optional category, uncertainty radius, historical context, witness claims, and contradictions through the validated model. The SQLite migration adds evidence roles and optional archive and record identifiers to existing sources. These fields form the boundary for future archive adapters. No archive is contacted by the current application.

## Storage and boundaries

SQLite uses WAL and foreign keys. A persistent `/data` volume holds the database and original evidence. Uploads are streamed with a 100 MiB limit and SHA-256 digest. Generated IDs determine storage paths and original bytes are served as attachments. Opt-in PNG/JPEG and selected audio/video previews use signature checks and leave the original unchanged. Source URLs are recorded without server-side fetching. JSON exports contain case stories and evidence metadata including digests.

The same-origin API covers health, cases, dashboard, evidence, hypotheses, sources, and metadata exports. The server validates allowed hosts, rejects cross-site writes, and restricts cross-origin API resource use. It runs under a non-root UID in one rootless Podman container. Bind it to loopback and back up the volume while the container is stopped.

## Pending capabilities

The MVP keeps analysis notes and hypotheses. Automated analysis jobs, artifact lineage, bounded FFmpeg and computer-vision workflows, geolocation validation, and opt-in external AI are future work. Public hosting requires a separate security review and authentication, authorization, TLS, quotas, and rate limits.
