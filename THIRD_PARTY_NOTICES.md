# Third-party notices and license audit

Original LINK Research code is licensed under [GNU AGPL-3.0-only](LICENSE). These notices describe separate upstream terms and do not grant rights to investigations, evidence, or uploaded media.

## Source and runtime inventory

| Component | Upstream terms and source |
| --- | --- |
| React, React DOM, Scheduler, Vite, Rollup, esbuild and type packages | MIT and other permissive terms as declared by each package. Exact versions are in `frontend/package-lock.json`. |
| TypeScript | Apache-2.0. [Upstream](https://github.com/microsoft/TypeScript) |
| MapLibre GL JS | BSD-3-Clause. [Upstream](https://github.com/maplibre/maplibre-gl-js) |
| MapLibre's bundled mapping dependency tree | Installed metadata contains MIT, ISC, BSD-2-Clause, BSD-3-Clause, and one MIT-or-Apache-2.0 choice (`@maplibre/mlt`). Retain each upstream copyright and license notice. |
| IBM Plex Sans and IBM Plex Mono via Fontsource | SIL Open Font License 1.1. Font files retain the OFL and its naming conditions. [IBM Plex](https://github.com/IBM/plex) |
| FastAPI, Pydantic, AnyIO, annotated-doc, annotated-types, h11, typing-inspection and pip | MIT. See the licenses embedded in the installed wheels. |
| Starlette, Uvicorn, Click, idna and pycparser | BSD-3-Clause. See the licenses embedded in the installed wheels. |
| argon2-cffi and argon2-cffi-bindings, including vendored Argon2 | Python bindings under MIT. Embedded Argon2 upstream notices apply. [Bindings](https://github.com/hynek/argon2-cffi-bindings) |
| cffi, typing-extensions and opentelemetry-api | MIT-0, PSF-2.0, and Apache-2.0 respectively. See the installed wheels. |
| Natural Earth country boundaries | Public domain, Admin 0 Countries 1:110m v5.1.2. The project keeps country identifiers and rounds coordinates for display. [Terms](https://www.naturalearthdata.com/about/terms-of-use/) |
| NASA GIBS Blue Marble | Optional remote tiles, attributed in the atlas. No tile files are shipped. [NASA GIBS](https://nasa-gibs.github.io/gibs-api-docs/) |
| 21st.dev | Layout inspiration. No registry component source has been imported. |
| OCI base images | Node and Debian build stage, Python and Debian runtime. Each base image and its packages retain their upstream terms. Review base-image distribution obligations separately before distributing images. |

The declared licenses of the packages installed for Linux x86-64 were reviewed against AGPL-3.0-only. The application dependencies use permissive terms, and the fonts and map assets retain separate terms. No conflicting application dependency was identified in that inventory. This review does not certify every target-specific optional binary, base-image package, or future dependency update. Keep package license files and build notices with any redistribution. The image retains Python license files, includes this notice, and serves the collected npm license texts at `/assets/third-party-licenses.txt`.

## Evidence and media

Evidence, witness statements, documents, and uploaded media retain their respective rights and restrictions. Approval in the app records a publication decision and does not transfer rights. Record the license or permission for redistribution and obtain authorization before sharing third-party evidence. The repository and images contain neither original case evidence nor downloaded satellite tiles.
