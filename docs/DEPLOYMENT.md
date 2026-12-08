# Deployment and migration

## Bazzite and rootless Podman

Check the installed tools with `podman --version` and `podman info --format '{{.Host.Security.Rootless}}'`. Run as your desktop user. Use Bazzite's supported installation path if Podman is missing and verify rootless operation before continuing. On a mutable Fedora host, install Podman through the OS package manager and ensure that your user has subordinate UID/GID mappings. Do not layer dependencies onto the Bazzite base just to build LINK Research. The Containerfile supplies its own Node and Python runtimes.

The [README](../README.md) contains the loopback launch and administrator bootstrap commands. Keep SELinux enabled, use a named volume, and budget 1 GiB RAM for the container. Browser map rendering is separate from the server memory budget.

## Backup, restore, and transfer

Stop the container before exporting its named volume so SQLite, sessions, audit data, and original files are consistent. Use `umask 077`, and encrypt the backup at rest and in transit. Follow the [README volume commands](../README.md#backup-and-restore). On the destination host, build the same application version, import into a fresh volume, and first launch on a separate loopback port. Verify health, case visibility, record counts, and original SHA-256 values with your own trusted samples. Keep the source volume until restore is verified. For migration to a device with different rootless UID mappings, use Podman's volume export/import as the destination user and verify the image's UID 10001 can read and write the restored volume. Never copy a live SQLite database without its WAL or use an unverified backup for rollback.

Schema upgrades change the database in place. To roll back, restore the pre-upgrade backup into a new volume and launch the old image with it. An already-migrated volume is unsuitable for an older binary.

## Future HTTPS reverse proxy

This is a preparation checklist. Do not configure internet exposure during this milestone.

- Terminate TLS at a maintained proxy on the same host and leave Podman's published port on loopback. Configure the proxy to preserve the HTTPS host, impose upload/time/rate limits, disallow public access to administration routes where appropriate, and restrict its own log contents.
- Set `LINK_PUBLIC_ORIGIN=https://your-host.example` for exactly one HTTPS origin. It enables the Secure session cookie and adds that hostname to the allowlist. The application ignores forwarded headers by default. When using TLS on localhost without a separate origin, `LINK_SECURE_COOKIE=1` also forces Secure cookies.
- The proxy's peer address is what the current in-process limiter sees. Use the proxy's verified client-IP policy for per-client rate limits. Do not accept client-supplied forwarding headers blindly.
- Make the Corresponding Source available to network users when required by the AGPL. Point the in-app Source code link to the source used to build the deployed version.
- Verify login, logout, CSRF, role isolation, cache bypass, configured host validation, upload limits, recovery, and restricted forwarding in staging. Revoke inherited sessions as appropriate when changing operators or hosts. Set a retention policy for the audit database and protect backups with the same access controls as original evidence.
- Review [remaining risks](AUDIT.md#remaining-risks) and complete the public-hosting security milestone before allowing external traffic.
