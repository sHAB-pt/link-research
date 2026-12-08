# LINK Research

LINK Research is a self-hosted, Earth-first investigation workspace. Explore a map and timeline, then open case stories backed by evidence, sources, and hypotheses. v0.1.1 runs on a single rootless Podman container on Bazzite/Linux.

## Run locally

From the repository root, as your normal user:

```bash
podman build --memory=1g -t localhost/link-research:0.1.1 .
podman run -d --name link-research \
  --memory=1g --memory-swap=1g --cpus=2 \
  --cap-drop=ALL --security-opt=no-new-privileges \
  -p 127.0.0.1:8080:8080 -v link-research-data:/data \
  localhost/link-research:0.1.1
curl --retry 5 --retry-all-errors -fsS http://localhost:8080/api/health
```

Open [the workspace](http://localhost:8080). Use `podman stop link-research` and `podman start link-research` to stop and resume. The named volume keeps case records and original files across container restarts and replacements. The first run seeds two case descriptions with explicitly unverified claims and no original evidence.

The workspace is single-user and unauthenticated. Keep the port bound to loopback. Anyone with access to the local workspace can read its records and files. Sources are stored as links and are fetched only if you open them in your browser. The app has no telemetry or external AI integration.

## Explore and investigate

Explore is the home page. It combines an offline global map with a chronological list of case events. Country, region, and inclusive year filters apply to both. Cases with an unknown location remain accessible on the timeline. Cases without a date are included until a year filter is applied.

Each story includes a summary, timeline, approximate location and map, evidence, media, sources, analysis and hypotheses, and topic-based related cases. Use **Edit case** to add timeline events, set a country or region, and describe the uncertainty of any coordinates. Media comes from attached evidence. PNG and JPEG files have on-demand previews, and other listed media can be downloaded.

The offline map is derived from [Natural Earth 1:110m land, v5.1.2](https://github.com/nvkelso/natural-earth-vector/blob/v5.1.2/geojson/ne_110m_land.geojson), which is [public domain](https://www.naturalearthdata.com/about/terms-of-use/). The map uses equirectangular projection and no third-party tile requests.

To upgrade from v0.1.0, back up the volume, then stop or rename the old container before running the new image with the same volume. Startup migrates the database in place and preserves existing IDs, case text, and original files. The two unchanged seed descriptions are enriched automatically. If you previously edited either seed, add its location and timeline through **Edit case**.

## Foundation workflows

- Create, edit, close, and delete cases. Deleting a case also deletes its hypotheses and sources. Cases with original evidence can be closed and are protected against deletion.
- Upload a non-empty original up to 100 MiB, with provenance and a classification. The service streams it to private local storage, records its SHA-256 digest, and serves the exact bytes as an attachment. Generated material is explicitly labeled.
- Record hypotheses and cite sources with separate capture and event dates. Overview counts come from SQLite.
- Use Reports for a workspace JSON export or export one case from its case page. Exports include metadata, provenance, and hashes. Use a volume backup to retain original bytes.
- The API is same-origin under `/api`. Evidence uploads use a raw request body sent to `POST /api/cases/{id}/evidence` with URL-encoded `filename`, `provenance`, and `classification` query fields. Access logging is disabled. Downloads use `GET /api/evidence/{id}/download`.

The UI uses local CSS and native controls with layout patterns from the [21st.dev sidebar collection](https://21st.dev/community/components/explore/shadcn-sidebar). Media forensics, glyph and geo intelligence, correlation, AI, and the knowledge graph are planned.

## Known limitations

- Country and region labels are entered by investigators. The map uses an offline land outline and manually placed approximate markers. Cases without coordinates remain visible in Explore.
- Filtering uses event years, and related cases are selected by shared topic. Case lists and exports are intended for small local workspaces.
- Analysis is investigator-authored. Hypotheses and sources can be added and listed. Original evidence is retained, and this version has no evidence deletion workflow. Video and audio are downloads.
- The current service is unauthenticated and loopback-only by design. Workspace-wide quotas and rate limiting remain pending. See [the roadmap](ROADMAP.md) for future work.

## Backup and restore

Stop the workspace before exporting the volume so SQLite and originals are captured together. Store the archive privately because it includes evidence and research notes.

```bash
umask 077
podman stop link-research
podman volume export link-research-data --output link-research-backup.tar
podman start link-research
```

Restore into a new volume name to preserve existing data:

```bash
podman volume create link-research-restored
podman volume import link-research-restored link-research-backup.tar
```

Use the run command above with `link-research-restored:/data`, a distinct container name, and a distinct loopback port to inspect the restored workspace. If interrupted during an upload by a host or process crash, the volume can contain an unreferenced file. Retain the backup and inspect the database before manual cleanup.

## Acceptance checks

Run tests against a fresh disposable workspace. Use a new container and volume name if either test name is already in use.

```bash
podman run -d --name link-research-smoke \
  --memory=1g --memory-swap=1g --cpus=2 \
  --cap-drop=ALL --security-opt=no-new-privileges \
  -p 127.0.0.1:18080:8080 -v link-research-smoke-data:/data \
  localhost/link-research:0.1.1
curl --retry 5 --retry-all-errors -fsS http://localhost:18080/api/health
state=$(mktemp)
python3 tests/smoke.py create "$state"
podman restart link-research-smoke
curl --retry 5 --retry-all-errors -fsS http://localhost:18080/api/health
python3 tests/smoke.py verify "$state"
podman stop link-research-smoke
```

Verify the v1 database migration separately inside the image:

```bash
podman run --rm -i --memory=1g --entrypoint python localhost/link-research:0.1.1 - < tests/migration.py
```

The smoke suite requires only Python's standard library. The image build type-checks TypeScript and generates the production SPA. See [the roadmap](ROADMAP.md) and [architecture](ARCHITECTURE.md) for implementation boundaries.

## License

Pending maintainer selection. AGPL-3.0 is proposed.
