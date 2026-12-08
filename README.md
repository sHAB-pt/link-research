# LINK Research

LINK Research is a self-hosted, Earth-first investigation workspace. Explore a map and timeline, then open case stories backed by evidence, sources, and hypotheses. v0.2.1 runs on a single rootless Podman container on Bazzite/Linux.

## Run locally

From the repository root, as your normal user:

```bash
podman build --memory=1g -t localhost/link-research:0.2.1 .
podman run -d --name link-research \
  --memory=1g --memory-swap=1g --cpus=2 \
  --cap-drop=ALL --security-opt=no-new-privileges \
  -p 127.0.0.1:8080:8080 -v link-research-data:/data \
  localhost/link-research:0.2.1
curl --retry 5 --retry-all-errors -fsS http://localhost:8080/api/health
```

Open [the workspace](http://localhost:8080). Use `podman stop link-research` and `podman start link-research` to stop and resume. The named volume keeps case records and original files across container restarts and replacements. The first run seeds two case descriptions with explicitly unverified claims and no original evidence.

Visitors can explore published stories and approved evidence. To create the first administrator, use the local console and choose your own password:

```bash
podman exec -it link-research python -m backend.security admin
```

Open **Sign in**, then **Administration** to provision accounts and control public exploration. Researchers can edit their own private cases, attach originals, and submit evidence. Moderators can review pending evidence. Administrators control story publication, permissions, and account settings. A separate account must review an original before it can be published. Local evidence remains in the persistent volume.

The service is bound to loopback. Review the [security model](SECURITY.md) and [deployment guide](docs/DEPLOYMENT.md) before changing any network settings.

## Explore and investigate

Explore opens the **Global Intelligence Atlas**. Drag to rotate or pan, zoom with the wheel or controls, and switch between globe, flat map, and offline map. Select countries on the map or use the country, region, category, and inclusive year filters. Global search includes case text, events, and evidence, source, and hypothesis metadata. The histogram counts distinct cases per year or multi-year bin, and selecting a bar filters to that period. Select a marker, case, or event to open the context panel.

The Layers menu controls boundaries, case markers, clustering, and uncertainty. Investigators enter a radius in kilometers and document its basis; the atlas draws the recorded radius without estimating one. Cases without coordinates stay discoverable in results and the timeline. Cases without dates are included until a year filter is applied.

Case stories include historical context, a chronological timeline, an interactive local map when coordinates are available, location photographs, original evidence, media, documents, sources, witness claims, contradictions, hypotheses, investigation status, and related cases. Use **Edit case** for narrative fields. Mark files as location photographs or documents during upload. PNG and JPEG have on-demand previews. Supported audio and video play on request using the browser's codecs, and originals can always be downloaded.

Bundled boundaries come from [Natural Earth 1:110m Admin 0 Countries, v5.1.2](https://github.com/nvkelso/natural-earth-vector/blob/v5.1.2/geojson/ne_110m_admin_0_countries.geojson), which is [public domain](https://www.naturalearthdata.com/about/terms-of-use/). The atlas is offline by default. **Satellite (online)** opts in to [NASA GIBS Blue Marble imagery](https://nasa-gibs.github.io/gibs-api-docs/). This sends basemap tile requests for the viewed area to NASA. It does not send case records or evidence and is not time-matched to the investigation. The offline map remains available without GPU acceleration or a tile service.

To upgrade from v0.1.x or v0.2.0, back up the volume, then stop or rename the old container before running the new image with the same volume. Startup migrates the database in place and preserves existing IDs, case text, and original files. Legacy records migrate as private, and bootstrap assigns legacy cases to the first administrator. Review a story before making it public.

## Foundation workflows

- Create, edit, close, and delete cases. Deleting a case also deletes its hypotheses and sources. Cases with original evidence can be closed and are protected against deletion.
- Upload a non-empty original up to 100 MiB, with provenance, classification, source URL and redistribution rights where available. The service streams it to private local storage, records its SHA-256 digest, and serves the exact bytes as an attachment. Generated material is explicitly labeled.
- Record hypotheses and cite sources with separate capture and event dates. Overview counts come from SQLite.
- Use Reports for a workspace JSON export or export one case from its case page. Exports include metadata, provenance, and hashes. Use a volume backup to retain original bytes.
- The API is same-origin under `/api`. Evidence uploads use a raw request body sent to `POST /api/cases/{id}/evidence` with URL-encoded `filename`, `provenance`, `classification`, and optional `role`, `rights`, and `source_url` query fields. Writes require an authenticated cookie and `X-Link-CSRF` from `GET /api/session`. Access logging is disabled. Downloads use `GET /api/evidence/{id}/download`.

The UI uses local CSS and native controls with layout patterns from the [21st.dev sidebar collection](https://21st.dev/community/components/explore/shadcn-sidebar). Media forensics, glyph and geo intelligence, correlation, AI, and the knowledge graph are planned.

## Known limitations

- Country, region, category, and uncertainties are investigator-entered. Boundaries are generalized and reflect Natural Earth's dataset conventions. MapLibre is loaded on demand, uses one worker, and falls back automatically on WebGL failure. The SVG fallback provides a pannable flat map and simplified clustering.
- Filters use event years and related cases use shared topics. The browser searches local metadata and notes. It does not index uploaded file contents.
- Analysis is investigator-authored. Hypotheses and sources can be added and listed. Evidence deletion, automated forensics, and archive connectors are pending. Source records can already store an archive name and record ID, including AFU, NARA, and NUFORC.
- Image and media playback is format- and browser-dependent. The service neither transcodes files nor overlays imagery on cases without coordinates.
- The service is loopback-only by default. Per-peer rate limiting is enforced in process. Workspace quotas, malware scanning, MFA, and production internet deployment remain pending. See [the roadmap](ROADMAP.md) and [audit](docs/AUDIT.md).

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

The integration suite creates a disposable container and generates a temporary test credential. It checks case and evidence workflows, role isolation, moderation, persistence, and legacy migrations.

```bash
sh tests/container.sh
```

The frontend uses Node 24. Run `npm ci`, `npm test`, and `npm run build` from `frontend/`. GitHub Actions also runs lint, dependency advisory checks, and a Git history secret scan.

## License

Original LINK Research code is licensed under [GNU AGPL-3.0-only](LICENSE). Dependencies, fonts, map data, and optional online tiles retain their upstream terms. Evidence and media retain their own rights and are outside the project's software license. See [third-party notices](THIRD_PARTY_NOTICES.md).

If you run a modified version for network users, give those users the Corresponding Source for the version they are using as required by the license. Update the app's **Source code** link to point to that source when hosting a modified build.
